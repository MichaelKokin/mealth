"""The medical record: the person's own answers (the questionnaire) and entries read from the documents in records/medical.

    questionnaire → the person's words, every field optional, kept as structured lists and editable on the page
    documents     → read on this Mac by the same reader as lab files (PDFKit for text PDFs, Vision for scans and photos)
    entries       → the agent reads the text and proposes one entry per document or visit: the date, the type, the
                    specialist or clinic, and the findings, conclusions and instructions as the document writes them

An entry the agent proposes waits in the review queue; only the person turns it into an entry (confirm, fix, skip),
exactly as with lab rows. Nothing waiting in the queue is shown anywhere else. MEALTH quotes what the document says and
labels it as the document's wording; it never rewrites a doctor's words into a diagnosis and adds no interpretation.
Every quoted line is checked against the file's own text, and a line that is not there is marked for the person.

Kept in data/medical.json (data/demo-medical.json for the demo), mode 0600, never in git, never sent anywhere.
"""
from __future__ import annotations

import json
import os
import re
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

from . import labs, topics

PROFILE = {  # section: its fields, the first one required for an item to count
    "conditions": ("name", "since", "note"),
    "surgeries": ("name", "date", "note"),
    "allergies": ("name", "reaction"),
    "medicines": ("name", "dose", "schedule", "since"),
    "family": ("relative", "condition"),
    "vaccinations": ("name", "date"),
    "doctors": ("name", "specialty", "clinic"),
    "goals": ("text",),
}
TYPES = ("visit", "specialist", "discharge", "imaging", "endoscopy", "prescription", "vaccination", "other")
QUOTED = ("findings", "conclusions", "instructions", "conditions")  # the document's own words, never rewritten
ITEMS, FIELD, LINE, LINES = 40, 160, 600, 20
EMPTY = {"version": 1, "profile": {}, "profile_updated": None, "files": {}, "texts": {}, "entries": [], "queue": [], "skipped": [],
         "topic_status": {}}


def folder(config, demo: bool = False) -> Path:
    return (config.data_dir / "demo-records" / "medical") if demo else (config.records_dir / "medical")


def path_for(config, demo: bool = False) -> Path:
    return config.data_dir / ("demo-medical.json" if demo else "medical.json")


def locked(config, demo: bool = False):
    return labs.locked_file(path_for(config, demo))


def load(config, demo: bool = False) -> dict:
    path = path_for(config, demo)
    base = json.loads(json.dumps(EMPTY))
    if not path.is_file():
        return base
    data = json.loads(path.read_text(encoding="utf-8"))
    return {**base, **(data if isinstance(data, dict) else {})}


def save(config, data: dict, demo: bool = False) -> None:
    labs.write_private(path_for(config, demo), data)


# ---------- the questionnaire ----------

def _text(value, limit: int = FIELD) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def clean_profile(values: dict) -> dict:
    """Only the known sections and fields, short strings, empty items dropped. Every section may be missing."""
    if not isinstance(values, dict):
        raise ValueError("profile")
    out = {}
    for section, fields in PROFILE.items():
        items = values.get(section) or []
        if not isinstance(items, list):
            raise ValueError(section)
        kept = []
        for item in items[:ITEMS]:
            if isinstance(item, str):
                item = {fields[0]: item}
            if not isinstance(item, dict):
                raise ValueError(section)
            row = {field: _text(item.get(field)) for field in fields if _text(item.get(field))}
            if row.get(fields[0]):
                kept.append(row)
        if kept:
            out[section] = kept
    return out


def set_profile(config, values: dict, demo: bool = False) -> dict:
    profile = clean_profile(values)
    with locked(config, demo):
        data = load(config, demo)
        data["profile"], data["profile_updated"] = profile, labs.now()
        save(config, data, demo)
    return profile


# ---------- reading the documents ----------

