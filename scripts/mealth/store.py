"""The local store of observations. The rule lives here: a number without a source and a date is refused.

Every row says what was measured (metric, value, unit), which day it belongs to and, when known, the exact
moment; who measured it (source: the device or app, "Oura", "Withings", "iPhone"); how it reached this Mac
(via: "Oura API v2", "Apple Health export 2026-12-01"); and what kind of number it is:
    measured  — a device or a lab measured it;
    reported  — a person or an app wrote it down (a food diary);
    computed  — this dashboard calculated it from other rows (the energy balance);
    profile   — a value from an account profile with no measurement time.
"""
from __future__ import annotations

import math
import os
import re
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

from .timeutil import iso, parse_time, utc_now

KINDS = ("measured", "reported", "computed", "profile")
FIELDS = ("metric", "value", "unit", "day", "time", "source", "via", "route", "kind", "note", "fetched_at")
METRIC = re.compile(r"[a-z][a-z0-9_]{1,40}")

SCHEMA = """
CREATE TABLE IF NOT EXISTS observations (
    metric TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT NOT NULL,
    day TEXT NOT NULL,
    time TEXT,
    time_key TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL,
    via TEXT NOT NULL,
    route TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL,
    note TEXT,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (metric, day, time_key, source, route)
);
CREATE INDEX IF NOT EXISTS observations_by_day ON observations(metric, day);
"""


UPSERT = """INSERT INTO observations (metric, value, unit, day, time, time_key, source, via, route, kind, note,
                fetched_at)
            VALUES (:metric, :value, :unit, :day, :time, coalesce(:time, ''), :source, :via, :route, :kind, :note,
                :fetched_at)
            ON CONFLICT (metric, day, time_key, source, route) DO UPDATE SET
                value = excluded.value, unit = excluded.unit, via = excluded.via, kind = excluded.kind,
                note = excluded.note, fetched_at = excluded.fetched_at"""


def route_of(via: str) -> str:
    """The path without its date: "Apple Health export 2026-12-01" → "Apple Health export". The same device can
    arrive by two routes (Oura API v2 and Oura through Apple Health); they are kept apart, and a newer export of
    the same route replaces the older one."""
    return re.sub(r"\s+\d{4}-\d{2}-\d{2}$", "", via).strip() or via


class ProvenanceError(ValueError):
    """A row is missing its source, its date or a sane value."""


def _text(row, key, limit=160, required=True):
    value = row.get(key)
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ProvenanceError(f"{row.get('metric', '?')}: '{key}' is required")
    return value.strip()


def validate(row: dict, today: date | None = None) -> dict:
    if not isinstance(row, dict):
        raise ProvenanceError("An observation must be an object")
    metric = _text(row, "metric", 41)
    if not METRIC.fullmatch(metric):
        raise ProvenanceError(f"Bad metric name: {metric}")
    value = row.get("value")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ProvenanceError(f"{metric}: the value must be a finite number")
    try:
        day = date.fromisoformat(_text(row, "day", 10))
    except ValueError:
        raise ProvenanceError(f"{metric}: 'day' must be YYYY-MM-DD") from None
    if day > (today or date.today()) + timedelta(days=1):
        raise ProvenanceError(f"{metric}: a day in the future ({day})")
    moment = row.get("time")
    if moment is not None:
        try:
            moment = iso(parse_time(moment))
        except (TypeError, ValueError):
            raise ProvenanceError(f"{metric}: 'time' must be ISO 8601 with a time zone") from None
    kind = row.get("kind", "measured")
    if kind not in KINDS:
        raise ProvenanceError(f"{metric}: unknown kind {kind}")
    fetched = row.get("fetched_at") or iso(utc_now())
    via = _text(row, "via")
    return {
        "metric": metric, "value": float(value), "unit": _text(row, "unit", 16),
        "day": day.isoformat(), "time": moment, "source": _text(row, "source"), "via": via, "route": route_of(via),
        "kind": kind, "note": _text(row, "note", 400, required=False), "fetched_at": iso(parse_time(fetched)),
    }


