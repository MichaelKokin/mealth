"""Lab results from the files in records/labs, read on this Mac, with a review queue for every row that is not sure.

    PDF with text  → read directly (PDFKit, in lab_read.swift)
    scan or photo  → macOS's own text recognition (Vision, in the same small tool, compiled once with swiftc)
    text           → labs_parse: rows of name, value, unit and the lab's range

A row the parser is sure of goes into the results, marked «read by the parser». Every other row waits in the review
queue with what the parser saw. The agent may propose values for a queued row (`mealth labs propose`) or add a row it
read itself from a file the tool could not read (`mealth labs add`); a proposal is never a result. Only the person
turns a queued row into a result, on the «Labs» page: confirm, fix, or skip. Every result keeps its file and page, and
whether the parser or the agent read it and whether the person confirmed or changed it.

Kept in data/labs.json (data/demo-labs.json for the demo), next to the other data, never in git, never sent anywhere.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import subprocess
import threading
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path

from . import labs_parse

SUFFIXES = (".pdf", ".png", ".jpg", ".jpeg", ".heic", ".heif", ".tif", ".tiff", ".webp")
SWIFT = Path(__file__).resolve().parent / "lab_read.swift"
FIELDS = ("name", "value", "op", "printed", "unit", "low", "high", "low_open", "high_open", "reference", "analyte", "flag")
EMPTY = {"version": 1, "files": {}, "results": [], "queue": [], "skipped": []}


class NeedsTools(RuntimeError):
    """swiftc is missing: without the Command Line Tools nothing here can read a PDF or a photo."""


def folder(config, demo: bool = False) -> Path:
    return (config.data_dir / "demo-records" / "labs") if demo else (config.records_dir / "labs")


def path_for(config, demo: bool = False) -> Path:
    return config.data_dir / ("demo-labs.json" if demo else "labs.json")


@contextmanager
def locked(config, demo: bool = False):
    """One writer at a time (the page and a command may both write): a lock file next to the data."""
    lock = path_for(config, demo).with_suffix(".lock")
    with open(lock, "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def load(config, demo: bool = False) -> dict:
    path = path_for(config, demo)
    if not path.is_file():
        return json.loads(json.dumps(EMPTY))
    data = json.loads(path.read_text(encoding="utf-8"))
    return {**json.loads(json.dumps(EMPTY)), **(data if isinstance(data, dict) else {})}


def save(config, data: dict, demo: bool = False) -> None:
    path = path_for(config, demo)
    temporary = path.with_suffix(".json.tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=1)
    os.replace(temporary, path)


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def short_id(*parts) -> str:
    return hashlib.sha256("\x1f".join(str(part) for part in parts).encode()).hexdigest()[:12]


def digest(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            sha.update(block)
    return sha.hexdigest()


def files_in(base: Path) -> list:
    if not base.is_dir():
        return []
    found = []
    for root, dirs, names in os.walk(base):
        dirs[:] = sorted(name for name in dirs if not name.startswith("."))
        for name in sorted(names):
            path = Path(root) / name
            if name.startswith(".") or path.is_symlink() or path.suffix.casefold() not in SUFFIXES:
                continue
            found.append(path)
    return found


# ---------- reading ----------

def tool(config, compiler=None, run=subprocess.run) -> Path:
    """The reader, compiled once into data/.tools from lab_read.swift (a new build when the source changes)."""
    source = SWIFT.read_bytes()
    target = config.data_dir / ".tools" / f"lab-read-{hashlib.sha256(source).hexdigest()[:12]}"
    if target.is_file():
        return target
    if compiler is None:
        from .mac_app import NeedsTools as AppNeedsTools, swift_compiler
        try:
            compiler = swift_compiler(run)
        except AppNeedsTools as error:
            raise NeedsTools(str(error)) from None
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = target.with_suffix(".building")
    done = run([*compiler, "-O", "-o", str(temporary), str(SWIFT)], capture_output=True, text=True, timeout=600)
    if done.returncode != 0 or not temporary.is_file():
        raise NeedsTools("The lab reader did not compile: " + (done.stderr or "").strip()[-400:])
    os.replace(temporary, target)
    return target


def read_files(config, paths: list, run=subprocess.run) -> list:
    """[{"file", "pages": [{"text", "how"}], "error"}] for each path, from the compiled reader."""
    if not paths:
        return []
    reader = tool(config, run=run)
    done = run([str(reader), "--lang", config.language, *map(str, paths)], capture_output=True, timeout=120 + 90 * len(paths))
    if done.returncode != 0:
        raise RuntimeError("The lab reader stopped: " + done.stderr.decode("utf-8", "replace").strip()[-300:])
    return json.loads(done.stdout.decode("utf-8"))


def scan(config, demo: bool = False, read=None, today: date | None = None) -> dict:
    """Reads the new and changed files of the labs folder. read(paths) defaults to the compiled reader."""
    base = folder(config, demo)
    today = today or datetime.now(config.tz).date()
    with locked(config, demo):
        data = load(config, demo)
        waiting = []
        for path in files_in(base):
            name = str(path.relative_to(base))
            known = data["files"].get(name)
            sha = digest(path)
            if known and known.get("sha256") == sha and known.get("status") not in ("needs_tools", "failed"):
                continue
            waiting.append((name, path, sha))
        if not waiting:
            return {"read": 0, "files": len(data["files"])}
        try:
            output = (read or (lambda paths: read_files(config, paths)))([path for _, path, _ in waiting])
            problem = None
        except NeedsTools as error:
            output, problem = [], ("needs_tools", str(error))
        except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as error:
            output, problem = [], ("failed", str(error)[:300])
        by_path = {str(item.get("file")): item for item in output if isinstance(item, dict)}
        counts = {"read": 0, "sure": 0, "queued": 0}
        for name, path, sha in waiting:
            forget(data, name)
            item = by_path.get(str(path))
            if problem or not item:
                data["files"][name] = {"sha256": sha, "checked": now(), "status": problem[0] if problem else "failed",
                                       "note": problem[1] if problem else "no answer from the reader"}
                continue
            pages = [page for page in item.get("pages") or [] if isinstance(page, dict)]
            entry = {"sha256": sha, "checked": now(), "pages": len(pages), "how": sorted({p.get("how") for p in pages if p.get("how")})}
            if item.get("error"):
                entry["status"] = {"locked": "locked", "unreadable": "unreadable"}.get(item["error"], "failed")
                data["files"][name] = entry
                continue
            if not any((page.get("text") or "").strip() for page in pages):
                entry["status"] = "empty"
                data["files"][name] = entry
                continue
            parsed = labs_parse.parse(pages, today)
            entry.update(status="read", date=parsed["date"], date_basis=parsed["date_basis"], lab=parsed["lab"])
            sure = queued = 0
            for row in parsed["rows"]:
                fields = {key: row[key] for key in FIELDS if row.get(key) is not None}
                if row["problems"]:
                    data["queue"].append({"id": short_id(name, sha, row["page"], row["line"]), "file": name, "page": row["page"],
                                          "line": row["line"], "reasons": sorted(set(row["problems"])), "lab": parsed["lab"],
                                          "parsed": {**fields, "date": parsed["date"]}, "proposal": None, "added": now()})
                    queued += 1
                else:
                    data["results"].append(result(fields, parsed["date"], parsed["lab"], name, row["page"], row["line"],
                                                  read_by="parser", confirmed=False, fixed=False))
                    sure += 1
            entry.update(sure=sure, queued=queued)
            data["files"][name] = entry
            counts["read"] += 1
            counts["sure"] += sure
            counts["queued"] += queued
        save(config, data, demo)
        if problem:
            counts["problem"] = problem[0]
            counts["note"] = problem[1]
        return counts


def forget(data: dict, name: str) -> None:
    """A changed file is a new file: what came from its old version goes."""
    data["results"] = [row for row in data["results"] if row.get("file") != name]
    data["queue"] = [row for row in data["queue"] if row.get("file") != name]
    data["skipped"] = [row for row in data["skipped"] if row.get("file") != name]


def result(fields: dict, day, lab, file, page, line, read_by: str, confirmed: bool, fixed: bool) -> dict:
    row = {key: fields[key] for key in FIELDS if fields.get(key) is not None}
    if not row.get("analyte"):
        row["analyte"] = labs_parse.analyte(row.get("name") or "")
    row.update(id=short_id(file, page, line or "", row.get("name"), row.get("value"), day), date=day, lab=lab, file=file, page=page,
               line=line, read_by=read_by, confirmed=confirmed, fixed=fixed)
    return {key: value for key, value in row.items() if value is not None}


# ---------- the queue: proposals from the agent, decisions from the person ----------

def clean(values: dict, today: date) -> dict:
    """Checked fields of a proposal or a fix: a name, a number, a unit, an optional range and a day not in the future."""
    out = {}
    name = str(values.get("name") or "").strip()
    if not name or len(name) > 80:
        raise ValueError("name")
    out["name"] = name
    try:
        out["value"] = float(str(values.get("value")).replace(",", "."))
    except (TypeError, ValueError):
        raise ValueError("value") from None
    if values.get("op") in ("<", ">", "<=", ">="):
        out["op"] = values["op"]
    unit = str(values.get("unit") or "").strip()
    if len(unit) > 24:
        raise ValueError("unit")
    out["unit"] = unit
    for side in ("low", "high"):
        if values.get(side) not in (None, ""):
            try:
                out[side] = float(str(values[side]).replace(",", "."))
            except ValueError:
                raise ValueError(side) from None
    if out.get("low") is not None and out.get("high") is not None and out["low"] > out["high"]:
        raise ValueError("range")
    for side in ("low_open", "high_open"):
        if values.get(side):
            out[side] = True
    day = str(values.get("date") or "")
    try:
        if date.fromisoformat(day) > today or len(day) != 10:
            raise ValueError
    except ValueError:
        raise ValueError("date") from None
    out["date"] = day
    key = values.get("analyte")
    out["analyte"] = key if key in labs_parse.ANALYTES else labs_parse.analyte(name)
    if out["analyte"] and labs_parse.to_main(out["analyte"], out["value"], unit) is None:
        out["analyte"] = None  # a unit this test cannot be converted from: kept as its own series, by its printed name
    if values.get("reference"):
        out["reference"] = str(values["reference"])[:40]
    printed = values.get("printed")
    out["printed"] = str(printed)[:20] if printed else (out.get("op") or "") + format(out["value"], "g")
    return out


def propose(config, item_id: str, values: dict, demo: bool = False, today: date | None = None) -> dict:
    """The agent's reading of a queued row. It stays in the queue until the person confirms it."""
    today = today or datetime.now(config.tz).date()
    with locked(config, demo):
        data = load(config, demo)
        item = next((row for row in data["queue"] if row["id"] == item_id), None)
        if not item:
            raise KeyError(item_id)
        item["proposal"] = {**clean(values, today), "by": "model", "at": now()}
        save(config, data, demo)
        return item