def scan(config, demo: bool = False, read=None) -> dict:
    """Reads the new and changed files of records/medical and keeps their text for the agent. No model here."""
    base = folder(config, demo)
    with locked(config, demo):
        data = load(config, demo)
        waiting = []
        for path in labs.files_in(base):
            name = str(path.relative_to(base))
            known = data["files"].get(name)
            sha = labs.digest(path)
            if known and known.get("sha256") == sha and known.get("status") not in ("needs_tools", "failed"):
                continue
            waiting.append((name, path, sha))
        if not waiting:
            return {"read": 0, "files": len(data["files"])}
        try:
            output = (read or (lambda paths: labs.read_files(config, paths)))([path for _, path, _ in waiting])
            problem = None
        except labs.NeedsTools as error:
            output, problem = [], ("needs_tools", str(error))
        except (RuntimeError, OSError, ValueError) as error:
            output, problem = [], ("failed", str(error)[:300])
        by_path = {str(item.get("file")): item for item in output if isinstance(item, dict)}
        count = 0
        for name, path, sha in waiting:
            data["queue"] = [row for row in data["queue"] if row.get("file") != name]  # a new version is read anew
            data["texts"].pop(name, None)
            item = by_path.get(str(path))
            if problem or not item:
                data["files"][name] = {"sha256": sha, "checked": labs.now(), "status": problem[0] if problem else "failed",
                                       "note": problem[1] if problem else "no answer from the reader"}
                continue
            pages = [page for page in item.get("pages") or [] if isinstance(page, dict)]
            entry = {"sha256": sha, "checked": labs.now(), "pages": len(pages), "how": sorted({p.get("how") for p in pages if p.get("how")})}
            if item.get("error"):
                entry["status"] = {"locked": "locked", "unreadable": "unreadable"}.get(item["error"], "failed")
            elif not any((page.get("text") or "").strip() for page in pages):
                entry["status"] = "empty"
            else:
                entry["status"] = "read"
                data["texts"][name] = [str(page.get("text") or "") for page in pages]
                count += 1
            data["files"][name] = entry
        save(config, data, demo)
        reply = {"read": count, "files": len(data["files"])}
        if problem:
            reply.update(problem=problem[0], note=problem[1])
        return reply


def text_of(config, name: str, demo: bool = False) -> list:
    """The pages of a file as the reader gave them: what the agent reads to propose an entry."""
    data = load(config, demo)
    if name not in data["texts"]:
        raise KeyError(name)
    return data["texts"][name]


def _plain(text: str) -> str:
    text = str(text or "").casefold().replace("­", "")
    text = re.sub(r"-\s*\n\s*", "", text)  # a word broken across lines
    text = text.translate(str.maketrans({"«": '"', "»": '"', "“": '"', "”": '"', "’": "'", "–": "-", "—": "-", "ё": "е"}))
    return re.sub(r"[^\w%/.,:;()+\-<>=\"']+", " ", text).strip()


def unquoted(entry: dict, pages: list | None) -> list:
    """The quoted lines of an entry that are not in the file's text (empty when there is no text to check against)."""
    if not pages:
        return []
    whole = " ".join(_plain(page) for page in pages)
    whole = re.sub(r"\s+", " ", whole)
    missing = []
    lines = [line for key in QUOTED for line in entry.get(key) or []]
    lines += [item["what"] for item in entry.get("followups") or [] if item.get("what")]
    lines += [item["name"] for item in entry.get("medicines") or [] if item.get("name")]
    for line in lines:
        needle = re.sub(r"\s+", " ", _plain(line))
        if needle and needle not in whole:
            missing.append(line)
    return missing


def _day(value, today: date, field: str, required: bool = True) -> str | None:
    text = str(value or "").strip()
    if not text and not required:
        return None
    try:
        if len(text) != 10 or date.fromisoformat(text) > today and field != "due":
            raise ValueError
        date.fromisoformat(text)
    except ValueError:
        raise ValueError(field) from None
    return text


def clean_entry(values: dict, today: date) -> dict:
    """The fields of one entry: checked lengths, a real date, the document's lines as lists of strings."""
    if not isinstance(values, dict):
        raise ValueError("entry")
    out = {"date": _day(values.get("date"), today, "date"), "type": values.get("type") if values.get("type") in TYPES else "other"}
    title = _text(values.get("title"), 120)
    if not title:
        raise ValueError("title")
    out["title"] = title
    for key, allowed in (("topic", topics.IDS), ("event", topics.EVENTS)):
        if values.get(key) in allowed:
            out[key] = values[key]
    for key in ("specialty", "clinic", "doctor"):
        if _text(values.get(key), 80):
            out[key] = _text(values.get(key), 80)
    for key in QUOTED:
        lines = values.get(key) or []
        if isinstance(lines, str):
            lines = [line for line in lines.splitlines()]
        if not isinstance(lines, list):
            raise ValueError(key)
        kept = [_text(line, LINE) for line in lines[:LINES] if _text(line, LINE)]
        if kept:
            out[key] = kept
    follow = []
    for item in (values.get("followups") or [])[:LINES]:
        if isinstance(item, str):
            item = {"what": item}
        if not isinstance(item, dict) or not _text(item.get("what"), 300):
            raise ValueError("followups")
        row = {"what": _text(item.get("what"), 300)}
        if item.get("due"):
            row["due"] = _day(item["due"], today, "due")
        follow.append(row)
    if follow:
        out["followups"] = follow
    for key, fields in (("medicines", ("name", "dose")), ("vaccinations", ("name", "date"))):
        kept = []
        for item in (values.get(key) or [])[:LINES]:
            if isinstance(item, str):
                item = {"name": item}
            if not isinstance(item, dict) or not _text(item.get("name")):
                raise ValueError(key)
            kept.append({field: _text(item.get(field)) for field in fields if _text(item.get(field))})
        if kept:
            out[key] = kept
    return out


