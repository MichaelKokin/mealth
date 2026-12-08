"""Apple Health every day: Health Auto Export files from iCloud, and a new export.zip imported by itself."""
import json
import os
import plistlib
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zipfile import ZipFile
from zoneinfo import ZoneInfo

import _path  # noqa: F401
from test_apple_health import EXPORT
from test_cli_and_repo import run

from mealth import connect, services, state
from mealth.config import Config
from mealth.server import summary
from mealth.sources import health_auto_export as live
from mealth.store import Store

BERLIN = ZoneInfo("Europe/Berlin")


def metric(name, units, *rows):
    return {"name": name, "units": units, "data": list(rows)}


# Two days from the app with Summarize Data on: minutes from one device carry its name, shared minutes "A|B".
PAYLOAD = {"data": {"metrics": [
    metric("step_count", "count",
           {"date": "2026-12-04 09:00:00 +0100", "qty": 1000, "source": "Watch"},
           {"date": "2026-12-05 08:00:00 +0100", "qty": 300, "source": "Watch"},
           {"date": "2026-12-05 08:01:00 +0100", "qty": 200, "source": "Watch|iPhone"},
           {"date": "2026-12-05 08:02:00 +0100", "qty": 100, "source": "iPhone"}),
    metric("active_energy", "kJ",
           {"date": "2026-12-05 10:00:00 +0100", "qty": 418.4, "source": "Watch"}),
    metric("heart_rate", "count/min",
           {"date": "2026-12-05 10:00:00 +0100", "Min": 50, "Avg": 60, "Max": 70, "source": "Watch"},
           {"date": "2026-12-05 10:01:00 +0100", "Min": 60, "Avg": 70, "Max": 80, "source": "Watch"}),
    metric("blood_oxygen_saturation", "%",
           {"date": "2026-12-05 03:00:00 +0100", "qty": 95.9, "source": "Ring"},
           {"date": "2026-12-05 04:00:00 +0100", "qty": 150, "source": "Ring"}),
    metric("weight_body_mass", "kg", {"date": "2026-12-05 07:40:12 +0100", "qty": 81.6, "source": "Scale"}),
    metric("body_fat_percentage", "%", {"date": "2026-12-05 07:40:12 +0100", "qty": 23.1, "source": "Scale"}),
    metric("waist_circumference", "furlong", {"date": "2026-12-05 07:40:12 +0100", "qty": 1, "source": "Tape"}),
    metric("walking_speed", "km/hr", {"date": "2026-12-05 12:00:00 +0100", "qty": 5, "source": "iPhone"}),
    {"name": "sleep_analysis", "units": "hr", "data": [
        {"date": "2026-12-05 00:00:00 +0100", "totalSleep": 7.5, "asleep": 7.5, "awake": 0.4,
         "sleepStart": "2026-12-04 23:10:00 +0100", "sleepEnd": "2026-12-05 07:05:00 +0100", "source": "Ring"}]},
]}}
WRITTEN = datetime(2026, 12, 5, 18, 0, tzinfo=BERLIN)  # the 5th was not over when the app wrote the file


