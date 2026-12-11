"""Topics of the medical record: one per body system, with a status, a strip of years and the cards «What matters now».

The agent may name an entry's topic and event when it proposes it, and may write each topic's status and summary and
the action cards with its overview. Without that, the rules here decide, from the entry's own words and the labs:

    topic   → the first topic whose words appear in the title, then the specialty, then the rest of the entry
    event   → finding, treatment, exam or resolved: the agent's, else read from what the entry holds
    status  → the person's choice, else the agent's, else: open (a question, a missing result or a passed date),
              watch (a date ahead, or a finding or treatment in the last two years), past (it ended as resolved, or
              nothing for three years), calm (the rest)
    actions → book (a visit a document names), recheck (a repeat or a control), ask (the labs' topics for the
              doctor), missing (a date passed and nothing came after it)

Nothing here is a diagnosis: a topic is where an entry is filed, and a status says what the dates and ranges show.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

# id, lab systems (labs_parse.SYSTEMS) and the words that file an entry here, in English, Russian and Spanish
TOPICS = (
    ("liver", ("liver",), r"liver|hepat|печен|гепат|h[ií]gado|hep[aá]t|abdominal ultrasound|узи брюшн|ecograf[ií]a abdominal"),
    ("lipids", ("lipids",), r"cholesterol|lipid|холестер|липид|colesterol|l[ií]pid"),
    ("sugar", ("sugar",), r"glucose|diabet|sugar|hba1c|глюкоз|сахар|диабет|glucosa|az[uú]car"),
    ("heart", (), r"cardi|heart|\becg\b|\bekg\b|holter|blood pressure|кардио|сердц|экг|холтер|давлени|coraz[oó]n|tensi[oó]n"),
    ("vitamins", ("vitamins",), r"vitamin|ferritin|\biron\b|an(?:a)?emia|витамин|железо|ферритин|анеми|hierro|vitamina"),
    ("thyroid", ("thyroid",), r"thyroid|щитовид|тиреоид|tiroid"),
    ("stomach", (), r"gastr|stomach|reflux|желуд|гастр|рефлюкс|est[oó]mago"),
    ("bowel", ("stool",), r"colon|bowel|intestin|кишеч|колоноскоп|intestino"),
    ("gallbladder", (), r"gallbladder|pancrea|желчн|поджелуд|ves[ií]cula|p[aá]ncreas"),
    ("kidney", ("kidney", "urine"), r"kidney|urolog|urinar|почк|уролог|мочев|ri[ñn][oó]n|urin"),
    ("allergy", ("immunity",), r"allerg|asthma|rhinitis|аллерг|астм|ринит|alerg|asma|rinitis"),
    ("lungs", (), r"bronch|pneumon|lung|cough|\bcold\b|chest x-ray|бронх|пневмон|л[её]гк|кашл|простуд|pulm[oó]n|\btos\b|resfriado"),
    ("joints", (), r"joint|knee|ankle|shoulder|spine|back pain|orthop|sprain|сустав|колен|голеностоп|плеч|позвон|ортопед|растяж|rodilla|tobillo|articul|esguince"),
    ("skin", (), r"derma|skin|mole|\beye|ophthal|dental|teeth|tooth|кож|дерма|родин|глаз|офтальм|зуб|стомат|piel|lunar|\bojo|oftalm|\bdent"),
    ("medicines", (), r"prescription|рецепт|receta"),
    ("vaccines", (), r"vaccin|immuni[sz]ation|booster|приви|вакцин|vacun"),
    ("other", (), r"(?!)"),
)
IDS = tuple(topic for topic, _, _ in TOPICS)
SYSTEM_TOPIC = {system: topic for topic, systems, _ in TOPICS for system in systems}
STATUSES = ("open", "watch", "calm", "past")
EVENTS = ("finding", "treatment", "exam", "resolved")
KINDS = ("book", "recheck", "ask", "missing")
RESOLVED = re.compile(r"resolved|recovered|healed|no longer|cleared|выздор|разреш|прошл[оа]|излечен|curad|resuelt|recuperad", re.I)
RECHECK = re.compile(r"repeat|re-?check|control|follow-?up|monitor|повтор|контрол|пересда|repetir|control|seguimiento", re.I)
STRIP_ORDER = ("finding", "lab_out", "treatment", "exam", "resolved", "lab_in")
BOOK_AHEAD, MISSING_AFTER, STALE_LAB, RECENT_YEARS, QUIET_YEARS = 200, 30, 180, 2, 3


def _words(*parts) -> str:
    return " ".join(str(part or "") for part in parts).casefold()


def topic_of_text(text: str) -> str | None:
    text = _words(text).strip()
    if not text:
        return None
    return next((topic for topic, _, pattern in TOPICS if re.search(pattern, text)), None)


def topic_of(entry: dict) -> str:
    if entry.get("topic") in IDS:
        return entry["topic"]
    rest = _words(*(entry.get(key) or [] for key in ("conclusions", "conditions", "findings", "instructions")),
                  *((m.get("name") for m in entry.get("medicines") or [])))
    for text in (entry.get("title"), entry.get("specialty"), rest):
        found = topic_of_text(text)
        if found:
            return found
    return {"vaccination": "vaccines", "prescription": "medicines"}.get(entry.get("type"), "other")


def event_of(entry: dict) -> str:
    if entry.get("event") in EVENTS:
        return entry["event"]
    if RESOLVED.search(_words(*(entry.get("conclusions") or []))):
        return "resolved"
    if entry.get("medicines") or entry.get("type") == "prescription":
        return "treatment"
    if entry.get("conditions"):
        return "finding"
    return "exam"


def actions(entries: list, followups: list, lab: dict | None, today: date) -> list:
    """The cards «What matters now» from the rules: {kind, topic, key, params, refs, lab?, due?}."""
    out = []
    by_id = {entry["id"]: entry for entry in entries}
    results = (lab or {}).get("results") or []
    for item in followups:
        source = by_id.get(item["entry"])
        topic = topic_of_text(item["what"]) or (topic_of(source) if source else "other")
        systems = next((s for t, s, _ in TOPICS if t == topic), ())
        later = [e for e in entries if e["id"] != item["entry"] and topic_of(e) == topic and e["date"] > item["date"]]
        later += [r for r in results if r.get("group") in systems and (r.get("date") or "") > item["date"]]
        if later:
            continue
        if item["passed"] and item["due"] <= (today - timedelta(days=MISSING_AFTER)).isoformat():
            kind = "missing"
        elif item["due"] > (today + timedelta(days=BOOK_AHEAD)).isoformat():
            continue
        else:
            kind = "recheck" if RECHECK.search(item["what"]) else "book"
        out.append({"kind": kind, "topic": topic, "key": kind, "due": item["due"], "refs": [f"entry:{item['entry']}"],
                    "params": {"what": item["what"], "due": item["due"], "title": item["title"], "date": item["date"]}})
    days = (lab or {}).get("days") or []
    if days:
        latest = days[0]
        for topic in latest["topics"]["primary"]:
            first = topic["items"][0]["id"]
            out.append({"kind": "ask", "topic": SYSTEM_TOPIC.get(topic["system"], "other"), "key": "ask", "lab": first,
                        "refs": [f"labday:{latest['date']}"] + [f"lab:{i['id']}" for i in topic["items"][:3]],
                        "params": {"group": topic["system"], "state": topic["state"], "date": latest["date"],
                                   "series": [i["series"] for i in topic["items"]]}})
        by_series = {}
        for row in results:
            by_series.setdefault(row.get("series"), []).append(row)
        for rows in by_series.values():
            last = max(rows, key=lambda r: r.get("date") or "")
            if last.get("status") in ("high", "low") and last["date"] <= (today - timedelta(days=STALE_LAB)).isoformat():
                out.append({"kind": "recheck", "topic": SYSTEM_TOPIC.get(last.get("group"), "other"), "key": "staleLab", "lab": last["id"],
                            "refs": [f"lab:{last['id']}"], "params": {"series": last.get("series"), "name": last.get("name"), "date": last["date"]}})
    order = {kind: n for n, kind in enumerate(("missing", "book", "recheck", "ask"))}
    return sorted(out, key=lambda card: (order[card["kind"]], card.get("due") or "9999"))  # dated cards before the labs' own


def build(entries: list, followups: list, lab: dict | None, today: date, chosen: dict | None = None, agent: dict | None = None) -> dict:
    """{topics: [...], actions: [...]} — each topic with its entries, status (and who set it), year strip and facts."""
    chosen, agent = chosen or {}, agent or {}
    cards = actions(entries, followups, lab, today)
    results = (lab or {}).get("results") or []
    filed = {}
    for entry in entries:
        filed.setdefault(topic_of(entry), []).append(entry)
    for card in cards:
        filed.setdefault(card["topic"], [])
    out = []
    first_year = min([int(e["date"][:4]) for e in entries] + [int(r["date"][:4]) for r in results if r.get("date")] + [today.year])
    for topic, systems, _ in TOPICS:
        rows = sorted(filed.get(topic, []), key=lambda e: e["date"])
        labs_here = [r for r in results if r.get("group") in systems and r.get("date")]
        if not rows and not any(card["topic"] == topic for card in cards):
            continue
        events = [{"date": e["date"], "kind": event_of(e), "entry": e["id"], "title": e["title"], "type": e["type"]} for e in rows]
        dates = [e["date"] for e in rows] + [r["date"] for r in labs_here]
        last = max(dates) if dates else None
        own = [card for card in cards if card["topic"] == topic]
        soon = (today + timedelta(days=365)).isoformat()
        upcoming = [f for f in followups if f["entry"] in {e["id"] for e in rows} and not f["passed"] and f["due"] <= soon]
        recent = (today - timedelta(days=365 * RECENT_YEARS)).isoformat()
        if any(card["kind"] in ("ask", "missing") for card in own) or any(card["kind"] == "book" and card["due"] < today.isoformat() for card in own):
            status = "open"
        elif events and events[-1]["kind"] == "resolved":
            status = "past"
        elif upcoming or own or any(e["kind"] in ("finding", "treatment") and e["date"] >= recent for e in events):
            status = "watch"
        elif last and last < (today - timedelta(days=365 * QUIET_YEARS)).isoformat():
            status = "past"
        else:
            status = "calm"
        by = "rules"
        if (agent.get(topic) or {}).get("status") in STATUSES:
            status, by = agent[topic]["status"], "agent"
        if chosen.get(topic) in STATUSES:
            status, by = chosen[topic], "person"
        strip = []
        for year in range(first_year, today.year + 1):
            kinds = [e["kind"] for e in events if int(e["date"][:4]) == year]
            kinds += ["lab_out" if r.get("status") in ("high", "low", "marked", "differs") else "lab_in" for r in labs_here if int(r["date"][:4]) == year]
            main = next((k for k in STRIP_ORDER if k in kinds), None)
            if kinds and kinds[0] == "resolved" or (events and events[-1]["kind"] == "resolved" and events[-1]["date"][:4] == str(year)):
                main = "resolved"  # the year it ended shows as the end
            strip.append({"year": year, "n": len(kinds), "kind": main, "kinds": sorted(set(kinds), key=STRIP_ORDER.index)})
        newest_lab = max(labs_here, key=lambda r: r["date"]) if labs_here else None
        latest_words = next((e for e in reversed(rows) if e.get("conclusions")), None)
        out.append({"id": topic, "status": status, "status_by": by, "entries": [e["id"] for e in rows], "events": events,
                     "strip": strip, "since": min(dates)[:4] if dates else None, "last": last,
                     "last_exam": rows[-1]["date"] if rows else None, "last_lab": newest_lab["date"] if newest_lab else None,
                     "lab": {"id": newest_lab["id"], "series": newest_lab.get("series"), "status": newest_lab.get("status")} if newest_lab else None,
                     "quote": {"entry": latest_words["id"], "lines": latest_words["conclusions"][:2]} if latest_words else None,
                     "summary": (agent.get(topic) or {}).get("summary"), "actions": len(own)})
    rank = {status: n for n, status in enumerate(STATUSES)}
    out.sort(key=lambda t: (rank[t["status"]], -(int((t["last"] or "0")[:4]))))
    return {"topics": out, "actions": cards, "first_year": first_year}