def _item(file: str, page: int, entry: dict, pages, by: str) -> dict:
    missing = unquoted(entry, pages)
    reasons = ["model"] + (["not_in_text"] if missing else []) + ([] if pages else ["no_text"])
    return {"id": labs.short_id(file, page, entry["date"], entry["title"]), "file": file, "page": int(page), "reasons": reasons,
            "proposal": {**entry, "by": by, "at": labs.now()}, "unquoted": missing, "added": labs.now()}


def propose(config, file: str, page: int, values: dict, demo: bool = False, today: date | None = None, by: str = "model") -> dict:
    """The agent's reading of a document. It waits in the queue until the person confirms it."""
    today = today or datetime.now(config.tz).date()
    base = folder(config, demo)
    path = (base / file).resolve()
    if not path.is_file() or base.resolve() not in path.parents:
        raise FileNotFoundError(file)
    if int(page) < 1:
        raise ValueError("page")
    entry = clean_entry(values, today)
    with locked(config, demo):
        data = load(config, demo)
        item = _item(file, page, entry, data["texts"].get(file), by)
        data["queue"] = [row for row in data["queue"] if row["id"] != item["id"]] + [item]
        save(config, data, demo)
        return item


def review(config, item_id: str, action: str, values: dict | None = None, demo: bool = False, today: date | None = None) -> dict:
    """The person's decision on one queued entry: confirm it as proposed, fix it with their own values, or skip it."""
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
            data["skipped"].append({"id": item_id, "file": item["file"], "at": labs.now()})
        else:
            proposal = {key: value for key, value in item["proposal"].items() if key not in ("by", "at")}
            entry = clean_entry({**proposal, **(values or {})} if action == "fix" else proposal, today)
            fixed = action == "fix" and entry != clean_entry(proposal, today)
            row = {**entry, "id": item_id, "file": item["file"], "page": item["page"], "read_by": item["proposal"].get("by", "model"),
                   "confirmed": True, "fixed": fixed, "unquoted": unquoted(entry, data["texts"].get(item["file"])), "at": labs.now()}
            data["entries"] = [old for old in data["entries"] if old["id"] != item_id] + [row]
            reply["entry"] = row
        data["queue"] = [row for row in data["queue"] if row["id"] != item_id]
        save(config, data, demo)
        return reply


def set_topic_status(config, topic: str, status: str | None, demo: bool = False) -> dict:
    """The person's own status for a topic; None gives the choice back to the agent and the rules."""
    if topic not in topics.IDS or (status is not None and status not in topics.STATUSES):
        raise ValueError("status")
    with locked(config, demo):
        data = load(config, demo)
        if status:
            data["topic_status"][topic] = status
        else:
            data["topic_status"].pop(topic, None)
        save(config, data, demo)
        return dict(data["topic_status"])


def agent_part(config, demo: bool = False) -> dict:
    """What the agent wrote with its overview about the record: topics (status, summary) and action cards."""
    try:
        written = json.loads((config.data_dir / ("demo-overview.json" if demo else "overview.json")).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {"topics": written.get("topics") or {}, "actions": written.get("actions") or [], "written": written.get("written"),
            "model": written.get("model")}


# ---------- dates the documents name ----------

NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "six": 6, "twelve": 12, "a": 1, "an": 1,
           "один": 1, "одну": 1, "один-два": 2, "два": 2, "две": 2, "три": 3, "четыре": 4, "шесть": 6, "двенадцать": 12,
           "un": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "seis": 6, "doce": 12}
UNITS = (("day", 1), ("week", 7), ("month", 30), ("year", 365), ("дн", 1), ("ден", 1), ("недел", 7), ("месяц", 30),
         ("год", 365), ("лет", 365), ("día", 1), ("dia", 1), ("semana", 7), ("mes", 30), ("año", 365), ("ano", 365))
