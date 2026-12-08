"""Apple Health export: every record keeps its own source, units are converted, nothing is merged across sources."""
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile
from zoneinfo import ZoneInfo

import _path  # noqa: F401

from mealth.sources import apple_health

BERLIN = ZoneInfo("Europe/Berlin")


def record(kind, value, unit, source, start, end=None):
    end = end or start
    return (f'<Record type="{kind}" sourceName="{source}" unit="{unit}" value="{value}" '
            f'startDate="{start}" endDate="{end}" creationDate="{end}"/>')


def sleep(source, start, end, stage="HKCategoryValueSleepAnalysisAsleepCore"):
    return (f'<Record type="HKCategoryTypeIdentifierSleepAnalysis" sourceName="{source}" value="{stage}" '
            f'startDate="{start}" endDate="{end}"/>')


EXPORT = "\n".join([
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<HealthData locale="en_US">',
    '<ExportDate value="2026-12-03 09:00:00 +0100"/>',
    '<Me HKCharacteristicTypeIdentifierBiologicalSex="HKBiologicalSexNotSet"/>',
    record("HKQuantityTypeIdentifierStepCount", 4000, "count", "iPhone", "2026-12-01 09:00:00 +0100"),
    record("HKQuantityTypeIdentifierStepCount", 3000, "count", "iPhone", "2026-12-01 18:00:00 +0100"),
    record("HKQuantityTypeIdentifierStepCount", 8100, "count", "Oura", "2026-12-01 12:00:00 +0100"),
    record("HKQuantityTypeIdentifierStepCount", 500, "count", "iPhone", "2026-12-03 08:00:00 +0100"),
    record("HKQuantityTypeIdentifierBodyMass", 180, "lb", "Renpho", "2026-12-01 07:40:12 +0100"),
    record("HKQuantityTypeIdentifierBodyMass", 81.2, "kg", "Renpho", "2026-12-02 07:41:00 +0100"),
    record("HKQuantityTypeIdentifierBodyFatPercentage", 0.231, "%", "Renpho", "2026-12-02 07:41:00 +0100"),
    record("HKQuantityTypeIdentifierHeartRateVariabilitySDNN", 40, "ms", "Apple Watch", "2026-12-01 03:00:00 +0100"),
    record("HKQuantityTypeIdentifierHeartRateVariabilitySDNN", 60, "ms", "Apple Watch", "2026-12-01 04:00:00 +0100"),
    record("HKQuantityTypeIdentifierActiveEnergyBurned", 418.4, "kJ", "Apple Watch", "2026-12-01 10:00:00 +0100"),
    record("HKQuantityTypeIdentifierDietaryEnergyConsumed", 2100, "kcal", "Yazio", "2026-12-01 20:00:00 +0100"),
    record("HKQuantityTypeIdentifierDietaryEnergyConsumed", 900, "kcal", "Yazio", "2026-12-03 08:30:00 +0100"),
    record("HKQuantityTypeIdentifierBodyMass", 70, "stone", "Old app", "2026-12-01 07:00:00 +0100"),
    record("HKQuantityTypeIdentifierBodyFatPercentage", 1.5, "%", "Broken", "2026-12-01 07:00:00 +0100"),
    # One night from Oura: 23:30–03:00 and 03:30–07:00 (a 30-minute gap is the same sleep), plus an overlap.
    sleep("Oura", "2026-11-30 23:30:00 +0100", "2026-12-01 03:00:00 +0100"),
    sleep("Oura", "2026-12-01 02:30:00 +0100", "2026-12-01 03:00:00 +0100", "HKCategoryValueSleepAnalysisAsleepDeep"),
    sleep("Oura", "2026-12-01 03:30:00 +0100", "2026-12-01 07:00:00 +0100", "HKCategoryValueSleepAnalysisAsleepREM"),
    sleep("Oura", "2026-12-01 07:00:00 +0100", "2026-12-01 07:20:00 +0100", "HKCategoryValueSleepAnalysisAwake"),
    sleep("Apple Watch", "2026-12-01 00:00:00 +0100", "2026-12-01 06:00:00 +0100"),
    "</HealthData>",
])


class AppleHealthTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.zip = Path(self.folder.name) / "export.zip"
        with ZipFile(self.zip, "w") as archive:
            archive.writestr("apple_health_export/export.xml", EXPORT)
        self.result = apple_health.read_export(self.zip, BERLIN)
        self.rows = self.result["rows"]

    def tearDown(self):
        self.folder.cleanup()

    def find(self, metric, source, day=None):
        return [r for r in self.rows if r["metric"] == metric and r["source"] == source and (day is None or r["day"] == day)]

    def test_every_row_says_where_it_came_from_and_how_fresh_the_file_is(self):
        self.assertTrue(self.rows)
        for row in self.rows:
            self.assertTrue(row["source"])
            self.assertEqual(row["via"], "Apple Health export 2026-12-03")
            self.assertRegex(row["day"], r"^\d{4}-\d{2}-\d{2}$")

    def test_steps_are_summed_per_source_and_never_merged(self):
        self.assertEqual(self.find("steps", "iPhone")[0]["value"], 7000)
        self.assertEqual(self.find("steps", "Oura")[0]["value"], 8100)

    def test_scale_samples_keep_their_exact_time_and_are_converted(self):
        first = self.find("weight", "Renpho", "2026-12-01")[0]
        self.assertAlmostEqual(first["value"], 81.647, places=3)
        self.assertEqual(first["time"], "2026-12-01T07:40:12+01:00")
        self.assertAlmostEqual(self.find("body_fat", "Renpho")[0]["value"], 23.1)

    def test_means_energy_and_food(self):
        self.assertEqual(self.find("hrv_sdnn", "Apple Watch")[0]["value"], 50)
        self.assertEqual(self.find("active_kcal", "Apple Watch")[0]["value"], 100)
        food = {r["day"]: r for r in self.find("eaten_kcal", "Yazio")}
        self.assertEqual((food["2026-12-01"]["note"], food["2026-12-01"]["kind"]), ("final", "reported"))
        self.assertEqual(food["2026-12-03"]["note"], "day not over")  # exported before that day ended

    def test_totals_of_the_day_the_export_was_taken_say_the_day_was_not_over(self):
        # Exported at 09:00 on 3 December: that day's steps were still growing, the days before were finished.
        steps = {row["day"]: row for row in self.result["rows"] if row["metric"] == "steps"}
        self.assertTrue(steps, "the fixture has steps")
        for day, row in steps.items():
            self.assertEqual(row.get("note"), "day not over" if day >= "2026-12-03" else None, day)

    def test_sleep_counts_overlaps_once_and_goes_to_the_wake_day(self):
        self.assertEqual(self.find("sleep_minutes", "Oura")[0], {
            "metric": "sleep_minutes", "value": 420, "unit": "min", "day": "2026-12-01", "source": "Oura",
            "via": "Apple Health export 2026-12-03", "kind": "measured"})
        self.assertEqual(self.find("sleep_minutes", "Apple Watch")[0]["value"], 360)

    def test_unknown_units_and_impossible_values_are_counted_not_converted(self):
        self.assertEqual(self.find("weight", "Old app"), [])
        self.assertEqual(self.find("body_fat", "Broken"), [])
        counts = self.result["counts"]
        self.assertEqual(counts["unknown_unit:BodyMass:stone"], 1)
        self.assertEqual(counts["unusable"], 1)

    def test_a_real_sized_doctype_and_a_localized_name_are_no_obstacle(self):
        # iPhones write a DOCTYPE of about 7 KB before <HealthData>, and name the file in the phone's language.
        doctype = "<!DOCTYPE HealthData [\n" + "".join(f"<!ATTLIST Record attr{i} CDATA #IMPLIED>\n" for i in range(300)) + "]>"
        self.assertGreater(len(doctype), 8000)
        localized = Path(self.folder.name) / "localized.zip"
        with ZipFile(localized, "w") as archive:
            archive.writestr("apple_health_export/экспорт.xml", EXPORT.replace("<HealthData", doctype + "\n<HealthData", 1))
            archive.writestr("apple_health_export/export_cda.xml", "<?xml version=\"1.0\"?><ClinicalDocument/>" + " " * 9000)
        result = apple_health.read_export(localized, BERLIN)
        self.assertEqual(len(result["rows"]), len(self.rows))

    def test_a_zip_without_export_xml_is_refused(self):
        other = Path(self.folder.name) / "other.zip"
        with ZipFile(other, "w") as archive:
            archive.writestr("notes.txt", "hello")
        with self.assertRaises(ValueError):
            apple_health.read_export(other, BERLIN)


if __name__ == "__main__":
    unittest.main()
