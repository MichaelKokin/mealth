"""The medical record, the overview and the daily check: the questionnaire, entries that count only once the person
confirms them, the document's words kept as written, dates the documents name, and quiet days that call no model."""
import json
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path

import _path  # noqa: F401

from mealth import daily, demo_medical, history, labs, medical, overview, topics, wording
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


def entry(id_, day, title, **more):
    return {"id": id_, "date": day, "title": title, "type": more.pop("type", "visit"), **more}


def due(id_, what, day, written, title="Visit"):
    return {"entry": id_, "what": what, "due": day, "passed": day < TODAY.isoformat(), "title": title, "date": written}


class TopicTests(unittest.TestCase):
    def test_an_entry_is_filed_by_its_title_then_its_specialty_then_its_words_in_three_languages(self):
        self.assertEqual(topics.topic_of(entry("a", "2026-01-01", "Abdominal ultrasound")), "liver")
        self.assertEqual(topics.topic_of(entry("a", "2026-01-01", "Consultation", specialty="Cardiology")), "heart")
        self.assertEqual(topics.topic_of(entry("a", "2026-01-01", "Visit", conclusions=["Mild gastritis."])), "stomach")
        self.assertEqual(topics.topic_of(entry("a", "2026-01-01", "УЗИ брюшной полости")), "liver")
        self.assertEqual(topics.topic_of(entry("a", "2026-01-01", "Консультация аллерголога")), "allergy")
        self.assertEqual(topics.topic_of(entry("a", "2026-01-01", "Esguince de tobillo")), "joints")
        self.assertEqual(topics.topic_of(entry("a", "2026-01-01", "Record", type="vaccination")), "vaccines")
        self.assertEqual(topics.topic_of(entry("a", "2026-01-01", "Visit")), "other")
        self.assertEqual(topics.topic_of(entry("a", "2026-01-01", "Abdominal ultrasound", topic="gallbladder")), "gallbladder")  # the agent's

    def test_the_event_of_an_entry_comes_from_what_it_holds(self):
        self.assertEqual(topics.event_of(entry("a", "2020-02-01", "Control", conclusions=["Sprain resolved."])), "resolved")
        self.assertEqual(topics.event_of(entry("a", "2020-02-01", "Контроль", conclusions=["Выздоровление."])), "resolved")
        self.assertEqual(topics.event_of(entry("a", "2020-02-01", "Visit", medicines=[{"name": "Cetirizine"}])), "treatment")
        self.assertEqual(topics.event_of(entry("a", "2020-02-01", "Visit", conditions=["Hay fever"])), "finding")
        self.assertEqual(topics.event_of(entry("a", "2020-02-01", "ECG")), "exam")
        self.assertEqual(topics.event_of(entry("a", "2020-02-01", "ECG", event="finding")), "finding")

    def test_statuses_follow_dates_and_who_chose_them(self):
        entries = [entry("s1", "2020-01-17", "Right ankle sprain", medicines=[{"name": "Ibuprofen"}]),
                   entry("s2", "2020-02-16", "Ankle sprain control", conclusions=["Sprain resolved."]),
                   entry("h1", "2024-06-24", "Cardiology check"),
                   entry("a1", "2025-05-30", "Allergy consultation", medicines=[{"name": "Cetirizine"}]),
                   entry("k1", "2019-03-01", "Dermatology skin check"),
                   entry("g1", "2024-12-21", "Control gastroscopy")]
        follow = [due("g1", "Control gastroscopy in 12 months.", "2025-12-21", "2024-12-21")]
        status = lambda built: {t["id"]: (t["status"], t["status_by"]) for t in built["topics"]}
        built = status(topics.build(entries, follow, None, TODAY))
        self.assertEqual(built, {"joints": ("past", "rules"), "heart": ("calm", "rules"), "allergy": ("watch", "rules"),
                                 "skin": ("past", "rules"), "stomach": ("open", "rules")})
        chosen = status(topics.build(entries, follow, None, TODAY, chosen={"heart": "watch"}, agent={"heart": {"status": "open"}, "skin": {"status": "calm"}}))
        self.assertEqual((chosen["heart"], chosen["skin"]), (("watch", "person"), ("calm", "agent")))

    def test_the_year_strip_has_a_bar_per_year_and_marks_the_year_a_topic_ended(self):
        entries = [entry("s1", "2020-01-17", "Right ankle sprain", medicines=[{"name": "Ibuprofen"}]),
                   entry("s2", "2021-02-16", "Ankle sprain control", conclusions=["Sprain resolved."]),
                   entry("l1", "2022-05-01", "Lipid clinic visit")]
        lab = {"results": [{"id": "r1", "date": "2023-04-01", "group": "lipids", "status": "high", "series": "ldl"},
                           {"id": "r2", "date": "2024-04-01", "group": "lipids", "status": "in", "series": "ldl"}], "days": []}
        built = {t["id"]: t for t in topics.build(entries, [], lab, TODAY)["topics"]}
        joints = built["joints"]["strip"]
        self.assertEqual([s["year"] for s in joints], list(range(2020, 2027)))
        self.assertEqual([s["kind"] for s in joints[:3]], ["treatment", "resolved", None])
        lipids = {s["year"]: s for s in built["lipids"]["strip"]}
        self.assertEqual((lipids[2022]["kind"], lipids[2023]["kind"], lipids[2024]["kind"]), ("exam", "lab_out", "lab_in"))
        self.assertEqual((built["lipids"]["last_lab"], built["lipids"]["last_exam"], built["lipids"]["since"]), ("2024-04-01", "2022-05-01", "2022"))

    def test_cards_without_a_model_come_from_the_dates_and_the_labs(self):
        entries = [entry("d1", "2025-08-18", "Dermatology skin check"), entry("h1", "2024-06-24", "Cardiology check"),
                   entry("g1", "2024-12-21", "Control gastroscopy"), entry("u1", "2026-08-15", "Abdominal ultrasound"),
                   entry("b1", "2021-01-21", "Acute bronchitis"), entry("b2", "2021-02-15", "Bronchitis follow-up")]
        follow = [due("d1", "Next skin check in 18 months.", "2027-02-18", "2025-08-18"),
                  due("h1", "Repeat ECG in 30 months.", "2026-12-24", "2024-06-24"),
                  due("g1", "Control gastroscopy in 12 months.", "2025-12-21", "2024-12-21"),
                  due("u1", "Follow-up ultrasound in 12 months.", "2027-08-15", "2026-08-15"),   # too far ahead for a card
                  due("b1", "Return if not better in 2 weeks.", "2021-02-04", "2021-01-21")]       # a later entry answered it
        days = [{"date": "2026-11-16", "topics": {"primary": [{"system": "lipids", "state": "further", "items": [{"id": "r9", "series": "ldl"}]}], "secondary": []}}]
        results = [{"id": "r9", "date": "2026-11-16", "group": "lipids", "status": "high", "series": "ldl"},
                   {"id": "r1", "date": "2025-10-01", "group": "vitamins", "status": "low", "series": "vitamin_d", "name": "Vitamin D"}]
        cards = topics.actions(entries, follow, {"results": results, "days": days}, TODAY)
        self.assertEqual([(c["kind"], c["topic"], c["key"]) for c in cards],
                         [("missing", "stomach", "missing"), ("book", "skin", "book"), ("recheck", "heart", "recheck"),
                          ("recheck", "vitamins", "staleLab"), ("ask", "lipids", "ask")])
        self.assertEqual(cards[0]["refs"], ["entry:g1"])
        self.assertEqual(cards[-1]["lab"], "r9")