INTERVAL = re.compile(r"(?:\b(?:in|after|within)\s+(?P<en>\d+|one|two|three|four|six|twelve|an?)\s+(?P<enu>days?|weeks?|months?|years?)\b"
                      r"|через\s+(?:(?P<ru>\d+|одну|один|два|две|три|четыре|шесть|двенадцать)\s+)?(?P<ruu>дн\w*|день|недел\w*|месяц\w*|год\w*|лет)"
                      r"|через\s+(?P<half>полгода)"
                      r"|\b(?:en|dentro\s+de|tras)\s+(?P<es>\d+|un|una|dos|tres|cuatro|seis|doce)\s+(?P<esu>d[ií]as?|semanas?|mes(?:es)?|años?))",
                      re.IGNORECASE)
DATED = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b|\b(\d{1,2})[./](\d{1,2})[./](\d{4})\b")


def _months(start: date, months: int) -> date:
    year, month = divmod(start.month - 1 + months, 12)
    day = min(start.day, [31, 29 if (start.year + year) % 4 == 0 and ((start.year + year) % 100 or (start.year + year) % 400 == 0) else 28,
                          31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month])
    return date(start.year + year, month + 1, day)


def due_in(text: str, written: date) -> tuple | None:
    """A date a line names: written out («by 15.03.2027») or as an interval from the document's date («in 6 months»,
    «через полгода», «en 3 meses»). Returns (YYYY-MM-DD, "written" | "interval") or None."""
    for match in DATED.finditer(text):
        try:
            found = date(int(match[1]), int(match[2]), int(match[3])) if match[1] else date(int(match[6]), int(match[5]), int(match[4]))
        except ValueError:
            continue
        if found > written:
            return found.isoformat(), "written"
    match = INTERVAL.search(text)
    if not match:
        return None
    if match["half"]:
        return _months(written, 6).isoformat(), "interval"
    word = (match["en"] or match["ru"] or match["es"] or "1").lower()
    count = int(word) if word.isdigit() else NUMBERS.get(word, 1)
    unit = (match["enu"] or match["ruu"] or match["esu"]).lower()
    days = next(size for stem, size in UNITS if unit.startswith(stem))
    if days == 30:
        return _months(written, count).isoformat(), "interval"
    if days == 365:
        return _months(written, 12 * count).isoformat(), "interval"
    return (written + timedelta(days=days * count)).isoformat(), "interval"


def followups(entries: list, today: date) -> list:
    """What the confirmed entries say should happen by a date: their own follow-ups and the instruction lines that name a
    date or an interval. Each keeps the document's words and the entry it came from."""
    out, seen = [], set()
    for entry in entries:
        written = date.fromisoformat(entry["date"])
        lines = [(item["what"], item.get("due")) for item in entry.get("followups") or []]
        lines += [(line, None) for line in entry.get("instructions") or []]
        for what, due in lines:
            basis = "given"
            if not due:
                found = due_in(what, written)
                if not found:
                    continue
                due, basis = found
            key = (entry["id"], what)
            if key in seen:
                continue
            seen.add(key)
            out.append({"what": what, "due": due, "basis": basis, "entry": entry["id"], "date": entry["date"], "title": entry["title"],
                        "file": entry["file"], "page": entry["page"], "passed": due < today.isoformat()})
    return sorted(out, key=lambda item: (item["due"], item["what"]))


# ---------- what the page shows ----------

