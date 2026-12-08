"""Height and tape measurements the person reports, and the records/ folders for medical documents and lab results."""
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import _path  # noqa: F401
from test_cli_and_repo import run

from mealth import body, records
from mealth.config import Config
from mealth.store import Store

BERLIN = ZoneInfo("Europe/Berlin")
NOON = datetime(2026, 12, 8, 11, 0, tzinfo=timezone.utc)


class BodyTests(unittest.TestCase):
    def test_measurements_become_reported_rows_with_their_day_and_source(self):
        rows = body.entries("2026-12-01", {"waist": 84, "height": 178.04}, " tape measure ", BERLIN, now=NOON)
        self.assertEqual([(row["metric"], row["value"], row["unit"], row["day"], row["source"], row["kind"]) for row in rows],
                         [("height", 178.0, "cm", "2026-12-01", "tape measure", "reported"),
                          ("waist", 84.0, "cm", "2026-12-01", "tape measure", "reported")])
        self.assertNotIn("time", rows[0])  # a past day has no time of day
        self.assertIn("time", body.entries("2026-12-08", {"waist": 84}, "tape", BERLIN, now=NOON)[0])

    def test_unclear_measurements_are_refused(self):
        for day, values, source in (("2026-12-09", {"waist": 84}, "tape"), ("2026-12-01", {"waist": 84}, " "),
                                    ("2026-12-01", {"waist": 5}, "tape"), ("2026-12-01", {"height": 300}, "tape"),
                                    ("2026-12-01", {}, "tape")):
            with self.assertRaises(ValueError, msg=(day, values, source)):
                body.entries(day, values, source, BERLIN, now=NOON)


class RecordsTests(unittest.TestCase):
    def test_the_page_lists_the_files_but_not_hidden_ones_or_links(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Config(folder)
            self.assertEqual(records.listing(config)["medical"], {"folder": str(config.records_dir / "medical"),
                                                                  "exists": False, "files": [], "more": False})
            records.create(config)
            for kind in records.KINDS:
                self.assertEqual((config.records_dir / kind).stat().st_mode & 0o777, 0o700)
            labs = config.records_dir / "labs"
            (labs / "2026").mkdir()
            (labs / "2026" / "blood.pdf").write_bytes(b"%PDF-1.4 demo")
            (labs / ".DS_Store").write_bytes(b"x")
            os.symlink("/etc/hosts", labs / "link.txt")
            listing = records.listing(config)
            self.assertEqual([(item["name"], item["size"]) for item in listing["labs"]["files"]],
                             [(os.path.join("2026", "blood.pdf"), 13)])
            self.assertEqual(listing["medical"]["files"], [])
            self.assertTrue(listing["medical"]["exists"])


class CliTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.home = Path(self.folder.name) / "MEALTH"
        self.home.mkdir()

    def tearDown(self):
        self.folder.cleanup()

    def test_init_asks_for_language_name_and_birth_and_keeps_records_out_of_git(self):
        (self.home / ".gitignore").write_text("data/\n")  # a project made before records/ existed
        info = json.loads(run(["init", "--timezone", "Europe/Berlin", "--language", "es", "--name", "Alex",
                               "--born", "1990-03-14"], self.home).stdout)
        self.assertEqual((info["language"], info["profile"]), ("es", {"name": "Alex", "born": "1990-03-14"}))
        self.assertEqual(sorted((self.home / ".gitignore").read_text().splitlines()), ["data/", "records/"])
        for kind in ("medical", "labs"):
            self.assertTrue((self.home / "records" / kind).is_dir())
        run(["init", "--name", ""], self.home)
        self.assertEqual(json.loads((self.home / "mealth.json").read_text())["profile"], {"born": "1990-03-14"})
        self.assertNotEqual(run(["init", "--born", "14.03.1990"], self.home, check=False).returncode, 0)
        self.assertNotEqual(run(["init", "--language", "xx"], self.home, check=False).returncode, 0)

    def test_body_add_saves_the_measurements_with_their_source(self):
        run(["init", "--timezone", "Europe/Berlin"], self.home)
        out = json.loads(run(["body", "add", "--day", "2026-12-01", "--waist", "84", "--height", "178",
                              "--source", "tape measure"], self.home).stdout)
        self.assertEqual((out["saved"], out["values"]), (2, {"height": 178.0, "waist": 84.0}))
        store = Store(self.home / "data" / "mealth.sqlite3")
        self.assertEqual([(row["value"], row["source"]) for row in store.rows("waist")], [(84.0, "tape measure")])
        refused = run(["body", "add", "--day", "2026-12-01", "--waist", "84"], self.home, check=False)
        self.assertNotEqual(refused.returncode, 0)


if __name__ == "__main__":
    unittest.main()
