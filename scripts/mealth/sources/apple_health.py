"""Apple Health export (iPhone: Health → your picture → Export All Health Data → export.zip).

This is the common path for every device that writes to Apple Health: Apple Watch, Oura, Garmin Connect,
Withings, Renpho, Zepp Life and most other scales and food apps. Each record keeps its own sourceName, so a
weight from a Renpho scale still says "Renpho", and the export date says how fresh the file is.

The XML is streamed straight from the zip, so a multi-gigabyte export needs little memory. Nothing is merged
across sources: steps from the iPhone and from a watch stay two rows, and the page shows the preferred one.
"""
from __future__ import annotations

import math
import os
import subprocess
import time
from collections import defaultdict
from datetime import timedelta
from pathlib import Path
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from ..timeutil import day_end, iso, parse_time

PREFIX = "HKQuantityTypeIdentifier"
KCAL = {"kcal": 1, "Cal": 1, "kJ": 1 / 4.184}
MASS = {"kg": 1, "lb": 0.45359237, "g": 0.001}
LENGTH = {"cm": 1, "m": 100, "in": 2.54, "ft": 30.48}
# Apple type → (metric, unit, factors per export unit, how a day is formed)
QUANTITIES = {
    "StepCount": ("steps", "steps", {"count": 1}, "sum"),
    "ActiveEnergyBurned": ("active_kcal", "kcal", KCAL, "sum"),
    "BasalEnergyBurned": ("basal_kcal", "kcal", KCAL, "sum"),
    "DietaryEnergyConsumed": ("eaten_kcal", "kcal", KCAL, "sum"),
    "DietaryProtein": ("protein_g", "g", {"g": 1}, "sum"),
    "HeartRate": ("hr_avg", "bpm", {"count/min": 1}, "mean"),
    "RestingHeartRate": ("resting_hr", "bpm", {"count/min": 1}, "mean"),
    "HeartRateVariabilitySDNN": ("hrv_sdnn", "ms", {"ms": 1, "s": 1000}, "mean"),
    "RespiratoryRate": ("respiratory_rate", "/min", {"count/min": 1}, "mean"),
    "OxygenSaturation": ("spo2", "%", {"%": 100}, "mean"),
    "BodyMass": ("weight", "kg", MASS, "sample"),
    "BodyFatPercentage": ("body_fat", "%", {"%": 100}, "sample"),
    "LeanBodyMass": ("lean_mass", "kg", MASS, "sample"),
    "BodyMassIndex": ("bmi", "kg/m²", {"count": 1}, "sample"),
    "Height": ("height", "cm", LENGTH, "sample"),
    "WaistCircumference": ("waist", "cm", LENGTH, "sample"),
}
SLEEP = "HKCategoryTypeIdentifierSleepAnalysis"
ASLEEP = {"HKCategoryValueSleepAnalysisAsleep" + stage for stage in ("", "Unspecified", "Core", "Deep", "REM")}
# Watches and rings that tell the stages apart write them as their own values; Core is Apple's name for light sleep.
STAGES = {"HKCategoryValueSleepAnalysisAsleepCore": "sleep_light", "HKCategoryValueSleepAnalysisAsleepDeep": "sleep_deep",
          "HKCategoryValueSleepAnalysisAsleepREM": "sleep_rem", "HKCategoryValueSleepAnalysisAwake": "sleep_awake"}
WORKOUT = "HKWorkoutActivityType"
DURATION = {"min": 1, "s": 1 / 60, "h": 60}
DISTANCE = {"km": 1, "m": 0.001, "mi": 1.609344}
NEW_SESSION = timedelta(minutes=90)


def asleep_minutes(intervals, tz) -> dict:
    """Minutes asleep per wake-up day from one source's intervals; overlaps count once, a 90-min gap is a new sleep."""
    days = defaultdict(float)
    covered, seconds = None, 0.0
    for start, end in sorted(intervals):
        if covered is not None and start - covered > NEW_SESSION:
            days[covered.astimezone(tz).date().isoformat()] += seconds
            covered, seconds = None, 0.0
        if covered is None:
            covered, seconds = end, (end - start).total_seconds()
        elif end > covered:
            seconds += (end - max(start, covered)).total_seconds()
            covered = end
    if covered is not None:
        days[covered.astimezone(tz).date().isoformat()] += seconds
    return {day: round(total / 60) for day, total in days.items()}


# A file in iCloud Drive that the Mac has not downloaded yet: it exists, has a size, but no data on disk.
SF_DATALESS = 0x40000000


def in_icloud_only(path: Path) -> bool:
    try:
        return bool(getattr(os.stat(path), "st_flags", 0) & SF_DATALESS)
    except OSError:
        return False


def download_from_icloud(path: Path, wait: float = 600, run=subprocess.run, sleep=time.sleep, check=in_icloud_only) -> bool:
    """Ask iCloud Drive to download the file (`brctl download`) and wait until its data is on the Mac."""
    if not check(path):
        return True
    run(["/usr/bin/brctl", "download", str(path)], capture_output=True, timeout=30)
    waited = 0.0
    while check(path) and waited < wait:
        sleep(2)
        waited += 2
    return not check(path)


