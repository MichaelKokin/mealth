"""The daily check: does anything new need the agent today? Cheap, local, no model.

It takes a fingerprint of the inputs: the files in records/medical and records/labs (size and time), the last day each
device route brought, the questionnaire, and the follow-up dates already reached. When nothing differs from the
fingerprint the agent last processed, the day is quiet: it says so, calls no model and leaves the overview as it is.
When something differs, it reads the new files on this Mac (no model) and writes data/daily-task.json listing exactly
what is new, for the agent. The agent proposes entries, then saves its overview (`mealth overview save`), which marks
the task done. Until then the task stays, and the next check adds to it.

Scheduling is the person's choice: SKILL.md has a launchd template, installed only after they agree.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from pathlib import Path

from . import labs, medical

EXIT_QUIET, EXIT_CHANGED = 0, 10


def state_path(config, demo: bool = False) -> Path:
    return config.data_dir / ("demo-daily.json" if demo else "daily.json")


def task_path(config, demo: bool = False) -> Path:
    return config.data_dir / ("demo-daily-task.json" if demo else "daily-task.json")


def _load(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def fingerprint(store, config, demo: bool = False, today: date | None = None) -> dict:
    today = today or datetime.now(config.tz).date()
    files = {}
    for kind, base in (("medical", medical.folder(config, demo)), ("labs", labs.folder(config, demo))):
        for path in labs.files_in(base):
            stat = path.stat()
            files[f"{kind}/{path.relative_to(base)}"] = [stat.st_size, stat.st_mtime_ns]
    data = medical.load(config, demo)
    profile = hashlib.sha256(json.dumps(data["profile"], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    entries = [row for row in data["entries"] if row.get("confirmed")]
    due = sorted({f"{item['entry']}|{item['due']}" for item in medical.followups(entries, today) if item["due"] <= today.isoformat()})
    return {"files": files, "devices": store.last_days() if store else {}, "profile": profile, "due": due}


def changes(old: dict | None, new: dict) -> dict:
    """Exactly what differs: files new, changed or gone, device routes with a newer last day, a questionnaire edit,
    and follow-up dates reached since."""
    old = old or {}
    before, now = old.get("files") or {}, new["files"]
    out = {"files_new": sorted(set(now) - set(before)), "files_changed": sorted(name for name in now if name in before and before[name] != now[name]),
           "files_gone": sorted(set(before) - set(now)),
           "devices": [{"route": route, "from": (old.get("devices") or {}).get(route), "to": day}
                       for route, day in sorted(new["devices"].items()) if day and day > ((old.get("devices") or {}).get(route) or "")],
           "profile": bool(old) and old.get("profile") != new["profile"],
           "due_reached": sorted(set(new["due"]) - set(old.get("due") or []))}
    return {key: value for key, value in out.items() if value}


STEPS = (
    "Read this task, then only what it names. Read as little health data as you can.",
    "New or changed files in medical/: `python3 -m mealth medical text FILE` gives the text; for each document or visit, "
    "`python3 -m mealth medical propose FILE --page N --json -` with the date, type, specialist or clinic, and findings, "
    "conclusions and instructions copied word for word. Never rephrase a doctor's words, never add a diagnosis.",
    "New or changed files in labs/: `python3 -m mealth labs queue`, then `labs propose` for rows you can read in the file.",
    "Write the overview in the page's language (what changed, what is due, topics for the next visit, what data is "
    "missing); every sentence names its sources. Facts to start from: `python3 -m mealth overview facts`.",
    "Save it: `python3 -m mealth overview save -` (JSON on stdin). That marks this task done.",
)


def run(store, config, demo: bool = False, today: date | None = None, read=None) -> dict:
    today = today or datetime.now(config.tz).date()
    state_file, task_file = state_path(config, demo), task_path(config, demo)
    state = _load(state_file)
    new = fingerprint(store, config, demo, today)
    found = changes(state.get("seen"), new)
    state["checked"] = labs.now()
    if not found:
        state["last"] = "quiet"
        labs.write_private(state_file, state)
        return {"quiet": True, "checked": state["checked"]}
    reading = {}
    if any(name.startswith("medical/") for name in found.get("files_new", []) + found.get("files_changed", [])):
        reading["medical"] = medical.scan(config, demo, read=read)
    if any(name.startswith("labs/") for name in found.get("files_new", []) + found.get("files_changed", [])):
        reading["labs"] = labs.scan(config, demo, read=read, today=today)
    task = {"created": _load(task_file).get("created") or labs.now(), "updated": labs.now(), "changes": found, "reading": reading,
            "waiting": {"medical": len(medical.load(config, demo)["queue"]), "labs": len(labs.load(config, demo)["queue"])},
            "fingerprint": fingerprint(store, config, demo, today), "steps": list(STEPS)}
    labs.write_private(task_file, task)
    state["last"] = "changed"
    labs.write_private(state_file, state)
    return {"quiet": False, "task": str(task_file), "changes": found}


def done(store, config, demo: bool = False) -> None:
    """The agent processed the task: its fingerprint becomes the one the next check compares with."""
    state_file, task_file = state_path(config, demo), task_path(config, demo)
    state = _load(state_file)
    task = _load(task_file)
    state["seen"] = task.get("fingerprint") or fingerprint(store, config, demo)
    state["seen_at"] = labs.now()
    labs.write_private(state_file, state)
    task_file.unlink(missing_ok=True)


def status(config, demo: bool = False) -> dict:
    state = _load(state_path(config, demo))
    task = _load(task_path(config, demo))
    return {"checked": state.get("checked"), "last": state.get("last"), "seen_at": state.get("seen_at"),
            "task": {"created": task.get("created"), "changes": task.get("changes")} if task else None}
