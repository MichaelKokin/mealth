"""Onboarding: `python3 -m mealth setup` in Terminal, and the same steps on the Agent tab.

    language   the page's language and the person's name
    devices    which devices to connect (each is then connected with the agent, see guide.py)
    profile    the questionnaire for the medical record (step 4)
    storage    where the data lives, and the encrypted backup to iCloud Drive (off until turned on)
    model      the model for the agent's parts: Claude Code, Codex, an own API key, or Ollama; tested with «hello»
    schedule   the daily run's time, and whether to install it with launchd (only when the person says yes)
    app        the Mac app (step 1b), built on this Mac
    summary    what was chosen, and what leaves this Mac

Every step can be skipped and changed later on the Agent tab. The state is in mealth.json under "setup": which steps
are done or skipped. Nothing here stores a secret: keys go to the Keychain through models.py and backup.py.
"""
from __future__ import annotations

import getpass
import json
import subprocess
from datetime import date, datetime, timedelta
from pathlib import Path

from . import backup, daily, i18n, models

STEPS = ("language", "devices", "profile", "storage", "model", "schedule", "app", "summary")
DEVICES = ("apple_health", "oura", "whoop", "withings", "garmin")
CLAUDE_DESKTOP = Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"


def state(config) -> dict:
    value = config.data.get("setup")
    value = value if isinstance(value, dict) else {}
    done = [step for step in value.get("done") or [] if step in STEPS]
    skipped = [step for step in value.get("skipped") or [] if step in STEPS and step not in done]
    return {"done": done, "skipped": skipped, "next": next((s for s in STEPS if s not in done and s not in skipped), None)}


def mark(config, step: str, how: str) -> dict:
    if step not in STEPS or how not in ("done", "skipped", "open"):
        raise ValueError("step")
    now = state(config)
    done, skipped = [s for s in now["done"] if s != step], [s for s in now["skipped"] if s != step]
    if how == "done":
        done.append(step)
    elif how == "skipped":
        skipped.append(step)
    config.data["setup"] = {"done": done, "skipped": skipped}
    config.save()
    return state(config)


def apply(config, step: str, values: dict, run=subprocess.run, demo: bool = False) -> dict:
    """What a step on the page (or in Terminal) saves. Returns the step's new state."""
    if demo:
        return {"setup": state(config), "demo": True}  # the demo shows the steps but keeps nothing
    if step == "language":
        if values.get("language") is not None:
            if not i18n.known(values["language"]):
                raise ValueError("language")
            config.data["language"] = values["language"]
        if values.get("name") is not None:
            name = str(values["name"]).strip()[:80]
            profile = dict(config.data.get("profile") or {})
            profile["name"] = name or None
            config.data["profile"] = {key: value for key, value in profile.items() if value}
        config.save()
    elif step == "devices":
        chosen = values.get("devices") or []
        if not isinstance(chosen, list) or set(chosen) - set(DEVICES):
            raise ValueError("devices")
        config.data["wanted_devices"] = chosen  # what to connect next; connecting itself is the agent's guided step
        config.save()
    elif step == "storage":
        if "backup" in values:
            on = bool(values["backup"])
            if on:
                try:
                    backup.load_key(run)
                except backup.BackupError:
                    backup.store_key(backup.new_key(), run)  # shown once in Terminal: `mealth backup key`
            config.data["backup"] = {**backup.settings(config), "on": on}
            config.save()
    elif step == "model":
        kind = values.get("kind")
        if kind == "none":
            models.forget(config)
        elif kind:
            if values.get("key"):
                models.save_key(values.get("vendor"), values["key"], run)  # the key goes to the Keychain, nowhere else
            models.choose(config, kind, values.get("vendor"), values.get("name") or None)
    elif step == "schedule":
        at = values.get("time")
        if at is not None and (not isinstance(at, str) or len(at) != 5 or not at[:2].isdigit() or not at[3:].isdigit()
                               or at[2] != ":" or int(at[:2]) > 23 or int(at[3:]) > 59):
            raise ValueError("time")
        chosen = daily.schedule(config)
        config.data["daily"] = {"time": at or chosen["time"], "agreed": bool(values.get("agreed")), "installed": chosen["installed"]}
        config.save()
    if values.get("how") in ("done", "skipped"):
        mark(config, step, values["how"])
    return {"setup": state(config)}