class Store:
    def __init__(self, path: Path | str, skip=()):
        self.path = Path(path)
        self.skip = set(skip)  # metrics the person asked not to collect: never written
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            columns = [row[1] for row in db.execute("PRAGMA table_info(observations)")]
            if columns and "route" not in columns:  # a store from version 0.1.0 without routes
                with db:
                    db.execute("ALTER TABLE observations RENAME TO observations_old")
                    db.executescript(SCHEMA)
                    old = [dict(row) for row in db.execute("SELECT * FROM observations_old")]
                    for row in old:
                        row["route"] = route_of(row["via"])
                    db.executemany(
                        """INSERT OR REPLACE INTO observations (metric, value, unit, day, time, time_key, source, via,
                               route, kind, note, fetched_at)
                           VALUES (:metric, :value, :unit, :day, :time, :time_key, :source, :via, :route, :kind,
                               :note, :fetched_at)""", old)
                    db.execute("DROP TABLE observations_old")
            db.executescript(SCHEMA)
        os.chmod(self.path, 0o600)

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def add(self, rows, today: date | None = None) -> int:
        """Insert or refresh rows. All of them are checked first; one bad row stops the whole batch."""
        checked = [validate(row, today) for row in rows if row.get("metric") not in self.skip]
        with closing(self._connect()) as db, db:
            db.executemany(UPSERT, checked)
        return len(checked)

    def replace(self, rows, previous=(), today: date | None = None) -> list:
        """Add the rows of a file read again, and remove the rows its earlier version gave that this one no longer has
        (a device the app has since merged into "Apple Health", a day it has since moved). `previous` is what this
        method returned for the earlier version; the result is the keys of these rows, for next time."""
        checked = [validate(row, today) for row in rows if row.get("metric") not in self.skip]
        keys = sorted({(row["metric"], row["day"], row["time"] or "", row["source"], row["route"]) for row in checked})
        stale = {tuple(key) for key in previous if isinstance(key, (list, tuple)) and len(key) == 5} - set(keys)
        with closing(self._connect()) as db, db:
            db.executemany(UPSERT, checked)
            db.executemany("DELETE FROM observations WHERE metric = ? AND day = ? AND time_key = ? AND source = ? "
                           "AND route = ?", sorted(stale))
        return [list(key) for key in keys]

    def rows(self, metric: str | None = None, since: str | None = None) -> list:
        query, args = "SELECT * FROM observations WHERE 1=1", []
        if metric:
            query += " AND metric = ?"
            args.append(metric)
        if since:
            query += " AND day >= ?"
            args.append(since)
        query += " ORDER BY metric, day, time_key, source"
        with closing(self._connect()) as db:
            return [_public(row) for row in db.execute(query, args)]

    def daily(self, metric: str, since: str | None = None, prefer=(), highest: bool = False) -> list:
        """One row per day: the last reading of that day from the preferred source (or, with `highest`, the source
        that counted most), with the others alongside."""
        by_day = {}
        for row in self.rows(metric, since):
            by_day.setdefault(row["day"], []).append(row)
        return [_pick(rows, prefer, highest) for _, rows in sorted(by_day.items())]

    def latest(self, prefer_for=lambda metric: (), highest_for=lambda metric: False) -> list:
        with closing(self._connect()) as db:
            metrics = [row[0] for row in db.execute("SELECT DISTINCT metric FROM observations ORDER BY metric")]
            result = []
            for metric in metrics:
                day = db.execute("SELECT max(day) FROM observations WHERE metric = ?", (metric,)).fetchone()[0]
                rows = [_public(row) for row in db.execute(
                    "SELECT * FROM observations WHERE metric = ? AND day = ?", (metric, day))]
                result.append(_pick(rows, prefer_for(metric), highest_for(metric)))
            return result

    def last_days(self) -> dict:
        """The last day each route brought: {"Apple Health export": "2026-11-25", "Health Auto Export": "2026-12-07"}."""
        with closing(self._connect()) as db:
            return dict(db.execute("SELECT route, max(day) FROM observations GROUP BY route").fetchall())

    def sources(self) -> list:
        with closing(self._connect()) as db:
            return [dict(row) for row in db.execute(
                """SELECT source, max(via) AS via, count(*) AS rows, min(day) AS first_day, max(day) AS last_day,
                          max(fetched_at) AS fetched_at
                   FROM observations GROUP BY source, route ORDER BY last_day DESC, source""")]


def _public(row) -> dict:
    return {key: row[key] for key in FIELDS}


def _pick(rows: list, prefer=(), highest: bool = False) -> dict:
    """Within one day: per source and route its last reading; then the preferred one, else the most recent.
    A `prefer` entry names a source ("Oura") or a route ("Oura API v2", "Apple Health export").
    With `highest` the largest value comes first: a device that was not worn counts too few steps, not too many."""
    last = {}
    for row in sorted(rows, key=lambda r: (r["time"] or "", r["fetched_at"])):
        last[(row["source"], row["route"])] = row
    order = {}
    for index, name in enumerate(prefer):
        order.setdefault(name.casefold(), index)

    def rank(row):
        place = min(order.get(row["source"].casefold(), len(order)), order.get(row["route"].casefold(), len(order)))
        return (-row["value"] if highest else 0, place, -_stamp(row))

    ranked = sorted(last.values(), key=rank)
    chosen = dict(ranked[0])
    chosen["others"] = [{key: row[key] for key in ("value", "unit", "source", "via", "route", "time")}
                        for row in ranked[1:]]
    return chosen


def _stamp(row) -> float:
    try:
        return parse_time(row["time"]).timestamp() if row["time"] else 0.0
    except ValueError:
        return 0.0
