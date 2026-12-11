"""The medical record, the overview and the daily check: the questionnaire, entries that count only once the person
confirms them, the document's words kept as written, dates the documents name, and quiet days that call no model."""
import json
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path

import _path  # noqa: F401

from mealth import daily, demo_medical, labs, medical, overview, wording
from mealth.__main__ import demo_labs_fill, demo_medical_fill
from mealth.config import Config
from mealth.store import Store

TODAY = date(2026, 12, 11)
TEXT = ("Riverside Clinic\nDate: 2026-06-01\nFindings:\nBlood pressure 128/82 mmHg.\nConclusion:\nRoutine check-up.\n"
        "Plan:\nRepeat fasting glucose in 3 months.\nControl visit by 15.03.2027.")
ENTRY = {"date": "2026-06-01", "type": "visit", "title": "Check-up", "clinic": "Riverside Clinic",
         "findings": ["Blood pressure 128/82 mmHg."], "conclusions": ["Routine check-up."],
         "instructions": ["Repeat fasting glucose in 3 months.", "Control visit by 15.03.2027."]}


def reader(texts):
    return lambda paths: [{"file": str(p), "pages": [{"text": texts[Path(p).name], "how": "text"}], "error": None} for p in paths]


class Base(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.config = Config(self.folder.name)
        self.config.data.update(timezone="Europe/Berlin", language="en")
        self.base = medical.folder(self.config)
        self.base.mkdir(parents=True)
        (self.base / "visit.pdf").write_bytes(b"%PDF-1.4 made up")
        medical.scan(self.config, read=reader({"visit.pdf": TEXT}))

    def tearDown(self):
        self.folder.cleanup()


class QuestionnaireTests(Base):
    def test_answers_are_kept_as_structured_lists_and_every_field_can_be_skipped(self):
        kept = medical.set_profile(self.config, {"conditions": [{"name": "  Hay   fever ", "since": "2012", "extra": "dropped"}],
                                                 "medicines": [{"name": "Vitamin D3", "dose": "1000 IU"}, {"dose": "no name"}],
                                                 "goals": ["Sleep more", ""], "allergies": []})
        self.assertEqual(kept, {"conditions": [{"name": "Hay fever", "since": "2012"}], "medicines": [{"name": "Vitamin D3", "dose": "1000 IU"}],
                                "goals": [{"text": "Sleep more"}]})
        self.assertEqual(medical.load(self.config)["profile"], kept)
        self.assertEqual(medical.set_profile(self.config, {}), {})
        self.assertEqual(medical.summary(self.config, today=TODAY)["profile"], {})
        self.assertEqual(Path(medical.path_for(self.config)).stat().st_mode & 0o777, 0o600)
        with self.assertRaises(ValueError):
            medical.set_profile(self.config, {"conditions": "not a list"})

    def test_the_demo_questionnaire_passes_the_same_check(self):
        self.assertEqual(medical.clean_profile(demo_medical.PROFILE), demo_medical.PROFILE)


class EntryReviewTests(Base):
    def test_an_entry_counts_only_after_the_person_confirms_it(self):
        item = medical.propose(self.config, "visit.pdf", 1, ENTRY, today=TODAY)
        self.assertEqual(item["reasons"], ["model"])
        data = medical.summary(self.config, today=TODAY)
        self.assertEqual((data["entries"], data["followups"], data["conditions"]), ([], [], []))
        self.assertEqual(len(data["queue"]), 1)
        self.assertIn("Routine check-up.", data["queue"][0]["page_text"])
        medical.review(self.config, item["id"], "confirm", today=TODAY)
        data = medical.summary(self.config, today=TODAY)
        self.assertEqual(data["queue"], [])
        entry = data["entries"][0]
        self.assertEqual((entry["title"], entry["file"], entry["page"], entry["read_by"], entry["fixed"]), ("Check-up", "visit.pdf", 1, "model", False))
        self.assertEqual(entry["conclusions"], ["Routine check-up."])

    def test_unconfirmed_and_skipped_entries_never_show(self):
        first = medical.propose(self.config, "visit.pdf", 1, ENTRY, today=TODAY)
        medical.propose(self.config, "visit.pdf", 1, {**ENTRY, "title": "Other", "conditions": ["Something named"]}, today=TODAY)
        medical.review(self.config, first["id"], "skip", today=TODAY)
        data = medical.summary(self.config, today=TODAY)
        self.assertEqual((data["entries"], data["conditions"], data["followups"], data["types"]), ([], [], [], []))
        self.assertEqual(len(data["queue"]), 1)
        self.assertEqual(overview.facts(None, self.config, today=TODAY)["changed"], [])

    def test_a_fix_keeps_the_persons_values_and_a_line_not_in_the_file_is_marked(self):
        item = medical.propose(self.config, "visit.pdf", 1, {**ENTRY, "conclusions": ["Hypertension stage 1."]}, today=TODAY)
        self.assertIn("not_in_text", item["reasons"])
        self.assertEqual(item["unquoted"], ["Hypertension stage 1."])
        reply = medical.review(self.config, item["id"], "fix", {"conclusions": ["Routine check-up."], "title": "GP check-up"}, today=TODAY)
        self.assertTrue(reply["entry"]["fixed"])
        self.assertEqual((reply["entry"]["title"], reply["entry"]["unquoted"]), ("GP check-up", []))

    def test_wrong_input_is_refused(self):
        with self.assertRaises(FileNotFoundError):
            medical.propose(self.config, "../outside.pdf", 1, ENTRY, today=TODAY)
        for bad in ({**ENTRY, "date": "2027-01-01"}, {**ENTRY, "title": ""}, {**ENTRY, "findings": 5}):
            with self.assertRaises(ValueError):
                medical.clean_entry(bad, TODAY)
        with self.assertRaises(ValueError):
            medical.review(self.config, "x", "approve", today=TODAY)
        with self.assertRaises(KeyError):
            medical.review(self.config, "missing", "confirm", today=TODAY)


class FollowupTests(unittest.TestCase):
    def test_dates_come_from_the_line_or_an_interval_from_the_document_in_three_languages(self):
        written = date(2026, 6, 1)
        cases = {"Repeat fasting glucose in 3 months.": ("2026-09-01", "interval"),
                 "Control visit by 15.03.2027.": ("2027-03-15", "written"),
                 "Next booster in 10 years.": ("2036-06-01", "interval"),
                 "Повторить анализ через полгода": ("2026-12-01", "interval"),
                 "Контроль через 2 недели": ("2026-06-15", "interval"),
                 "УЗИ через месяц": ("2026-07-01", "interval"),
                 "Repetir análisis en 6 meses": ("2026-12-01", "interval"),
                 "Revisión dentro de dos semanas": ("2026-06-15", "interval"),
                 "Take with food": None, "Seen in 2025-01-01": None}
        for line, expected in cases.items():
            self.assertEqual(medical.due_in(line, written), expected, line)

    def test_followups_keep_the_documents_words_and_mark_passed_dates(self):
        entry = {**ENTRY, "id": "e1", "file": "visit.pdf", "page": 1, "followups": [{"what": "See the allergist", "due": "2027-01-10"}]}
        out = medical.followups([entry], TODAY)
        self.assertEqual([(f["what"], f["due"], f["basis"], f["passed"]) for f in out],
                         [("Repeat fasting glucose in 3 months.", "2026-09-01", "interval", True),
                          ("See the allergist", "2027-01-10", "given", False),
                          ("Control visit by 15.03.2027.", "2027-03-15", "written", False)])


class DailyTests(Base):
    def test_a_quiet_day_calls_no_model_and_leaves_the_overview_alone(self):
        first = daily.run(None, self.config, today=TODAY, read=reader({"visit.pdf": TEXT}))
        self.assertFalse(first["quiet"])
        self.assertEqual(first["changes"], {"files_new": ["medical/visit.pdf"]})
        task = json.loads(daily.task_path(self.config).read_text())
        self.assertEqual(task["changes"]["files_new"], ["medical/visit.pdf"])
        overview.save(None, self.config, {"sections": {"missing": [{"text": "One document waits.", "refs": ["folder:medical"]}]}}, model="test")
        self.assertFalse(daily.task_path(self.config).exists())
        kept = overview.path_for(self.config)
        stamp = kept.stat().st_mtime_ns
        time.sleep(0.01)
        self.assertEqual(daily.run(None, self.config, today=TODAY)["quiet"], True)
        self.assertEqual(kept.stat().st_mtime_ns, stamp)
        self.assertEqual(daily.status(self.config)["last"], "quiet")

    def test_new_files_answers_and_reached_dates_each_wake_the_agent(self):
        daily.run(None, self.config, today=TODAY, read=reader({"visit.pdf": TEXT}))
        daily.done(None, self.config)
        medical.set_profile(self.config, {"goals": ["Walk more"]})
        self.assertEqual(daily.run(None, self.config, today=TODAY)["changes"], {"profile": True})
        daily.done(None, self.config)
        (self.base / "new.pdf").write_bytes(b"%PDF-1.4 another")
        found = daily.run(None, self.config, today=TODAY, read=reader({"new.pdf": "Plan:\nReview in 6 months."}))
        self.assertEqual(found["changes"], {"files_new": ["medical/new.pdf"]})
        self.assertEqual(medical.load(self.config)["files"]["new.pdf"]["status"], "read")
        daily.done(None, self.config)
        item = medical.propose(self.config, "visit.pdf", 1, ENTRY, today=TODAY)
        medical.review(self.config, item["id"], "confirm", today=TODAY)
        reached = daily.run(None, self.config, today=TODAY)["changes"]
        self.assertEqual(list(reached), ["due_reached"])  # the glucose repeat is past due; the March visit is not yet
        self.assertEqual(len(reached["due_reached"]), 1)

    def test_device_days_count_as_new(self):
        old = {"files": {}, "devices": {"Oura API": "2026-12-09"}, "profile": "x", "due": []}
        new = {"files": {}, "devices": {"Oura API": "2026-12-10", "Apple Health export": "2026-11-01"}, "profile": "x", "due": []}
        self.assertEqual(daily.changes(old, new), {"devices": [{"route": "Apple Health export", "from": None, "to": "2026-11-01"},
                                                               {"route": "Oura API", "from": "2026-12-09", "to": "2026-12-10"}]})
        self.assertEqual(daily.changes(new, new), {})


class OverviewTests(Base):
    def test_every_sentence_needs_a_known_source_and_no_advice_or_diagnosis(self):
        ok = {"sections": {"due": [{"text": "The plan says «Repeat fasting glucose in 3 months.»", "refs": ["folder:medical"]}]}}
        self.assertEqual(overview.save(None, self.config, ok)["sections"]["due"][0]["refs"], ["folder:medical"])
        bad = [{"sections": {"due": [{"text": "No source here.", "refs": []}]}},
               {"sections": {"due": [{"text": "Unknown.", "refs": ["entry:nope"]}]}},
               {"sections": {"mood": []}},
               {"sections": {"topics": [{"text": "You have a fatty liver.", "refs": ["folder:medical"]}]}},
               {"sections": {"topics": [{"text": "You should repeat the test.", "refs": ["folder:medical"]}]}},
               {"sections": {"topics": [{"text": "Это признак диабета.", "refs": ["folder:medical"]}]}},
               {"sections": {"topics": [{"text": "Deberías repetir el análisis.", "refs": ["folder:medical"]}]}}]
        for payload in bad:
            with self.assertRaises(ValueError, msg=payload):
                overview.save(None, self.config, payload)

    def test_quoted_document_words_pass_but_own_words_are_checked(self):
        self.assertEqual(wording.problems("The report says «diagnosis: rhinitis»."), [])
        self.assertTrue(wording.problems("The diagnosis is rhinitis."))

    def test_without_an_agent_the_facts_name_what_is_missing(self):
        facts = overview.build(None, self.config, today=TODAY)
        self.assertIsNone(facts["agent"])
        keys = [item["key"] for item in facts["facts"]["missing"]]
        self.assertEqual(keys, ["noProfile", "noLabs", "noDevices"])


class DemoTests(unittest.TestCase):
    def test_the_demo_fills_every_block_and_its_overview_passes_the_checks(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Config(folder)
            for code in ("en", "ru", "es"):
                config.data.update(timezone="Europe/Berlin", language=code)
                store = Store(config.data_dir / "demo.sqlite3")
                demo_labs_fill(config)
                self.assertEqual(demo_medical_fill(config, store), 4)
                data = medical.summary(config, demo=True)
                self.assertEqual((len(data["entries"]), len(data["queue"])), (3, 1))
                self.assertTrue(all(not row["unquoted"] for row in data["entries"] + data["queue"]))
                self.assertTrue(data["followups"] and data["conditions"] and data["medicines"] and data["allergies"] and data["vaccinations"])
                built = overview.build(store, config, demo=True)
                self.assertEqual(built["agent"]["language"], code)
                self.assertTrue(all(built["agent"]["sections"][key] for key in overview.SECTIONS))
                self.assertEqual(built["daily"]["last"], "quiet")
                for name in labs.files_in(medical.folder(config, demo=True)):
                    self.assertIn(b"DEMO", name.read_bytes())


if __name__ == "__main__":
    unittest.main()