def connector(config) -> dict:
    """Whether Claude Desktop already lists the MEALTH server (read only; MEALTH never edits that file)."""
    from . import mcp
    try:
        listed = "mealth" in (json.loads(CLAUDE_DESKTOP.read_text(encoding="utf-8")).get("mcpServers") or {})
    except (OSError, ValueError, AttributeError):
        listed = False
    return {"claude_desktop": listed, "snippet": mcp.snippet(config), "tools": [tool["name"] for tool in mcp.TOOLS],
            "chatgpt": "later"}


def payload(store, config, demo: bool = False, run=subprocess.run, today: date | None = None) -> dict:
    """Everything the Agent tab shows besides the device steps."""
    if demo:
        return demo_payload(config, today)
    return {"setup": state(config), "profile": {"name": config.profile.get("name")},
            "model": {**models.status(config, run), "available": models.available(run)},
            "storage": {"folder": str(config.root), "default": str(backup.DEFAULT_HOME)}, "backup": backup.status(config),
            "daily": daily.board(config, today=today), "connector": connector(config), "demo": False}


def demo_payload(config, today: date | None = None) -> dict:
    """Alex Rowan's Agent tab: a model chosen (never called), backup on, and 14 days of made-up runs."""
    today = today or datetime.now(config.tz).date()
    runs = []
    for n in range(13, -1, -1):
        day = today - timedelta(days=n)
        quiet = n % 3 != 0
        tasks = [{"task": "sync", "state": "ok", "reason": "synced", "detail": {"sources": 3}},
                 {"task": "inbox", "state": "ok", "reason": "inbox_read", "detail": {"read": 2, "rows": 3, "left": 0}} if n % 2 == 0
                 else {"task": "inbox", "state": "skipped", "reason": "inbox_empty"},
                 {"task": "labs", "state": "ok", "reason": "files_read", "detail": {"count": 1}} if n == 9 else
                 {"task": "labs", "state": "skipped", "reason": "no_new_files"},
                 {"task": "medical", "state": "skipped", "reason": "no_new_files"},
                 {"task": "followups", "state": "ok", "reason": "due", "detail": {"count": 1}} if n == 4 else
                 {"task": "followups", "state": "skipped", "reason": "none_due"},
                 {"task": "overview", "state": "skipped", "reason": "quiet"} if quiet else
                 {"task": "overview", "state": "ok", "reason": "written", "detail": {"tokens": {"in": 5200, "out": 640}, "cost_usd": None}},
                 {"task": "backup", "state": "ok", "reason": "backed_up", "detail": {"files": 41}}]
        if n == 6:  # a day the network was down
            tasks[0] = {"task": "sync", "state": "error", "reason": "sync_failed", "detail": {"code": 2}}
        if n == 11:  # a day the Mac was asleep: nothing ran
            continue
        started = datetime.combine(day, datetime.min.time(), config.tz).replace(hour=7, minute=30)
        runs.append({"day": day.isoformat(), "started": started.isoformat(), "finished": (started + timedelta(seconds=48)).isoformat(),
                     "tasks": tasks, "state": "error" if any(t["state"] == "error" for t in tasks) else "ok"})
    by_day = {r["day"]: r for r in runs}
    days = [(today - timedelta(days=n)).isoformat() for n in range(13, -1, -1)]
    nxt = datetime.combine(today + timedelta(days=1), datetime.min.time(), config.tz).replace(hour=7, minute=30)
    board = {"today": by_day.get(today.isoformat()), "days": [{"day": d, "state": by_day[d]["state"] if d in by_day else "none"} for d in days],
             "recent": [by_day[d] for d in reversed(days) if d in by_day], "next": nxt.isoformat(),
             "schedule": {"time": "07:30", "installed": True}}
    return {"setup": {"done": list(STEPS), "skipped": [], "next": None}, "profile": {"name": config.profile.get("name")},
            "model": {"choice": {"kind": "claude_code", "name": None, "demo": True},
                      "test": {"ok": True, "model": "Claude Code (demo)", "seconds": 3.1, "at": nxt.isoformat()[:10]},
                      "key_saved": None, "available": {"claude_code": True, "codex": False, "ollama": [], "keys": {}}},
            "storage": {"folder": "~/Library/Application Support/MEALTH", "default": "~/Library/Application Support/MEALTH"},
            "backup": {"on": True, "folder": "iCloud Drive/MEALTH Backup", "icloud": True, "home": True,
                       "last": {"file": f"mealth-{today.strftime('%Y%m%d')}-073048.mealthbak", "files": 41, "bytes": 2_480_000,
                                "at": (datetime.combine(today, datetime.min.time(), config.tz).replace(hour=7, minute=30, second=48)).isoformat()}},
            "daily": board, "connector": {"claude_desktop": True, "snippet": {"mcpServers": {"mealth": {"command": "python3", "args": ["-m", "mealth", "mcp"]}}},
                                          "tools": ["log_food", "log_weight", "log_measurement", "add_journal_mark", "get_today_summary"],
                                          "chatgpt": "later"}, "demo": True}


