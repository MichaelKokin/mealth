"""Apple Health every day, through the iPhone app Health Auto Export (a paid automation writes JSON files to iCloud).

A full Apple Health export is a snapshot: it is old the day after it is made. Health Auto Export can write the day's
data to iCloud Drive on its own (on the iPhone: iCloud Drive → Auto Export → <automation>), as files named like
HealthAutoExport-2026-12-05.json. This module reads those files from the Mac's copy of iCloud and adds them to the
store, so the page stays fresh with no export by hand. iOS lets the app read Health only while the iPhone is unlocked
(help.healthyapps.dev, Automations, checked 2026-12-08), so files come when iOS allows, not on a clock.

    Where:  the app's own iCloud folder, one subfolder per automation
            (~/Library/Mobile Documents/iCloud~com~ifunography~HealthExport/Documents/<automation>/),
            or folders named in mealth.json: "sources": {"apple_live": {"folders": ["~/…"]}}.
    What:   steps, energy, heart, HRV, breathing, SpO2, weight and body composition, sleep.
    Rules:  every row keeps the device that measured it. With Summarize Data on, the app merges devices minute by minute
            and names a minute "Apple Watch|iPhone"; such a metric is kept as one stream, source "Apple Health", with
            the devices in its note, because the app has already removed the double counting.
            A file written before its day ended marks that day "day not over".
            A file is read once per version (its time and size are kept in data/apple-live.json), so a file iCloud
            has moved off the Mac is never needed again; a new or changed one still in iCloud is downloaded first.
            A file read again replaces what its earlier version gave: data/apple-live.json also keeps which rows
            each file gave, so a row the new version no longer has is removed, unless another file still gives it.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from ..timeutil import day_end, iso, parse_time
from .apple_health import KCAL, LENGTH, MASS, in_icloud_only

NAME = "apple_live"
VIA = "Health Auto Export"
COMBINED = "Apple Health"
CONTAINER = Path.home() / "Library/Mobile Documents/iCloud~com~ifunography~HealthExport/Documents"
SETTINGS_FOLDERS = {"Automations"}  # the app keeps its own settings there, not exports
MAX_BYTES = 30_000_000
# The app's metric name → (metric, unit, factors per unit it writes, how a day is formed)
QUANTITIES = {
    "step_count": ("steps", "steps", {"count": 1}, "sum"),
    "active_energy": ("active_kcal", "kcal", KCAL, "sum"),
    "basal_energy_burned": ("basal_kcal", "kcal", KCAL, "sum"),
    "heart_rate": ("hr_avg", "bpm", {"count/min": 1}, "mean"),
    "resting_heart_rate": ("resting_hr", "bpm", {"count/min": 1}, "mean"),
    "heart_rate_variability": ("hrv_sdnn", "ms", {"ms": 1}, "mean"),
    "respiratory_rate": ("respiratory_rate", "/min", {"count/min": 1}, "mean"),
    "blood_oxygen_saturation": ("spo2", "%", {"%": 1}, "mean"),
    "weight_body_mass": ("weight", "kg", MASS, "sample"),
    "body_fat_percentage": ("body_fat", "%", {"%": 1}, "sample"),
    "lean_body_mass": ("lean_mass", "kg", MASS, "sample"),
    "body_mass_index": ("bmi", "kg/m²", {"count": 1}, "sample"),
    "height": ("height", "cm", LENGTH, "sample"),
    "waist_circumference": ("waist", "cm", LENGTH, "sample"),
}
LIMITS = {"spo2": 100, "body_fat": 100}


def folders(config) -> list:
    """The folders named in mealth.json, else every automation folder the app has in iCloud."""
    named = config.source(NAME).get("folders")
    if isinstance(named, list) and named:
        return [Path(str(item)).expanduser() for item in named]
    try:
        return sorted(path for path in CONTAINER.iterdir()
                      if path.is_dir() and not path.is_symlink() and path.name not in SETTINGS_FOLDERS)
    except OSError:
        return []


def files(places) -> list:
    """(path, stat) of every export file in these folders, oldest first."""
    found = []
    for place in places:
        try:
            entries = list(Path(place).iterdir())
        except OSError:
            continue
        for path in entries:
            if path.suffix.casefold() != ".json" or path.is_symlink():
                continue
            try:
                info = path.stat()
            except OSError:
                continue
            if path.is_file() and 0 < info.st_size <= MAX_BYTES:
                found.append((path, info))
    return sorted(found, key=lambda item: (item[1].st_mtime_ns, str(item[0])))


def _number(value) -> float:
    if isinstance(value, bool):
        raise ValueError("not a number")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("not a number")
    return number


def _devices(source) -> list:
    return [name.strip() for name in str(source or "").split("|") if name.strip()]


def rows_from(payload, tz, written_at: datetime) -> dict:
    """Observations from one file. written_at is when the app wrote it: a day not over by then is marked."""
    data = payload.get("data") if isinstance(payload, dict) else None
    metrics = data.get("metrics") if isinstance(data, dict) else None
    if not isinstance(metrics, list):
        raise ValueError("Not a Health Auto Export file")
    via = f"{VIA} {written_at.astimezone(tz).date().isoformat()}"
    sums, means, samples, sleep = defaultdict(float), defaultdict(lambda: [0.0, 0]), {}, {}
    combined = defaultdict(set)  # (metric, day) → the devices merged into one "Apple Health" stream
    counts = defaultdict(int)
    for block in metrics:
        if not isinstance(block, dict):
            continue
        name, unit_written = block.get("name"), block.get("units")
        entries = [row for row in block.get("data") or [] if isinstance(row, dict)]
        if name == "sleep_analysis":
            for row in entries:
                try:
                    _sleep(row, unit_written, tz, sleep)
                    counts["sleep"] += 1
                except (KeyError, TypeError, ValueError, OverflowError):
                    counts["unusable"] += 1
            continue
        known = QUANTITIES.get(name)
        if not known:
            continue
        metric, unit, factors, style = known
        factor = factors.get(str(unit_written))
        if factor is None:
            counts[f"unknown_unit:{name}:{unit_written}"] += 1
            continue
        merged = any("|" in str(row.get("source") or "") for row in entries)
        for row in entries:
            try:
                moment = parse_time(row["date"])
                value = _number(row["qty"] if "qty" in row else row["Avg"]) * factor
                if value < 0 or value > LIMITS.get(metric, math.inf) or (metric == "weight" and value == 0):
                    raise ValueError("implausible value")
                devices = _devices(row.get("source"))
                source = COMBINED if merged else (devices[0] if devices else COMBINED)
            except (KeyError, TypeError, ValueError, OverflowError):
                counts["unusable"] += 1
                continue
            day = moment.astimezone(tz).date().isoformat()
            if merged:
                combined[(metric, day)].update(devices)
            counts[metric] += 1
            if style == "sum":
                sums[(metric, unit, day, source)] += value
            elif style == "mean":
                entry = means[(metric, unit, day, source)]
                entry[0] += value
                entry[1] += 1
            else:
                samples[(metric, moment, source)] = (unit, value)

    def open_day(day):
        return written_at < day_end(day, tz)

    def note_for(metric, day, extra=None):
        parts = []
        if combined.get((metric, day)):
            parts.append("devices combined by Apple Health: " + ", ".join(sorted(combined[(metric, day)])))
        if extra:
            parts.append(extra)
        if open_day(day):
            parts.append("day not over")
        return "; ".join(parts)[:400] or None

    rows = []
    for (metric, unit, day, source), total in sums.items():
        rows.append({"metric": metric, "value": round(total, 0 if metric == "steps" else 1), "unit": unit, "day": day,
                     "source": source, "via": via, "kind": "measured", "note": note_for(metric, day)})
    for (metric, unit, day, source), (total, count) in means.items():
        rows.append({"metric": metric, "value": round(total / count, 1), "unit": unit, "day": day, "source": source,
                     "via": via, "kind": "measured", "note": note_for(metric, day, f"mean of {count} readings")})
    for (metric, moment, source), (unit, value) in samples.items():
        rows.append({"metric": metric, "value": round(value, 3), "unit": unit,
                     "day": moment.astimezone(tz).date().isoformat(), "time": iso(moment), "source": source,
                     "via": via, "kind": "measured"})
    for (day, source), minutes in sleep.items():
        rows.append({"metric": "sleep_minutes", "value": minutes, "unit": "min", "day": day, "source": source,
                     "via": via, "kind": "measured"})
    for row in rows:
        if row.get("note") is None:
            row.pop("note", None)
    return {"rows": rows, "counts": dict(counts)}


def _sleep(row, unit, tz, sleep):
    """The app's nightly summary: hours asleep, counted on the day of waking. Awake time and time in bed are left out."""
    hours = _number(row["totalSleep"] if "totalSleep" in row else row["asleep"])
    factor = {"hr": 60, "h": 60, "min": 1}.get(str(unit))
    if factor is None or hours < 0:
        raise ValueError("unknown sleep unit")
    end = parse_time(row.get("sleepEnd") or row.get("inBedEnd") or row["date"])
    devices = _devices(row.get("source"))
    key = (end.astimezone(tz).date().isoformat(), " + ".join(devices) or COMBINED)
    sleep[key] = max(sleep.get(key, 0), round(hours * factor))