def add(config, file: str, page: int, values: dict, demo: bool = False, today: date | None = None) -> dict:
    """A row the agent read itself from a file the reader could not read well. It waits in the queue like any other."""
    today = today or datetime.now(config.tz).date()
    base = folder(config, demo)
    path = (base / file).resolve()
    if not path.is_file() or base.resolve() not in path.parents:
        raise FileNotFoundError(file)
    proposal = {**clean(values, today), "by": "model", "at": now()}
    with locked(config, demo):
        data = load(config, demo)
        item = {"id": short_id(file, page, proposal["name"], proposal["value"], proposal["date"]), "file": file, "page": int(page),
                "line": "", "reasons": ["model"], "lab": None, "parsed": {}, "proposal": proposal, "added": now()}
        data["queue"] = [row for row in data["queue"] if row["id"] != item["id"]] + [item]
        save(config, data, demo)
        return item


def review(config, item_id: str, action: str, values: dict | None = None, demo: bool = False, today: date | None = None) -> dict:
    """The person's decision on one queued row: confirm (as proposed or as parsed), fix (their own values), skip."""
    today = today or datetime.now(config.tz).date()
    if action not in ("confirm", "fix", "skip"):
        raise ValueError("action")
    with locked(config, demo):
        data = load(config, demo)
        item = next((row for row in data["queue"] if row["id"] == item_id), None)
        if not item:
            raise KeyError(item_id)
        reply = {"id": item_id, "action": action}
        if action == "skip":
            data["skipped"].append({"id": item_id, "file": item["file"], "line": item.get("line"), "at": now()})
        else:
            proposal = item.get("proposal")
            base = {key: value for key, value in (proposal or item.get("parsed") or {}).items() if key not in ("by", "at")}
            fields = clean({**base, **(values or {})} if action == "fix" else base, today)
            try:
                fixed = action == "fix" and fields != clean(base, today)
            except ValueError:
                fixed = action == "fix"  # the parser's reading was incomplete: the person filled it in
            row = result(fields, fields["date"], item.get("lab"), item["file"], item["page"], item.get("line"),
                         read_by="model" if proposal else "parser", confirmed=True, fixed=fixed)
            data["results"] = [old for old in data["results"] if old["id"] != row["id"]] + [row]
            reply["result"] = row
        data["queue"] = [row for row in data["queue"] if row["id"] != item_id]
        save(config, data, demo)
        return reply


