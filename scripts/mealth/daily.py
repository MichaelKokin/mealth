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
import os
import subprocess
import sys
from datetime import date, datetime, timedelta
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


# ——— The whole daily run: every task in order, each logged as ok, skipped or error with a short reason ———

TASKS = ("sync", "inbox", "labs", "medical", "followups", "overview", "backup")
KEEP_RUNS = 60
OVERVIEW_ASK = ("Write a short overview of this person's health records for them, in the language named in the facts. "
                "Wellness wording only: no diagnosis, no advice, no medication changes. Four sections (now, changed, due, "
                "missing), each a list of {\"text\": sentence, \"refs\": [source ids from the facts]}; every sentence "
                "names at least one source. Answer with one JSON object: {\"sections\": {…}, \"language\": code}.")


def runs_path(config, demo: bool = False) -> Path:
    return config.data_dir / ("demo-runs.json" if demo else "runs.json")


def runs(config, demo: bool = False) -> list:
    return _load(runs_path(config, demo)).get("runs") or []


def schedule(config) -> dict:
    """The person's daily time (HH:MM, their zone) and whether they agreed to the launchd job."""
    value = config.data.get("daily")
    value = value if isinstance(value, dict) else {}
    at = value.get("time") if isinstance(value.get("time"), str) and len(value.get("time")) == 5 else "07:30"
    return {"time": at, "installed": bool(value.get("installed"))}


def next_run(config, now: datetime | None = None) -> str | None:
    chosen = schedule(config)
    if not chosen["installed"]:
        return None
    now = (now or datetime.now(config.tz)).astimezone(config.tz)
    hour, minute = (int(part) for part in chosen["time"].split(":"))
    when = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if when <= now:
        when += timedelta(days=1)
    return when.isoformat()


def _sync(config) -> dict:
    """Every connected device, by the same `mealth sync` the page and the agent use."""
    if not config.enabled_sources():
        return {"state": "skipped", "reason": "nothing_connected"}
    env = {**os.environ, "MEALTH_HOME": str(config.root)}
    done = subprocess.run([sys.executable, "-m", "mealth", "sync"], cwd=str(config.root), env=env, capture_output=True, timeout=900)
    if done.returncode:
        return {"state": "error", "reason": "sync_failed", "detail": {"code": done.returncode}}
    return {"state": "ok", "reason": "synced", "detail": {"sources": len(config.enabled_sources())}}


def run_all(store, config, demo: bool = False, now: datetime | None = None, sync=None, ask=None, back_up=None,
            today: date | None = None) -> dict:
    """The daily run. Each task is fenced: one error is logged and the next task still runs.
    sync / ask / back_up can be swapped (tests, the demo); by default they are the real ones."""
    from . import backup, inbox, models, overview
    today = today or datetime.now(config.tz).date()
    started = labs.now()
    log = []

    def step(key, work):
        try:
            outcome = work()
        except Exception as error:  # noqa: BLE001 (a task's failure is logged, never fatal to the run)
            outcome = {"state": "error", "reason": "failed", "detail": {"kind": type(error).__name__}}
        log.append({"task": key, **outcome})
        return outcome

    step("sync", lambda: (sync or _sync)(config))

    def read_inbox():
        found = inbox.process(store, config)
        if not found["read"] and not found["left"]:
            return {"state": "skipped", "reason": "inbox_empty"}
        return {"state": "ok" if not found["left"] else "error", "reason": "inbox_read" if not found["left"] else "inbox_unread",
                "detail": found}
    step("inbox", read_inbox)

    checked = {}

    def check():
        if not checked:
            checked.update(run(store, config, demo, today))
        return checked

    def files(kind):
        found = check().get("changes") or {}
        names = [n for n in found.get("files_new", []) + found.get("files_changed", []) if n.startswith(kind + "/")]
        if not names:
            return {"state": "skipped", "reason": "no_new_files"}
        return {"state": "ok", "reason": "files_read", "detail": {"count": len(names)}}
    step("labs", lambda: files("labs"))
    step("medical", lambda: files("medical"))

    def followups():
        due = (check().get("changes") or {}).get("due_reached") or []
        return {"state": "ok", "reason": "due", "detail": {"count": len(due)}} if due else {"state": "skipped", "reason": "none_due"}
    step("followups", followups)

    def update_overview():
        if check().get("quiet"):
            return {"state": "skipped", "reason": "quiet"}
        if not models.choice(config):
            return {"state": "skipped", "reason": "no_model"}
        task = {"steps": [OVERVIEW_ASK], "language": config.language, "changes": check().get("changes"),
                "facts": overview.facts(store, config, demo, today)}
        reply = (ask or models.ask)(config, task)
        if not reply.get("data"):
            return {"state": "error", "reason": "bad_reply"}
        try:
            overview.save(store, config, reply["data"], demo, model=reply.get("model"))
        except ValueError:  # the model's overview broke the rules (sources, wording): nothing is written
            return {"state": "error", "reason": "bad_reply"}
        return {"state": "ok", "reason": "written", "detail": {"tokens": reply.get("tokens"), "cost_usd": reply.get("cost_usd")}}

    def guarded_overview():
        try:
            return update_overview()
        except models.ModelError as error:
            return {"state": "error", "reason": "model_" + error.reason}
    step("overview", guarded_overview)

    def do_backup():
        if not backup.settings(config).get("on"):
            return {"state": "skipped", "reason": "backup_off"}
        try:
            done = (back_up or backup.run_backup)(config)
        except backup.BackupError as error:
            return {"state": "error", "reason": "backup_" + error.reason}
        return {"state": "ok", "reason": "backed_up", "detail": {"files": done.get("files")}}
    step("backup", do_backup)

    entry = {"day": today.isoformat(), "started": started, "finished": labs.now(), "tasks": log,
             "state": "error" if any(t["state"] == "error" for t in log) else "ok"}
    path = runs_path(config, demo)
    kept = runs(config, demo) + [entry]
    labs.write_private(path, {"runs": kept[-KEEP_RUNS:]})
    return entry


def board(config, demo: bool = False, today: date | None = None) -> dict:
    """For the Agent tab: today's run, the last 14 days, and the next run."""
    today = today or datetime.now(config.tz).date()
    found = runs(config, demo)
    by_day = {}
    for entry in found:
        by_day[entry["day"]] = entry  # the latest run of each day
    days = [(today - timedelta(days=n)).isoformat() for n in range(13, -1, -1)]
    return {"today": by_day.get(today.isoformat()), "days": [{"day": day, **({"state": by_day[day]["state"]} if day in by_day else {"state": "none"})}
                                                           for day in days],
            "recent": [by_day[day] for day in reversed(days) if day in by_day], "next": next_run(config), "schedule": schedule(config)}
