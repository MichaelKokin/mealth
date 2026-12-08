"""Daily food totals from any diary: a ChatGPT chat, a nutrition app, a notebook.

    python3 -m mealth food add --day 2026-12-05 --kcal 2100 --protein 120 --source "ChatGPT · food diary"

The diary is the source; the time is when that total was stated (defaults to now). For a day the latest stated
total wins. A day counts as complete ("final") when its total was stated or re-checked after the day ended in
your time zone, or when you say so with --final. Only complete days enter the energy balance.

The page has a field for the same totals (`from_page`): the day's calories as a bare number, or diary lines pasted
from a chat, «ДНЕВНИК 05.12.2026: съедено 711 ккал, ориентир 1900 ккал, белок 45 г, жиры 20 г, клетчатка 7 г»
(«DIARY 05.12.2026: eaten 711 kcal, target 1900 kcal, protein 45 g, fat 20 g, fiber 7 g» in English). They become
the same rows as `food add`.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from .timeutil import day_end, iso, parse_time, utc_now

LIMITS = {"kcal": ("eaten_kcal", "kcal", 15000), "protein": ("protein_g", "g", 1000), "fat": ("fat_g", "g", 1000),
          "fiber": ("fiber_g", "g", 500), "target": ("target_kcal", "kcal", 15000)}
PAGE_BACK_DAYS = 14  # the page writes the same two weeks back as the day journal

# A thousands separator may be a space, a no-break space or a comma («1 900», «1,900»); a decimal is «.» or «,»
# followed by anything but exactly three digits.
_NUMBER = r"[≈~]?\s*([0-9]{1,3}(?:[ ,  ][0-9]{3})+(?![0-9])|[0-9]+)(?:[.,]([0-9]+))?"
_HEAD = re.compile(r"(?:ДНЕВНИК|DIARY)\s+(?:([0-9]{1,2})\.([0-9]{1,2})\.([0-9]{4})|([0-9]{4})-([0-9]{2})-([0-9]{2}))\s*:",
                   re.IGNORECASE)
_FIELDS = {
    "kcal": r"(?:съедено|eaten|ate)", "target": r"(?:ориентир|target)", "protein": r"(?:белок|белка|protein)",
    "fat": r"(?:жиры|жиров|жир|fat)", "fiber": r"(?:клетчатка|клетчатки|fiber|fibre)",
}
_BARE = re.compile(r"\s*" + _NUMBER + r"\s*(?:ккал|kcal)?\.?\s*", re.IGNORECASE)


class LineError(ValueError):
    """The page's food text could not be used. `reason` is a key the page turns into words."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _number(whole: str, fraction: str | None) -> float:
    value = float(re.sub(r"[ ,  ]", "", whole))
    return value + float("0." + fraction) if fraction else value


def parse(text: str, day: str | None = None) -> list:
    """[(day, values)] from the page's field. Diary lines name their own day, and several may come in one paste
    (other text around them is ignored); a later line for the same day wins. Without any diary line the whole text
    must be one number: the calories of `day`."""
    if not isinstance(text, str) or not text.strip():
        raise LineError("empty")
    heads = list(_HEAD.finditer(text))
    if not heads:
        bare = _BARE.fullmatch(text)
        if not bare:
            raise LineError("unknown")
        if not isinstance(day, str):
            raise LineError("window")
        return [(day, {"kcal": _number(*bare.groups())})]
    found = {}
    for index, head in enumerate(heads):
        d, m, y, iy, im, iday = head.groups()
        try:
            when = date(int(y), int(m), int(d)) if y else date(int(iy), int(im), int(iday))
        except ValueError:
            raise LineError("date") from None
        segment = text[head.end():heads[index + 1].start() if index + 1 < len(heads) else len(text)]
        values = {}
        for key, words in _FIELDS.items():
            match = re.search(r"(?<![а-яёa-z])" + words + r"\s*[:=]?\s*" + _NUMBER, segment, re.IGNORECASE)
            if match:
                values[key] = _number(*match.groups())
        if "kcal" not in values:
            raise LineError("no_kcal")
        found[when.isoformat()] = values
    return list(found.items())


def from_page(text: str, day: str | None, tz, source: str, via: str = "food diary", now: datetime | None = None) -> list:
    """The rows `food add` would write for what was typed or pasted on the page, all checked before any is kept."""
    now = now or utc_now()
    today = now.astimezone(tz).date()
    rows = []
    for when, values in parse(text, day):
        try:
            stamp = date.fromisoformat(when)
        except ValueError:
            raise LineError("window") from None
        if not today - timedelta(days=PAGE_BACK_DAYS) <= stamp <= today:
            raise LineError("window")
        try:
            rows += entries(stamp.isoformat(), values, source, tz, now=now, via=via)
        except ValueError:
            raise LineError("limit") from None
    return rows


def entries(day: str, values: dict, source: str, tz, reported_at: str | None = None, final: bool = False,
            now: datetime | None = None, via: str = "food diary") -> list:
    now = now or utc_now()
    stated = parse_time(reported_at) if reported_at else now
    if (stated - now).total_seconds() > 300:
        raise ValueError("The total is stated in the future")
    if date.fromisoformat(day) > stated.astimezone(tz).date():
        raise ValueError("The diary day is later than the moment its total was stated")
    if values.get("kcal") is None:
        raise ValueError("Calories are required")
    complete = final or now >= day_end(day, tz)
    rows = []
    for key, value in values.items():
        if value is None:
            continue
        metric, unit, limit = LIMITS[key]
        if not 0 <= value <= limit:
            raise ValueError(f"Implausible {key}: {value}")
        rows.append({"metric": metric, "value": round(value, 1), "unit": unit, "day": day, "time": iso(stated),
                     "source": source, "via": via, "kind": "reported", "fetched_at": iso(now),
                     "note": "final" if complete else "day not over"})
    return rows


def is_final(row: dict, tz) -> bool:
    if row.get("note") == "final":
        return True
    try:
        return parse_time(row["fetched_at"]) >= day_end(row["day"], tz)
    except (KeyError, ValueError):
        return False