class ReadTests(unittest.TestCase):
    def setUp(self):
        self.result = live.rows_from(PAYLOAD, BERLIN, WRITTEN)
        self.rows = self.result["rows"]

    def find(self, name, day="2026-12-05"):
        return [row for row in self.rows if row["metric"] == name and row["day"] == day]

    def test_devices_the_app_merged_stay_one_stream_with_the_devices_named(self):
        steps = self.find("steps")
        self.assertEqual([(row["source"], row["value"]) for row in steps], [("Apple Health", 600)])
        self.assertIn("devices combined by Apple Health: Watch, iPhone", steps[0]["note"])
        earlier = self.find("steps", "2026-12-04")[0]  # the whole metric is merged, so the 4th is that stream too
        self.assertEqual((earlier["source"], earlier["value"]), ("Apple Health", 1000))

    def test_a_day_not_over_when_the_file_was_written_says_so_and_a_finished_one_does_not(self):
        self.assertTrue(self.find("steps")[0]["note"].endswith("day not over"))
        self.assertNotIn("day not over", self.find("steps", "2026-12-04")[0].get("note", ""))

    def test_units_means_and_samples(self):
        self.assertEqual([(r["source"], r["value"], r["unit"]) for r in self.find("active_kcal")], [("Watch", 100.0, "kcal")])
        self.assertEqual(self.find("hr_avg")[0]["value"], 65)
        self.assertIn("mean of 2 readings", self.find("hr_avg")[0]["note"])
        weight = self.find("weight")[0]
        self.assertEqual((weight["value"], weight["source"], weight["time"]), (81.6, "Scale", "2026-12-05T07:40:12+01:00"))
        self.assertEqual(self.find("body_fat")[0]["value"], 23.1)  # the app writes percent, not a fraction
        self.assertEqual(self.find("spo2")[0]["value"], 95.9)  # 150 % is impossible and left out

    def test_sleep_counts_on_the_day_of_waking(self):
        self.assertEqual([(r["source"], r["value"]) for r in self.find("sleep_minutes")], [("Ring", 450)])

    def test_what_cannot_be_read_is_counted_and_unknown_metrics_are_ignored(self):
        counts = self.result["counts"]
        self.assertEqual(counts["unusable"], 1)
        self.assertEqual(counts["unknown_unit:waist_circumference:furlong"], 1)
        self.assertFalse(any(row["metric"] == "walking_speed" for row in self.rows))
        with self.assertRaises(ValueError):
            live.rows_from({"data": {}}, BERLIN, WRITTEN)

    def test_every_row_says_where_it_came_from(self):
        for row in self.rows:
            self.assertEqual(row["via"], "Health Auto Export 2026-12-05")
            self.assertTrue(row["source"] and row["day"] and row["kind"] == "measured", row)


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        root = Path(self.folder.name)
        self.config = Config(root / "MEALTH")
        self.config.data["timezone"] = "Europe/Berlin"
        self.exports = root / "iCloud" / "Daily"
        self.exports.mkdir(parents=True)
        self.store = Store(self.config.store_path)

    def tearDown(self):
        self.folder.cleanup()

    def write(self, name, payload, when):
        path = self.exports / name
        path.write_text(json.dumps(payload))
        os.utime(path, (when.timestamp(), when.timestamp()))
        return path

    def test_each_file_is_read_once_and_a_rewritten_one_replaces_its_numbers(self):
        path = self.write("HealthAutoExport-2026-12-05.json", PAYLOAD, WRITTEN)
        first = live.sync(self.store, self.config, [self.exports], icloud_only=lambda p: False)
        self.assertEqual((first["files"], first["last_day"]), (1, "2026-12-05"))
        self.assertEqual(live.sync(self.store, self.config, [self.exports], icloud_only=lambda p: False)["files"], 0)
        self.assertEqual(oct(live.seen_path(self.config).stat().st_mode & 0o777), "0o600")
        # The app writes the same day again after midnight: more steps, and the day is now over.
        later = json.loads(json.dumps(PAYLOAD))
        later["data"]["metrics"][0]["data"].append({"date": "2026-12-05 21:00:00 +0100", "qty": 400, "source": "Watch|iPhone"})
        self.write(path.name, later, datetime(2026, 12, 6, 9, 0, tzinfo=BERLIN))
        self.assertEqual(live.sync(self.store, self.config, [self.exports], icloud_only=lambda p: False)["files"], 1)
        steps = [row for row in self.store.rows("steps") if row["day"] == "2026-12-05"]
        self.assertEqual([(row["value"], "day not over" in (row["note"] or "")) for row in steps], [(1000.0, False)])

    def test_a_file_read_again_drops_rows_its_earlier_version_gave_and_this_one_does_not(self):
        # Seen on real files: early in the day only the phone had counted, so the file named one device; the same
        # file written again after midnight had merged the watch in, and the phone's row must not stay behind.
        morning = {"data": {"metrics": [
            metric("step_count", "count", {"date": "2026-12-07 08:00:00 +0100", "qty": 74, "source": "iPhone"}),
            metric("weight_body_mass", "kg", {"date": "2026-12-07 07:40:00 +0100", "qty": 81.6, "source": "Scale"})]}}
        path = self.write("HealthAutoExport-2026-12-07.json", morning, datetime(2026, 12, 7, 9, 37, tzinfo=BERLIN))
        self.write("HealthAutoExport-2026-12-06.json", {"data": {"metrics": [  # another file gives the same weighing
            metric("weight_body_mass", "kg", {"date": "2026-12-07 07:40:00 +0100", "qty": 81.6, "source": "Scale"})]}},
            datetime(2026, 12, 7, 9, 0, tzinfo=BERLIN))
        live.sync(self.store, self.config, [self.exports], icloud_only=lambda p: False)
        night = {"data": {"metrics": [metric("step_count", "count",
            {"date": "2026-12-07 08:00:00 +0100", "qty": 74, "source": "iPhone|Watch"},
            {"date": "2026-12-07 17:00:00 +0100", "qty": 9000, "source": "Watch"})]}}
        self.write(path.name, night, datetime(2026, 12, 8, 22, 31, tzinfo=BERLIN))
        self.assertEqual(live.sync(self.store, self.config, [self.exports], icloud_only=lambda p: False)["files"], 1)
        steps = [(row["source"], row["value"], row["note"]) for row in self.store.rows("steps")]
        self.assertEqual(steps, [("Apple Health", 9074.0, "devices combined by Apple Health: Watch, iPhone")])
        self.assertEqual([row["value"] for row in self.store.rows("weight")], [81.6])
        # A file read before rows were remembered keeps working; it is read again once it changes.
        seen = json.loads(live.seen_path(self.config).read_text())
        seen[str(path)] = seen[str(path)]["version"]
        live.seen_path(self.config).write_text(json.dumps(seen))
        self.assertEqual(live.sync(self.store, self.config, [self.exports], icloud_only=lambda p: False)["files"], 0)

    def test_a_file_still_in_icloud_is_asked_for_and_read_next_time(self):
        self.write("HealthAutoExport-2026-12-05.json", PAYLOAD, WRITTEN)
        calls = []
        waiting = live.sync(self.store, self.config, [self.exports], run=lambda args, **kw: calls.append(args),
                            icloud_only=lambda p: True)
        self.assertEqual((waiting["files"], waiting["waiting"]), (0, 1))
        self.assertEqual(calls[0][:2], ["/usr/bin/brctl", "download"])
        self.assertEqual(self.store.rows("steps"), [])
        self.assertEqual(live.sync(self.store, self.config, [self.exports], icloud_only=lambda p: False)["files"], 1)

    def test_a_broken_file_stops_only_itself(self):
        (self.exports / "half.json").write_text('{"data": {"metrics": [')
        self.write("HealthAutoExport-2026-12-05.json", PAYLOAD, WRITTEN)
        result = live.sync(self.store, self.config, [self.exports], icloud_only=lambda p: False)
        self.assertEqual((result["files"], result["bad"]), (1, 1))
        self.assertTrue(self.store.rows("steps"))

    def test_the_apps_own_icloud_folder_is_found_without_its_settings_folder(self):
        container = Path(self.folder.name) / "container"
        for name in ("Automations", "Daily health", "Workouts"):
            (container / name).mkdir(parents=True)
        with mock.patch.object(live, "CONTAINER", container):
            self.assertEqual([path.name for path in live.folders(self.config)], ["Daily health", "Workouts"])
            self.config.data["sources"] = {"apple_live": {"folders": [str(self.exports)]}}
            self.assertEqual(live.folders(self.config), [self.exports])
        with mock.patch.object(live, "CONTAINER", Path(self.folder.name) / "missing"):
            self.config.data["sources"] = {}
            self.assertEqual(live.folders(self.config), [])

    def test_the_agent_page_and_the_overview_say_how_fresh_apple_health_is(self):
        self.write("HealthAutoExport-2026-12-05.json", PAYLOAD, WRITTEN)
        self.config.data["plan"] = ["apple_health", "apple_live"]
        live.sync(self.store, self.config, [self.exports], icloud_only=lambda p: False)
        state.record(self.config, "apple_live", rows=10, extra={"last_file": "2026-12-05T17:00:00+00:00", "waiting": 0})
        page = connect.status(self.config, self.store, now=datetime(2026, 12, 6, 12, 0, tzinfo=BERLIN))
        info = page["sources"]["apple_live"]
        self.assertEqual((info["status"], info["stale"]), ("connected", False))
        later = connect.status(self.config, self.store, now=datetime(2026, 12, 9, 12, 0, tzinfo=BERLIN))
        self.assertTrue(later["sources"]["apple_live"]["stale"])
        self.assertEqual(summary(self.store, self.config)["apple"]["live"], "2026-12-05")


class CliTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        root = Path(self.folder.name)
        self.home = root / "MEALTH"
        self.home.mkdir()
        self.exports = root / "exports"
        self.landing = root / "landing"
        for folder in (self.exports, self.landing):
            folder.mkdir()
        run(["init", "--timezone", "Europe/Berlin"], self.home)
        data = json.loads((self.home / "mealth.json").read_text())
        data["sources"] = {"apple_live": {"folders": [str(self.exports)]}, "apple_health": {"places": [str(self.landing)]}}
        (self.home / "mealth.json").write_text(json.dumps(data))

    def tearDown(self):
        self.folder.cleanup()

    def test_sync_reads_the_daily_files_and_keeps_what_happened(self):
        (self.exports / "HealthAutoExport-2026-12-05.json").write_text(json.dumps(PAYLOAD))
        out = run(["sync"], self.home).stdout
        self.assertIn("apple_live: 1 new files", out)
        saved = json.loads((self.home / "data" / "state.json").read_text())["apple_live"]
        self.assertTrue(saved["ok"] and saved["last_file"] and saved["last_day"] == "2026-12-05")
        self.assertIn("0 new files", run(["sync", "apple_live"], self.home).stdout)

    def test_an_empty_folder_says_no_files_yet(self):
        result = run(["sync", "apple_live"], self.home, check=False)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads((self.home / "data" / "state.json").read_text())["apple_live"]["error"], "no_files")

    def test_a_new_export_is_imported_by_itself_once(self):
        self.assertEqual(run(["import-apple", "--auto"], self.home).stdout, "")  # nothing there yet: quiet
        with ZipFile(self.landing / "export.zip", "w") as archive:
            archive.writestr("apple_health_export/export.xml", EXPORT)
        first = run(["import-apple", "--auto"], self.home)
        self.assertGreater(json.loads(first.stdout)["rows"], 0)
        self.assertEqual(run(["import-apple", "--auto"], self.home).stdout, "")  # the same file: nothing to do

    def test_the_service_watches_the_places_an_export_lands(self):
        config = Config(self.home)
        job = services.plists(config, python="/usr/bin/python3")["apple"]
        self.assertEqual(job["ProgramArguments"][-2:], ["import-apple", "--auto"])
        self.assertEqual(job["WatchPaths"], [str(self.landing)])
        plistlib.dumps(job)  # a valid plist
        config.data["sources"]["apple_health"]["export_path"] = "/tmp/export.zip"
        self.assertEqual(services.plists(config)["apple"]["WatchPaths"], ["/tmp/export.zip"])


if __name__ == "__main__":
    unittest.main()