HEAD_BYTES = 256 * 1024  # how far into each XML the root element is looked for


def health_xml(archive: ZipFile) -> str:
    """The main XML of the export. iPhones in other languages name it differently ("export.xml",
    "Export.xml", "экспорт.xml", "exportar.xml"…), so it is found by its root element, not by its name."""
    candidates = []
    for info in archive.infolist():
        name = info.filename
        if not name.lower().endswith(".xml") or "/workout-routes/" in name or "/electrocardiograms/" in name:
            continue
        # A real export.xml opens with a DOCTYPE of about 7 KB before its root, so look well past that.
        with archive.open(info) as data:
            head = data.read(HEAD_BYTES)
        if b"<HealthData" in head:
            candidates.append((info.file_size, name))
    if not candidates:
        raise ValueError("No Apple Health data in this zip (expected apple_health_export/<export>.xml)")
    return max(candidates)[1]


def looks_like_export(path: Path) -> bool:
    try:
        with ZipFile(path) as archive:
            return any(name.startswith("apple_health_export/") for name in archive.namelist()[:50])
    except (OSError, BadZipFile):
        return False


# AirDrop puts files in Downloads; the iPhone's "Save to Files → iCloud Drive" puts them at its top level.
PLACES = ("~/Downloads", "~/Library/Mobile Documents/com~apple~CloudDocs")


def places(config) -> list:
    """Where exports are looked for: mealth.json "sources": {"apple_health": {"places": [...]}}, else Downloads and
    the top of iCloud Drive."""
    named = config.source("apple_health").get("places")
    return [str(item) for item in named] if isinstance(named, list) and named else list(PLACES)


def find_exports(places, days: int = 14, now: float | None = None) -> list:
    """Zip files with an Apple Health export in exactly these folders (not their subfolders), newest first."""
    now = now or time.time()
    found = []
    for place in places:
        place = Path(place).expanduser()
        if not place.is_dir():
            continue
        for path in place.glob("*.zip"):
            try:
                info = path.stat()
            except OSError:
                continue
            if now - info.st_mtime > days * 86400:
                continue
            icloud = in_icloud_only(path)
            if icloud or looks_like_export(path):
                found.append({"path": str(path), "size_mb": round(info.st_size / 1e6, 1), "modified": info.st_mtime,
                              "in_icloud_only": icloud})
    return sorted(found, key=lambda item: -item["modified"])


def read_export(path: Path, tz, progress=None) -> dict:
    """Observations from export.zip, plus counts of what was read, skipped and why."""
    sums = defaultdict(float)
    means = defaultdict(lambda: [0.0, 0])
    samples = {}
    sleep = defaultdict(list)
    stages = defaultdict(list)
    workouts = []
    counts = defaultdict(int)
    exported = None
    if in_icloud_only(path):
        raise ValueError("The file is still in iCloud, not on this Mac yet: run import-apple again to download it")
    seen = 0
    with ZipFile(path) as archive:
        with archive.open(health_xml(archive)) as data:
            events = ElementTree.iterparse(data, events=("start", "end"))
            _, root = next(events)
            if root.tag != "HealthData":
                raise ValueError("This is not an Apple Health export")
            depth = 1
            for event, element in events:
                if event == "start":
                    depth += 1
                    continue
                depth -= 1
                if depth != 1:
                    continue
                fields = element.attrib
                try:
                    if element.tag == "ExportDate":
                        exported = parse_time(fields["value"])
                    elif element.tag == "Workout":
                        workouts.extend(_workout(element, tz))
                        counts["workouts"] += 1
                    elif element.tag == "Record":
                        _record(fields, tz, sums, means, samples, sleep, counts, stages)
                        seen += 1
                        if progress and seen % 500000 == 0:
                            progress(seen)
                except (KeyError, ValueError, OverflowError):
                    counts["unusable"] += 1
                root.clear()
    via = "Apple Health export" + (f" {exported.astimezone(tz).date().isoformat()}" if exported else "")
    rows = []
    for (metric, unit, day, source), total in sums.items():
        row = {"metric": metric, "value": round(total, 1 if metric != "steps" else 0), "unit": unit, "day": day,
               "source": source, "via": via, "kind": "reported" if metric in ("eaten_kcal", "protein_g") else "measured"}
        if exported and exported < day_end(day, tz):
            row["note"] = "day not over"  # the export was taken before this day ended: its totals were still growing
        elif exported and metric in ("eaten_kcal", "protein_g"):
            row["note"] = "final"
        rows.append(row)
    for (metric, unit, day, source), (total, count) in means.items():
        rows.append({"metric": metric, "value": round(total / count, 1), "unit": unit, "day": day,
                     "source": source, "via": via, "kind": "measured", "note": f"mean of {count} readings"})
    for (metric, moment, source), (unit, value) in samples.items():
        rows.append({"metric": metric, "value": round(value, 3), "unit": unit, "day": moment.astimezone(tz).date().isoformat(),
                     "time": iso(moment), "source": source, "via": via, "kind": "measured"})
    for source, intervals in sleep.items():
        for day, minutes in asleep_minutes(intervals, tz).items():
            rows.append({"metric": "sleep_minutes", "value": minutes, "unit": "min", "day": day, "source": source,
                         "via": via, "kind": "measured"})
    for (source, metric), intervals in stages.items():
        for day, minutes in asleep_minutes(intervals, tz).items():
            rows.append({"metric": metric, "value": minutes, "unit": "min", "day": day, "source": source,
                         "via": via, "kind": "measured"})
    rows.extend({**row, "via": via} for row in workouts)
    return {"rows": rows, "counts": dict(counts), "exported_at": iso(exported) if exported else None}