class HistoryTests(unittest.TestCase):
    def test_a_change_is_the_last_value_less_the_first_and_medians_need_enough_days(self):
        card = history.kpi("weight", {"v": 72.94, "year": 2017}, {"v": 86.04, "date": "2026-12-01"}, [], "kg")
        self.assertEqual((card["first"]["v"], card["last"]["v"], card["delta"]), (72.94, 86.04, 13.1))
        rows = [{"day": f"2025-0{m}-1{d}", "value": 80 + m + d} for m in (1, 2) for d in (1, 2, 3)] + [{"day": "2026-01-01", "value": 90}]
        self.assertEqual(history.monthly(rows), [{"month": "2025-01", "v": 83, "n": 3}, {"month": "2025-02", "v": 84, "n": 3}, {"month": "2026-01", "v": 90, "n": 1}])
        self.assertEqual(history.yearly(rows), [{"year": 2025, "v": 83.5, "n": 6}])

    def test_the_overview_years_lanes_and_cards_come_from_the_demo(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Config(folder)
            config.data.update(timezone="Europe/Berlin", language="en")
            store = Store(config.data_dir / "demo.sqlite3")
            from mealth import demo, demo_history
            store.add(demo.rows(config.tz, today=TODAY) + demo_history.rows(config.tz, today=TODAY))
            demo_labs_fill(config, today=TODAY)
            demo_medical_fill(config, store, today=TODAY)
            built = history.build(store, config, demo=True, today=TODAY)
            record = medical.summary(config, demo=True, today=TODAY)
            self.assertEqual(built["first_year"], 2019)
            self.assertEqual([lane["topic"] for lane in built["lanes"]], [t["id"] for t in record["topics"]])
            lanes = {lane["topic"]: lane for lane in built["lanes"]}
            self.assertEqual([e["kind"] for e in lanes["joints"]["events"]], ["treatment", "resolved"])
            self.assertTrue(any(lab["out"] for lab in lanes["lipids"]["labs"]) and not lanes["joints"]["labs"])
            kpis = {k["key"]: k for k in built["kpis"]}
            self.assertEqual(set(kpis), {"weight", "body_fat", "ldl", "alt", "vitamin_d", "lowest_hr_night"})
            self.assertEqual(kpis["weight"]["first"]["year"], 2019)
            self.assertAlmostEqual(kpis["ldl"]["delta"], kpis["ldl"]["last"]["v"] - kpis["ldl"]["first"]["v"], places=2)
            ldl = next(lab for lab in built["labs"] if lab["key"] == "ldl")
            self.assertEqual((ldl["count"], ldl["outside"], ldl["since"]), (7, sum(p["out"] for p in ldl["points"]), 2020))
            self.assertEqual({d["key"] for d in built["devices"]}, {"pulse", "hrv", "sleep", "steps"})
            years = {y["year"]: y for y in built["years"]}
            self.assertEqual(sum(y["entries"] for y in built["years"]), built["counts"]["entries"])
            self.assertEqual([e["title"] for e in years[2020]["events"]], ["Right ankle sprain", "Ankle sprain control"])

    def test_with_nothing_there_is_no_history(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Config(folder)
            config.data.update(timezone="Europe/Berlin", language="en")
            built = history.build(None, config, today=TODAY)
            self.assertEqual((built["kpis"], built["lanes"], built["years"], built["counts"]["entries"]), ([], [], [], 0))


class DemoTests(unittest.TestCase):
    def test_the_demo_fills_every_block_and_its_overview_passes_the_checks(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Config(folder)
            for code in ("en", "ru", "es"):
                config.data.update(timezone="Europe/Berlin", language=code)
                store = Store(config.data_dir / "demo.sqlite3")
                demo_labs_fill(config)
                self.assertEqual(demo_medical_fill(config, store), 13)
                data = medical.summary(config, demo=True)
                self.assertEqual((len(data["entries"]), len(data["queue"])), (12, 1))
                # every status and every kind of card has something to show
                self.assertEqual({t["status"] for t in data["topics"]}, set(topics.STATUSES))
                self.assertEqual({c["kind"] for c in data["actions"]}, set(topics.KINDS))
                self.assertGreaterEqual(len(data["topics"]), 8)
                self.assertTrue(any(c.get("lab") in data["labs_mini"] for c in data["actions"]))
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