def summary(config, demo: bool = False, today: date | None = None) -> dict:
    """Only confirmed entries count; the queue is shown apart, as entries waiting for the person."""
    today = today or datetime.now(config.tz).date()
    data = load(config, demo)
    base = folder(config, demo)
    present = {str(path.relative_to(base)): path for path in labs.files_in(base)}
    entries = sorted((row for row in data["entries"] if row.get("confirmed")), key=lambda row: (row["date"], row["title"]), reverse=True)
    files = []
    for name in sorted(set(present) | set(data["files"])):
        entry = data["files"].get(name)
        info = {key: value for key, value in (entry or {"status": "new"}).items() if key != "sha256"}
        if name not in present:
            info["status"] = "gone"
        info.update(name=name, entries=sum(1 for row in entries if row["file"] == name),
                    waiting=sum(1 for row in data["queue"] if row["file"] == name))
        files.append(info)
    profile = data["profile"] or {}
    by_entry = lambda row: {"entry": row["id"], "date": row["date"], "title": row["title"], "file": row["file"], "page": row["page"]}
    conditions = [{"name": item["name"], "since": item.get("since"), "note": item.get("note"), "source": "questionnaire"}
                  for item in profile.get("conditions", [])]
    conditions += [{"name": line, "source": "document", **by_entry(row)} for row in entries for line in row.get("conditions") or []]
    medicines = [{**item, "source": "questionnaire"} for item in profile.get("medicines", [])]
    medicines += [{**item, "source": "document", **by_entry(row)} for row in entries for item in row.get("medicines") or []]
    vaccinations = [{**item, "source": "questionnaire"} for item in profile.get("vaccinations", [])]
    vaccinations += [{**item, "source": "document", **by_entry(row), "date": item.get("date") or row["date"]}
                     for row in entries for item in row.get("vaccinations") or []]
    queue = sorted(({**row, "page_text": (data["texts"].get(row["file"]) or [""])[row["page"] - 1][:4000]
                     if len(data["texts"].get(row["file"]) or []) >= row["page"] else ""} for row in data["queue"]),
                   key=lambda row: (row["file"], row["page"]))
    follow = followups(entries, today)
    agent = agent_part(config, demo)
    lab_summary = labs.summary(config, demo)
    grouped = topics.build(entries, follow, lab_summary, today, data.get("topic_status") or {}, agent.get("topics"))
    # «Current» lists leave out what a document named in a topic that is now in the past (a sprain that ended).
    past = {topic["id"] for topic in grouped["topics"] if topic["status"] == "past"}
    ended = {row["id"] for row in entries if topics.topic_of(row) in past}
    conditions = [item for item in conditions if item.get("entry") not in ended]
    medicines = [item for item in medicines if item.get("entry") not in ended]
    for entry in entries:
        entry["topic"], entry["event"] = topics.topic_of(entry), topics.event_of(entry)
    results = lab_summary["results"]
    minis = {}
    for card in grouped["actions"] + (agent.get("actions") or []):
        row = next((r for r in results if r["id"] == card.get("lab")), None)
        if row and row["id"] not in minis:
            same = sorted((r for r in results if (r.get("series") or r.get("name")) == (row.get("series") or row.get("name"))
                           and isinstance(r.get("main"), (int, float))), key=lambda r: r["date"])
            minis[row["id"]] = {"series": row.get("series"), "name": row.get("name"), "value": row.get("main"), "unit": row.get("main_unit"),
                                "status": row.get("status"), "date": row.get("date"), "low": row.get("main_low"), "high": row.get("main_high"),
                                "points": [{"date": r["date"], "v": r["main"], "out": r.get("status") in ("high", "low")} for r in same],
                                "since": same[0]["date"][:4] if same else None}
    return {"folder": str(base), "exists": base.is_dir(), "files": files, "profile": profile,
            "topics": grouped["topics"], "actions": grouped["actions"], "labs_mini": minis, "agent_actions": agent.get("actions") or [],
            "agent": {"model": agent.get("model"), "written": agent.get("written")} if agent.get("written") else None,
            "first_year": grouped["first_year"], "updated": max([row.get("at") or "" for row in entries] + [data.get("profile_updated") or ""]) or None,
            "profile_updated": data["profile_updated"], "entries": entries, "queue": queue,
            "followups": follow, "conditions": conditions, "medicines": medicines,
            "allergies": profile.get("allergies", []), "vaccinations": sorted(vaccinations, key=lambda v: v.get("date") or "", reverse=True),
            "types": [kind for kind in TYPES if any(row["type"] == kind for row in entries)],
            "specialties": sorted({row["specialty"] for row in entries if row.get("specialty")}),
            "reader": READER.get(path_for(config, demo), {"running": False})}


READER: dict = {}
_READER_LOCK = threading.Lock()


def scan_in_background(config, demo: bool = False) -> dict:
    key = path_for(config, demo)
    with _READER_LOCK:
        state = READER.get(key) or {"running": False}
        if state.get("running"):
            return state
        READER[key] = state = {"running": True, "started": labs.now()}

    def work():
        try:
            READER[key] = {"running": False, "finished": labs.now(), **scan(config, demo)}
        except Exception as error:  # the page shows it; the server keeps going
            READER[key] = {"running": False, "finished": labs.now(), "problem": "failed", "note": str(error)[:300]}

    threading.Thread(target=work, daemon=True).start()
    return state


def file_path(config, name: str, demo: bool = False) -> Path | None:
    base = folder(config, demo).resolve()
    path = (base / name).resolve()
    return path if path.is_file() and base in path.parents and not os.path.islink(base / name) else None
