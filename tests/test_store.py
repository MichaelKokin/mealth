"""The rule of the project: no number gets in without a source and a date."""
import tempfile
import unittest
from datetime import date
from pathlib import Path

import _path  # noqa: F401

from mealth.store import ProvenanceError, Store, validate

GOOD = {"metric": "weight", "value": 81.4, "unit": "kg", "day": "2026-12-01", "time": "2026-12-01T07:40:00+01:00",
        "source": "Withings", "via": "Withings API", "kind": "measured"}


class ValidateTests(unittest.TestCase):
    def test_a_complete_row_passes_and_keeps_its_time_zone(self):
        row = validate(GOOD, today=date(2026, 12, 6))
        self.assertEqual((row["time"], row["source"], row["via"]), ("2026-12-01T07:40:00+01:00", "Withings", "Withings API"))

    def test_rows_without_source_via_or_date_are_refused(self):
        for key in ("source", "via", "day", "unit"):
            with self.subTest(missing=key):
                with self.assertRaises(ProvenanceError):
                    validate({k: v for k, v in GOOD.items() if k != key}, today=date(2026, 12, 6))
        with self.assertRaises(ProvenanceError):
            validate({**GOOD, "source": "  "}, today=date(2026, 12, 6))

    def test_bad_values_and_times_are_refused(self):
        for bad in ({"value": float("nan")}, {"value": True}, {"value": "81"}, {"day": "01.12.2026"},
                    {"time": "2026-12-01T07:40:00"}, {"kind": "guess"}, {"day": "2027-01-01"}, {"metric": "Weight!"}):
            with self.subTest(bad=bad):
                with self.assertRaises(ProvenanceError):
                    validate({**GOOD, **bad}, today=date(2026, 12, 6))


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.folder.name) / "data" / "m.sqlite3")

    def tearDown(self):
        self.folder.cleanup()

    def test_store_file_is_private(self):
        self.assertEqual(self.store.path.stat().st_mode & 0o777, 0o600)

    def test_one_bad_row_stops_the_whole_batch(self):
        with self.assertRaises(ProvenanceError):
            self.store.add([GOOD, {**GOOD, "source": ""}])
        self.assertEqual(self.store.rows(), [])

    def test_the_same_row_twice_is_one_row(self):
        self.store.add([GOOD])
        self.store.add([{**GOOD, "value": 81.5}])
        rows = self.store.rows("weight")
        self.assertEqual([(r["value"], r["source"]) for r in rows], [(81.5, "Withings")])

    def test_latest_takes_the_newest_day_and_keeps_other_sources_alongside(self):
        self.store.add([
            {**GOOD, "day": "2026-11-30", "time": "2026-11-30T07:00:00+01:00", "value": 82.0},
            GOOD,
            {**GOOD, "source": "Renpho", "via": "Apple Health export 2026-12-02", "time": "2026-12-01T07:41:00+01:00",
             "value": 81.6},
            {"metric": "steps", "value": 9000, "unit": "steps", "day": "2026-12-01", "source": "iPhone",
             "via": "Apple Health export 2026-12-02"},
            {"metric": "steps", "value": 11000, "unit": "steps", "day": "2026-12-01", "source": "Oura", "via": "Oura API v2"},
        ])
        latest = {row["metric"]: row for row in self.store.latest(lambda metric: ["Oura"] if metric == "steps" else [])}
        self.assertEqual((latest["weight"]["source"], latest["weight"]["value"]), ("Renpho", 81.6))
        self.assertEqual([o["source"] for o in latest["weight"]["others"]], ["Withings"])
        self.assertEqual((latest["steps"]["source"], latest["steps"]["value"]), ("Oura", 11000))
        self.assertEqual(latest["steps"]["others"][0]["source"], "iPhone")

    def test_daily_keeps_the_last_reading_of_each_day(self):
        self.store.add([{**GOOD, "time": "2026-12-01T07:40:00+01:00", "value": 81.4},
                        {**GOOD, "time": "2026-12-01T21:10:00+01:00", "value": 82.3}])
        self.assertEqual([r["value"] for r in self.store.daily("weight")], [82.3])

    def test_sources_summary(self):
        self.store.add([GOOD])
        (summary,) = self.store.sources()
        self.assertEqual((summary["source"], summary["via"], summary["rows"], summary["last_day"]),
                         ("Withings", "Withings API", 1, "2026-12-01"))


