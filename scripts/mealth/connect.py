"""The Connect page's data: every source with its status, the step the person is on, and how to fix an error.

Statuses:
    connected — data arrives (the last sync or import worked);
    waiting   — it is the person's turn: the next step says what to do;
    agent     — the person is done, the agent has a step left (Garmin's field mapping, the first sync);
    error     — the last attempt failed; `fix` says what to do;
    off       — not in the plan.
Secrets are never read here: the Keychain is asked only whether an item exists.
"""
from __future__ import annotations

from datetime import datetime, timezone

from . import guide, keychain, state
from .timeutil import parse_time

ACCOUNTS = {"oura": ("MEALTH Oura", "oauth"), "whoop": ("MEALTH WHOOP", "oauth"),
            "withings": ("MEALTH Withings", "oauth"), "garmin": ("MEALTH Garmin", "personal-api")}

FIXES = {
    "needs_authorization": ("Доступ отозван или истёк. Подключи заново в Терминале:", "Access was revoked or expired. Connect again in Terminal:"),
    "needs_key": ("Ключ Garmin истёк или удалён. Создай новый ключ и подключи его:", "The Garmin key expired or was deleted. Create a new key and connect it:"),
    "scope": ("Производитель отказал (403): не выданы права или закончилась подписка. Проверь подписку и подключи заново, оставив все галочки:",
              "The vendor refused (403): a permission was not granted or the membership lapsed. Check the membership and connect again with every box ticked:"),
    "rate_limit": ("Слишком много запросов. MEALTH попробует снова сам через 15 минут.", "Too many requests. MEALTH retries by itself in 15 minutes."),
    "network": ("Нет связи с производителем. Проверь интернет; MEALTH попробует снова.", "No connection to the vendor. Check the internet; MEALTH will retry."),
    "deferred": ("Мак был в полусне. MEALTH обновит, когда Мак проснётся.", "The Mac was half asleep. MEALTH updates once it is awake."),
    "icloud": ("Файл ещё в iCloud. В Finder открой iCloud Drive и нажми облачко рядом с файлом, потом импортируй снова.",
               "The file is still in iCloud. In Finder open iCloud Drive, click the cloud next to the file, then import again."),
    "not_an_export": ("Это не экспорт Apple Health. Нужен zip из «Здоровья» целиком, без распаковки.",
                      "This is not an Apple Health export. Use the zip from Health as it is, not unpacked."),
    "no_map": ("Ключ подключён. Агент ещё не сопоставил поля Garmin — это его шаг.", "The key is connected. The agent has not mapped Garmin's fields yet — that's its step."),
    "other": ("Последняя попытка не удалась. Попроси агента посмотреть `python3 -m mealth sync`.", "The last attempt failed. Ask the agent to look at `python3 -m mealth sync`."),
}
RECONNECT = {"needs_authorization", "needs_key", "scope"}


_SEEN = {}  # the page asks every few seconds; the Keychain is asked at most every 30 seconds per item


def _has(name: str) -> bool | None:
    import time
    service, account = ACCOUNTS[name]
    cached = _SEEN.get(name)
    if cached and time.monotonic() - cached[0] < 30:
        return cached[1]
    try:
        found = keychain.exists(service, account)
    except keychain.KeychainError:
        found = None
    _SEEN[name] = (time.monotonic(), found)
    return found


def _age_hours(stamp: str | None, now: datetime) -> float | None:
    try:
        return (now - parse_time(stamp)).total_seconds() / 3600 if stamp else None
    except ValueError:
        return None


def plan_of(config, store) -> list:
    """The sources the agent put in the plan, else whatever is already set up or has data."""
    plan = [name for name in config.data.get("plan") or [] if name in guide.ORDER]
    if plan:
        return plan
    known = set(config.enabled_sources()) | set(state.load(config))
    if config.source("apple_health").get("export_path"):
        known.add("apple_health")
    return [name for name in guide.ORDER if name in known] or ["apple_health"]


def status(config, store, pulse_path=None, now: datetime | None = None, has=_has) -> dict:
    language = config.language
    now = now or datetime.now(timezone.utc)
    pages = guide.for_page(config, language)
    states = state.load(config)
    plan = plan_of(config, store)
    command = guide.values(config)
    result = {}
    for name in guide.ORDER:
        entry = states.get(name) or {}
        info = {"status": "off", "step": 0, "last_ok": entry.get("ok"), "rows": entry.get("rows"), "error": None}
        if name in plan:
            info.update(_one(name, entry, config, store, pulse_path, now, has))
        error = info.get("error")
        if error:
            ru, en = FIXES.get(error, FIXES["other"])
            info["fix"] = ru if language == "ru" else en
            if error in RECONNECT:
                info["fix_command"] = f'cd "{command["project"]}" && python3 -m mealth connect {name}'
        result[name] = {**pages[name], **info}
    done = sum(1 for name in plan if result[name]["status"] == "connected")
    left = sum(sum(step["minutes"] for step in result[name]["steps"][result[name]["step"]:] if step["who"] == "person")
               for name in plan if result[name]["status"] in ("waiting", "error"))
    return {"plan": plan, "order": list(guide.ORDER), "sources": result, "done": done, "total": len(plan),
            "person_minutes_left": left, "values": {key: value for key, value in command.items() if key != "project"},
            "pitfalls": [guide.text(item, language) for item in guide.MAC_PITFALLS]}


def _one(name, entry, config, store, pulse_path, now, has) -> dict:
    error = entry.get("error")
    if name == "apple_health":
        if error:
            return {"status": "error", "error": error, "step": 1}
        if entry.get("ok"):
            return {"status": "connected", "step": 4, "exported_at": entry.get("exported_at"),
                    "found_sources": entry.get("sources", [])}
        return {"status": "waiting", "step": 0}
    if name in ACCOUNTS:
        saved = has(name)
        if error:
            return {"status": "error", "error": error, "step": 2, "saved": saved}
        if entry.get("ok"):
            return {"status": "connected", "step": len(guide.sources(config)[name]["steps"]), "saved": saved}
        if saved or entry.get("connected_at"):
            return {"status": "agent", "step": len(guide.sources(config)[name]["steps"]) - 1, "saved": saved}
        return {"status": "waiting", "step": 0, "saved": saved}
    if name == "pulse":
        from . import pulse
        latest = pulse.latest(pulse_path) if pulse_path else {"live": False}
        hours = _age_hours(latest.get("time"), now)
        if hours is not None and hours < 24:
            return {"status": "connected", "step": 3, "live": latest.get("live")}
        return {"status": "waiting", "step": 0}
    if name == "food":
        rows = store.rows("eaten_kcal")
        if rows:
            return {"status": "connected", "step": 2, "rows": len(rows)}
        return {"status": "waiting", "step": 0}
    return {}