def sport_name(kind: str) -> str:
    """HKWorkoutActivityTypeTraditionalStrengthTraining → traditional strength training."""
    words, word = [], ""
    for letter in kind[len(WORKOUT):] if kind.startswith(WORKOUT) else kind:
        if letter.isupper() and word:
            words.append(word)
            word = ""
        word += letter.lower()
    return " ".join(words + [word] if word else words)


def _workout(element, tz) -> list:
    """One workout as rows at its end: minutes, energy and distance, from its attributes or its WorkoutStatistics."""
    fields = element.attrib
    end = parse_time(fields["endDate"])
    minutes = float(fields["duration"]) * DURATION[fields.get("durationUnit", "min")] if fields.get("duration") else None
    kcal = float(fields["totalEnergyBurned"]) * KCAL[fields.get("totalEnergyBurnedUnit", "kcal")] if fields.get("totalEnergyBurned") else None
    km = float(fields["totalDistance"]) * DISTANCE[fields.get("totalDistanceUnit", "km")] if fields.get("totalDistance") else None
    for stat in element.iter("WorkoutStatistics"):
        kind = stat.get("type", "")
        if kcal is None and kind.endswith("ActiveEnergyBurned") and stat.get("sum"):
            kcal = float(stat.get("sum")) * KCAL[stat.get("unit", "kcal")]
        elif km is None and kind.startswith(PREFIX + "Distance") and stat.get("sum"):
            km = float(stat.get("sum")) * DISTANCE[stat.get("unit", "km")]
    sport = sport_name(fields.get("workoutActivityType", ""))
    base = {"day": end.astimezone(tz).date().isoformat(), "time": iso(end), "source": (fields.get("sourceName") or "Apple Health").strip(),
            "kind": "measured", "note": "Apple Health workout" + (": " + sport[:60] if sport else "")}
    out = []
    for metric, value, unit, digits in (("workout_minutes", minutes, "min", 0), ("workout_kcal", kcal, "kcal", 0), ("workout_km", km, "km", 2)):
        if value is not None and math.isfinite(value) and value > 0 and not (metric == "workout_minutes" and value >= 24 * 60):
            out.append({**base, "metric": metric, "value": round(value, digits), "unit": unit})
    return out


def _record(fields, tz, sums, means, samples, sleep, counts, stages=None):
    kind = fields.get("type", "")
    source = (fields.get("sourceName") or "Apple Health").strip()
    if kind == SLEEP:
        value = fields.get("value")
        if value in ASLEEP or (stages is not None and value in STAGES):
            start, end = parse_time(fields["startDate"]), parse_time(fields["endDate"])
            if end > start:
                if value in ASLEEP:
                    sleep[source].append((start, end))
                    counts["sleep"] += 1
                if stages is not None and value in STAGES:
                    stages[(source, STAGES[value])].append((start, end))
        return
    if not kind.startswith(PREFIX):
        return
    known = QUANTITIES.get(kind[len(PREFIX):])
    if not known:
        return
    metric, unit, factors, style = known
    factor = factors.get(fields.get("unit"))
    if factor is None:
        counts["unknown_unit:" + kind[len(PREFIX):] + ":" + str(fields.get("unit"))] += 1
        return
    value = float(fields["value"]) * factor
    if not math.isfinite(value) or value < 0 or (metric == "body_fat" and value > 100):
        raise ValueError("Implausible value")
    start = parse_time(fields["startDate"])
    day = start.astimezone(tz).date().isoformat()
    counts[metric] += 1
    if style == "sum":
        sums[(metric, unit, day, source)] += value
    elif style == "mean":
        entry = means[(metric, unit, day, source)]
        entry[0] += value
        entry[1] += 1
    else:
        samples[(metric, start, source)] = (unit, value)


def import_export(store, config, path, progress=None) -> dict:
    result = read_export(Path(path), config.tz, progress)
    store.add(result["rows"])
    sources = sorted({row["source"] for row in result["rows"]})
    return {"rows": len(result["rows"]), "sources": sources, "counts": result["counts"],
            "exported_at": result["exported_at"]}
