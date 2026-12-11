"""«Overview»: a short state of things across the devices, the labs, the medical record and the questionnaire.

Two layers. The facts are computed here, with no model: what changed lately, what is due, the open topics for the next
doctor's visit (the labs' own topics), and what data is missing. They are what the page shows until the agent has
written its overview, and what the agent starts from. The agent's overview (`mealth overview save`) is short text in
the page's language, four sections, every sentence with its sources; it is checked before it is kept: each source must
exist, and the agent's own words carry no advice and no diagnosis (a document's words may be quoted as written).
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

from . import daily, history, labs, medical, metrics, story, topics, wording

SECTIONS = ("changed", "due", "topics", "missing")
RECENT_DAYS, LAB_RECENT_DAYS, AHEAD_DAYS, OLD_LAB_DAYS, DEVICE_OLD_DAYS = 90, 120, 120, 365, 3
WEEK_MOVE = 0.05  # a week's mean moved by a twentieth or more against the week before
SENTENCES, SENTENCE = 8, 400


def path_for(config, demo: bool = False) -> Path:
    return config.data_dir / ("demo-overview.json" if demo else "overview.json")


def _ref(kind: str, key: str) -> str:
    return f"{kind}:{key}"


def facts(store, config, demo: bool = False, today: date | None = None) -> dict:
    """{section: [{key, params, refs}]}: the words come from the dictionaries (overview.facts.<key>)."""
    today = today or datetime.now(config.tz).date()
    out = {section: [] for section in SECTIONS}
    record = medical.summary(config, demo, today)
    lab = labs.summary(config, demo)
    # what changed
    latest = lab["days"][0] if lab["days"] else None
    if latest and latest["date"] >= (today - timedelta(days=LAB_RECENT_DAYS)).isoformat():
        items = latest["items"]
        out["changed"].append({"key": "labDay", "refs": [_ref("labday", latest["date"])], "params": {
            "date": latest["date"], "tests": len(items), "outside": sum(1 for item in items if item["attention"]),
            "further": sum(1 for item in items if item.get("direction") == "further"),
            "closer": sum(1 for item in items if item.get("direction") == "closer")}})
    for entry in record["entries"]:
        if entry["date"] >= (today - timedelta(days=RECENT_DAYS)).isoformat():
            out["changed"].append({"key": "entry", "refs": [_ref("entry", entry["id"])],
                                   "params": {"date": entry["date"], "title": entry["title"], "type": entry["type"]}})
    if store:
        moved = []
        for row in story.summary(store, config, today)["week"]:
            if row["before"] and abs(row["change"]) / abs(row["before"]) >= WEEK_MOVE:
                moved.append(row)
        for row in sorted(moved, key=lambda r: -abs(r["change"]) / abs(r["before"]))[:4]:
            out["changed"].append({"key": "week", "refs": [_ref("device", row["source"]), _ref("metric", row["metric"])], "params": {
                "metric": row["metric"], "label": row["label"], "unit": row.get("unit"), "now": row["now"], "before": row["before"],
                "source": row["source"], "from": row["from"], "until": row["until"]}})
    if record["profile_updated"] and record["profile_updated"][:10] >= (today - timedelta(days=30)).isoformat():
        out["changed"].append({"key": "profile", "refs": [_ref("profile", "all")], "params": {"date": record["profile_updated"][:10]}})
    # what is due
    for item in record["followups"]:
        if item["due"] <= (today + timedelta(days=AHEAD_DAYS)).isoformat():
            out["due"].append({"key": "followupPassed" if item["passed"] else "followup", "refs": [_ref("entry", item["entry"])],
                               "params": {"what": item["what"], "due": item["due"], "title": item["title"], "date": item["date"]}})
    by_series = {}
    for row in lab["results"]:
        by_series.setdefault(row.get("series") or row.get("name"), []).append(row)
    for rows in by_series.values():
        last = max(rows, key=lambda r: r.get("date") or "")
        if last.get("status") in labs.OUTSIDE and last["date"] < (today - timedelta(days=RECENT_DAYS)).isoformat():
            out["due"].append({"key": "noRepeat", "refs": [_ref("lab", last["id"])],
                               "params": {"series": _analyte(last), "name": last.get("name"), "date": last["date"]}})
    # topics for the next visit: the labs' own, from the newest test date
    if latest:
        for topic in latest["topics"]["primary"] + latest["topics"]["secondary"]:
            out["topics"].append({"key": "labTopic", "refs": [_ref("labday", latest["date"])] + [_ref("lab", i["id"]) for i in topic["items"][:4]],
                                  "params": {"group": topic["system"], "state": topic["state"], "date": latest["date"],
                                             "series": [labs_series(lab, i["id"]) for i in topic["items"]]}})
    for item in record["followups"]:
        if item["passed"]:
            out["topics"].append({"key": "followupTopic", "refs": [_ref("entry", item["entry"])],
                                  "params": {"what": item["what"], "due": item["due"], "title": item["title"]}})
    # what data is missing
    if not record["profile"]:
        out["missing"].append({"key": "noProfile", "refs": [_ref("profile", "all")], "params": {}})
    if not record["files"]:
        out["missing"].append({"key": "noDocuments", "refs": [_ref("folder", "medical")], "params": {}})
    unread = [f for f in record["files"] + lab["files"] if f.get("status") in ("new", "needs_tools", "failed")]
    if unread:
        out["missing"].append({"key": "unread", "refs": [_ref("folder", "medical")], "params": {"count": len(unread)}})
    waiting = len(record["queue"]) + len(lab["queue"])
    if waiting:
        out["missing"].append({"key": "waiting", "refs": [_ref("folder", "medical")] if record["queue"] else [_ref("folder", "labs")],
                               "params": {"count": waiting, "medical": len(record["queue"]), "labs": len(lab["queue"])}})
    if not lab["results"]:
        out["missing"].append({"key": "noLabs", "refs": [_ref("folder", "labs")], "params": {}})
    elif latest and latest["date"] < (today - timedelta(days=OLD_LAB_DAYS)).isoformat():
        out["missing"].append({"key": "oldLabs", "refs": [_ref("labday", latest["date"])], "params": {"date": latest["date"]}})
    last_days = store.last_days() if store else {}
    if not last_days:
        out["missing"].append({"key": "noDevices", "refs": [_ref("page", "agent")], "params": {}})
    else:
        for route, day in sorted(last_days.items()):
            if day and day < (today - timedelta(days=DEVICE_OLD_DAYS)).isoformat():
                out["missing"].append({"key": "deviceOld", "refs": [_ref("device", route)], "params": {"source": route, "date": day}})
    return out


def _analyte(row: dict) -> str | None:
    key = row.get("series")
    return key if key and not key.startswith("name:") else None


def labs_series(lab: dict, result_id: str) -> dict:
    row = next((r for r in lab["results"] if r["id"] == result_id), {})
    return {"series": _analyte(row), "name": row.get("name")}


def known_refs(store, config, demo: bool = False) -> set:
    record = medical.load(config, demo)
    lab = labs.load(config, demo)
    known = {_ref("entry", row["id"]) for row in record["entries"] if row.get("confirmed")}
    known |= {_ref("lab", row["id"]) for row in lab["results"]} | {_ref("labday", row["date"]) for row in lab["results"] if row.get("date")}
    known |= {_ref("file", "medical/" + name) for name in record["files"]} | {_ref("file", "labs/" + name) for name in lab["files"]}
    known |= {_ref("profile", section) for section in list(medical.PROFILE) + ["all"]}
    known |= {_ref("folder", kind) for kind in ("medical", "labs")} | {_ref("page", page) for page in ("agent", "charts", "body")}
    known |= {_ref("metric", key) for key in metrics.CATALOG}
    if store:
        for row in store.sources():
            known |= {_ref("device", row["source"]), _ref("device", row["via"])}
        known |= {_ref("device", route) for route in store.last_days()}
    return known


def _sentence(text, refs, known: set, where: str) -> dict:
    text = str(text or "").strip()
    if not text or len(text) > SENTENCE:
        raise ValueError(f"{where}: text")
    if not refs or not isinstance(refs, list):
        raise ValueError(f"{where}: «{text[:40]}» names no source")
    missing = [ref for ref in refs if ref not in known]
    if missing:
        raise ValueError(f"{where}: unknown source {missing[0]}")
    found = wording.problems(text)
    if found:
        raise ValueError(f"{where}: «{text[:40]}» uses {found[0]!r}: no advice, no diagnosis (quote the document instead)")
    return {"text": text, "refs": list(dict.fromkeys(str(ref) for ref in refs))}


def clean_record(payload: dict, known: set) -> dict:
    """Optional parts for «Medical record»: each topic's status and summary, and the cards «What matters now»."""
    out = {}
    given = payload.get("topics") or {}
    if not isinstance(given, dict) or set(given) - set(topics.IDS):
        raise ValueError("topics")
    kept = {}
    for topic, item in given.items():
        if not isinstance(item, dict) or (item.get("status") and item["status"] not in topics.STATUSES):
            raise ValueError(f"topics: {topic}")
        row = {"status": item["status"]} if item.get("status") else {}
        if item.get("summary"):
            row["summary"] = _sentence(item["summary"], item.get("refs"), known, f"topics: {topic}")
        kept[topic] = row
    if kept:
        out["topics"] = kept
    cards = payload.get("actions") or []
    if not isinstance(cards, list) or len(cards) > 12:
        raise ValueError("actions")
    kept_cards = []
    for card in cards:
        if not isinstance(card, dict) or card.get("kind") not in topics.KINDS or card.get("topic", "other") not in topics.IDS:
            raise ValueError("actions: kind")
        row = {"kind": card["kind"], "topic": card.get("topic", "other"), **_sentence(card.get("text"), card.get("refs"), known, "actions")}
        title = str(card.get("title") or "").strip()[:80]
        if title:
            if wording.problems(title):
                raise ValueError("actions: title")
            row["title"] = title
        if card.get("lab"):
            if f"lab:{card['lab']}" not in known:
                raise ValueError("actions: lab")
            row["lab"] = card["lab"]
        kept_cards.append(row)
    if kept_cards:
        out["actions"] = kept_cards
    return out