# ---------- what the page shows ----------

def enriched(row: dict) -> dict:
    """A result with its place against the lab's range and, where the unit allows, the value in the test's main unit."""
    out = dict(row)
    out["status"] = labs_parse.status(row.get("value"), row.get("op"), row.get("low"), row.get("high"),
                                      row.get("low_open", False), row.get("high_open", False))
    key = row.get("analyte")
    if key in labs_parse.ANALYTES:
        main = labs_parse.to_main(key, row.get("value"), row.get("unit") or "")
        if main is not None:
            group, unit, _, _ = labs_parse.ANALYTES[key]
            out.update(series=key, group=group, main=main, main_unit=unit,
                       main_low=labs_parse.to_main(key, row.get("low"), row.get("unit") or ""),
                       main_high=labs_parse.to_main(key, row.get("high"), row.get("unit") or ""))
            return out
    out.update(series="name:" + labs_parse.fold(row.get("name") or "") + "|" + labs_parse.unit_key(row.get("unit") or ""),
               group="other", main=row.get("value"), main_unit=row.get("unit") or "", main_low=row.get("low"), main_high=row.get("high"))
    return out


def summary(config, demo: bool = False) -> dict:
    data = load(config, demo)
    base = folder(config, demo)
    present = {str(path.relative_to(base)): path for path in files_in(base)}
    files = []
    for name, path in present.items():
        entry = data["files"].get(name)
        files.append({"name": name, **({k: v for k, v in entry.items() if k != "sha256"} if entry else {"status": "new"})})
    for name, entry in data["files"].items():
        if name not in present:
            files.append({"name": name, **{k: v for k, v in entry.items() if k != "sha256"}, "status": "gone"})
    results = sorted((enriched(row) for row in data["results"]), key=lambda row: (row.get("date") or "", row.get("file"), row.get("page", 0)))
    queue = sorted(data["queue"], key=lambda row: (row["file"], row["page"], row.get("added", "")))
    return {"folder": str(base), "exists": base.is_dir(), "files": sorted(files, key=lambda f: f["name"]), "results": results,
            "queue": queue, "groups": list(labs_parse.GROUPS), "reader": READER.get(path_for(config, demo), {"running": False})}


# The page's «Read new files» runs the scan in the background; the page asks for /api/labs until it is done.
READER: dict = {}
_READER_LOCK = threading.Lock()


def scan_in_background(config, demo: bool = False) -> dict:
    key = path_for(config, demo)
    with _READER_LOCK:
        state = READER.get(key) or {"running": False}
        if state.get("running"):
            return state
        READER[key] = state = {"running": True, "started": now()}

    def work():
        try:
            outcome = scan(config, demo)
            READER[key] = {"running": False, "finished": now(), **outcome}
        except Exception as error:  # the page shows it; the server keeps going
            READER[key] = {"running": False, "finished": now(), "problem": "failed", "note": str(error)[:300]}

    threading.Thread(target=work, daemon=True).start()
    return state