# ——— Terminal: the same steps, one question at a time ———

def wizard(config, store=None, ask=input, secret=getpass.getpass, say=print, run=subprocess.run, only: str | None = None) -> dict:
    """Interactive setup. Enter keeps the current value; «-» skips a step."""
    def t(key, **params):
        return i18n.say(config.language, "setup.cli." + key, **params)

    def question(key, default="", **params):
        answer = ask(t(key, **params) + (f" [{default}]" if default else "") + ": ").strip()
        return answer or default

    steps = [only] if only else list(STEPS)
    say(t("hello"))
    for step in steps:
        say("\n" + t("step", n=STEPS.index(step) + 1, total=len(STEPS), title=i18n.say(config.language, f"setup.steps.{step}.title")))
        if step != "summary" and question("skipAsk", "") == "-":
            mark(config, step, "skipped")
            continue
        if step == "language":
            code = question("language", config.language)
            name = question("name", (config.profile or {}).get("name") or "")
            apply(config, "language", {"language": code, "name": name, "how": "done"}, run)
        elif step == "devices":
            say(t("devicesList", list=", ".join(DEVICES)))
            chosen = [d.strip() for d in question("devices", ",".join(config.data.get("wanted_devices") or [])).split(",") if d.strip()]
            apply(config, "devices", {"devices": [d for d in chosen if d in DEVICES], "how": "done"}, run)
        elif step == "profile":
            say(t("profileHow"))
            mark(config, "profile", "done")
        elif step == "storage":
            say(t("storageWhere", folder=str(config.root)))
            on = question("backupAsk", "n").lower().startswith(("y", "д", "s"))
            apply(config, "storage", {"backup": on, "how": "done"}, run)
            if on:
                say(t("backupKey", key=backup.load_key(run)))
        elif step == "model":
            found = models.available(run)
            say(t("modelKinds", claude="✓" if found["claude_code"] else "—", codex="✓" if found["codex"] else "—",
                  ollama=", ".join(found["ollama"]) or "—"))
            kind = question("modelKind", (models.choice(config) or {}).get("kind", "none"))
            values = {"kind": kind, "how": "done"}
            if kind == "api":
                values["vendor"] = question("vendor", "anthropic")
                key = secret(t("key") + ": ").strip()
                if key:
                    models.save_key(values["vendor"], key, run)  # straight to the Keychain
                try:
                    say(t("modelsListed", list=", ".join(models.api_models(values["vendor"], run)[:12]) or "—"))
                except models.ModelError:
                    pass
                values["name"] = question("modelName", "")
            elif kind == "ollama":
                values["name"] = question("modelName", (found["ollama"] or [""])[0])
            elif kind in ("claude_code", "codex"):
                values["name"] = question("modelNameOptional", "") or None
            apply(config, "model", values, run)
            if kind != "none" and models.choice(config):
                outcome = models.hello(config, run)
                say(t("helloOk" if outcome["ok"] else "helloFail", reason=outcome.get("reason", "")))
        elif step == "schedule":
            at = question("time", daily.schedule(config)["time"])
            agreed = question("installAsk", "n").lower().startswith(("y", "д", "s"))
            apply(config, "schedule", {"time": at, "agreed": agreed, "how": "done"}, run)
            say(t("installHow" if agreed else "installLater"))
        elif step == "app":
            say(t("appHow"))
            mark(config, "app", "done")
        else:
            chosen = models.choice(config)
            say(t("summary", model=(chosen or {}).get("name") or (chosen or {}).get("kind") or "—",
                  backup=t("on") if backup.settings(config).get("on") else t("off"), time=daily.schedule(config)["time"]))
            say(t("privacy"))
            mark(config, "summary", "done")
    return state(config)