def clean(payload: dict, known: set) -> dict:
    """The agent's overview: four sections of short sentences, each with at least one known source, no advice words."""
    if not isinstance(payload, dict) or not isinstance(payload.get("sections"), dict):
        raise ValueError("sections")
    unknown = set(payload["sections"]) - set(SECTIONS)
    if unknown:
        raise ValueError(f"section {sorted(unknown)[0]}")
    out = {}
    for section in SECTIONS:
        items = payload["sections"].get(section) or []
        if not isinstance(items, list) or len(items) > SENTENCES:
            raise ValueError(section)
        out[section] = [_sentence((item or {}).get("text"), (item or {}).get("refs"), known, section) for item in items]
    return out


def save(store, config, payload: dict, demo: bool = False, model: str | None = None) -> dict:
    known = known_refs(store, config, demo)
    sections = clean(payload, known)
    kept = {"written": labs.now(), "model": str(model or payload.get("model") or "agent")[:60],
            "language": str(payload.get("language") or config.language)[:12], "sections": sections, **clean_record(payload, known)}
    path = path_for(config, demo)
    labs.write_private(path, kept)
    history = config.data_dir / ("demo-overview-history" if demo else "overview-history")
    history.mkdir(mode=0o700, exist_ok=True)
    labs.write_private(history / (kept["written"].replace(":", "")[:17] + ".json"), kept)
    for old in sorted(history.glob("*.json"))[:-30]:
        old.unlink()
    daily.done(store, config, demo)
    return kept


def build(store, config, demo: bool = False, today: date | None = None) -> dict:
    path = path_for(config, demo)
    try:
        written = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        written = None
    found = facts(store, config, demo, today)
    return {"agent": written, "facts": found, "daily": daily.status(config, demo), "refs": describe(config, demo),
            "history": history.build(store, config, demo, today)}


def describe(config, demo: bool = False) -> dict:
    """What the page writes on a source chip: an entry's title and date, a lab result's test."""
    out = {_ref("entry", row["id"]): {"label": row["title"], "date": row["date"]}
           for row in medical.load(config, demo)["entries"] if row.get("confirmed")}
    for row in labs.load(config, demo)["results"]:
        key = row.get("analyte")
        out[_ref("lab", row["id"])] = {"label": row.get("name"), "series": key, "date": row.get("date")}
    return out