def seen_path(config) -> Path:
    return config.data_dir / "apple-live.json"


def _load_seen(config) -> dict:
    try:
        data = json.loads(seen_path(config).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_seen(config, seen: dict) -> None:
    target = seen_path(config)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(seen, ensure_ascii=False, indent=1), encoding="utf-8")
    os.chmod(temporary, 0o600)
    os.replace(temporary, target)


def request_download(path: Path, run=subprocess.run) -> None:
    """Ask iCloud Drive to bring the file to this Mac and return at once; the next sync reads it."""
    try:
        run(["/usr/bin/brctl", "download", str(path)], capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        pass


def sync(store, config, places=None, run=subprocess.run, icloud_only=in_icloud_only) -> dict:
    """Read every new or changed file. Returns what was read; raises nothing for one bad file."""
    places = folders(config) if places is None else places
    seen = _load_seen(config)
    result = {"folders": [str(place) for place in places], "files": 0, "rows": 0, "waiting": 0, "bad": 0,
              "last_day": None, "last_file": None}
    for path, info in files(places):
        version = [info.st_mtime_ns, info.st_size]
        written = datetime.fromtimestamp(info.st_mtime, timezone.utc)
        if result["last_file"] is None or iso(written) > result["last_file"]:
            result["last_file"] = iso(written)
        entry = seen.get(str(path))
        if isinstance(entry, list):  # kept before rows were remembered: the version alone
            entry = {"version": entry, "keys": []}
        entry = entry if isinstance(entry, dict) else {}
        if entry.get("version") == version:
            continue
        if icloud_only(path):
            request_download(path, run)
            result["waiting"] += 1
            continue
        others = {tuple(key) for name, item in seen.items() if name != str(path) and isinstance(item, dict)
                  for key in item.get("keys") or []}
        try:
            read = rows_from(json.loads(path.read_bytes()), config.tz, written)
            keys = store.replace(read["rows"], [key for key in entry.get("keys") or [] if tuple(key) not in others])
        except (OSError, ValueError) as error:  # ProvenanceError is a ValueError: one bad file stops only itself
            result["bad"] += 1
            result.setdefault("errors", []).append(f"{path.name}: {str(error)[:120]}")
            continue
        seen[str(path)] = {"version": version, "keys": keys}
        result["files"] += 1
        result["rows"] += len(read["rows"])
        days = [row["day"] for row in read["rows"]]
        if days and (result["last_day"] is None or max(days) > result["last_day"]):
            result["last_day"] = max(days)
    _save_seen(config, seen)
    return result