if __name__ == "__main__":
    unittest.main()


class RouteTests(unittest.TestCase):
    """One device, two routes: Oura through its API and through Apple Health stay apart."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "m.sqlite3"
        self.store = Store(self.path)
        steps = {"metric": "steps", "unit": "steps", "day": "2026-12-05", "source": "Oura"}
        self.store.add([{**steps, "value": 8100, "via": "Oura API v2", "fetched_at": "2026-12-06T08:00:00+00:00"},
                        {**steps, "value": 7900, "via": "Apple Health export 2026-12-05",
                         "fetched_at": "2026-12-06T09:00:00+00:00"}], today=date(2026, 12, 6))

    def tearDown(self):
        self.folder.cleanup()

    def test_both_routes_are_kept_and_prefer_can_name_a_route(self):
        self.assertEqual(len(self.store.rows("steps")), 2)
        by_api = self.store.daily("steps", prefer=["Oura API v2"])[0]
        self.assertEqual((by_api["value"], by_api["route"]), (8100, "Oura API v2"))
        self.assertEqual(by_api["others"][0]["route"], "Apple Health export")
        by_export = self.store.daily("steps", prefer=["Apple Health export"])[0]
        self.assertEqual(by_export["value"], 7900)

    def test_highest_shows_the_device_that_counted_most(self):
        self.store.add([{"metric": "steps", "unit": "steps", "day": "2026-12-05", "source": "WHOOP", "value": 9000,
                         "via": "WHOOP API v2"}], today=date(2026, 12, 6))
        day = self.store.daily("steps", highest=True)[0]
        self.assertEqual((day["source"], day["value"]), ("WHOOP", 9000))
        self.assertEqual(sorted(other["value"] for other in day["others"]), [7900, 8100])
        latest = {row["metric"]: row for row in self.store.latest(highest_for=lambda metric: metric == "steps")}
        self.assertEqual(latest["steps"]["value"], 9000)
        self.assertEqual(self.store.daily("steps")[0]["value"], 8100)  # without it: the most recent reading

    def test_a_newer_export_replaces_the_older_one(self):
        self.store.add([{"metric": "steps", "unit": "steps", "day": "2026-12-05", "source": "Oura", "value": 8000,
                         "via": "Apple Health export 2026-12-06"}], today=date(2026, 12, 6))
        rows = self.store.rows("steps")
        self.assertEqual(sorted(row["value"] for row in rows), [8000, 8100])
        self.assertIn({"source": "Oura", "via": "Apple Health export 2026-12-06"},
                      [{k: s[k] for k in ("source", "via")} for s in self.store.sources()])

    def test_a_store_without_routes_is_upgraded(self):
        import sqlite3
        old = Path(self.folder.name) / "old.sqlite3"
        with sqlite3.connect(old) as db:
            db.executescript("""CREATE TABLE observations (metric TEXT NOT NULL, value REAL NOT NULL, unit TEXT NOT NULL,
                day TEXT NOT NULL, time TEXT, time_key TEXT NOT NULL DEFAULT '', source TEXT NOT NULL, via TEXT NOT NULL,
                kind TEXT NOT NULL, note TEXT, fetched_at TEXT NOT NULL, PRIMARY KEY (metric, day, time_key, source));
                INSERT INTO observations VALUES ('weight', 70.1, 'kg', '2026-12-01', NULL, '', 'Renpho',
                'Apple Health export 2026-12-02', 'measured', NULL, '2026-12-02T10:00:00+00:00');""")
        db.close()
        rows = Store(old).rows("weight")
        self.assertEqual((rows[0]["value"], rows[0]["route"]), (70.1, "Apple Health export"))
