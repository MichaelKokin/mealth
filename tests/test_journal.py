"""«Журнал дня» and the food field: one tap per habit, kept days only, habits next to the next morning's score, and the
day's food total typed or pasted on the page. All data here is synthetic."""
import json
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import _path  # noqa: F401

from mealth import demo, food_log, insights, journal

BERLIN = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 12, 8, 18, 0, tzinfo=timezone.utc)
TODAY = "2026-12-08"


def back(days, today=TODAY):
    return (date.fromisoformat(today) - timedelta(days=days)).isoformat()


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "data" / "journal.json"

    def tearDown(self):
        self.folder.cleanup()

    def mark(self, *args, **kwargs):
        return journal.mark(self.path, BERLIN, *args, now=NOW, **kwargs)

    def test_a_tap_sets_and_clears_one_habit_and_an_empty_day_is_dropped(self):
        self.assertEqual(self.mark(TODAY, "alcohol"), {"day": TODAY, "marks": ["alcohol"], "none": False})
        self.assertEqual(self.mark(TODAY, "nap")["marks"], ["alcohol", "nap"])
        self.assertEqual(self.mark(TODAY, "alcohol", False)["marks"], ["nap"])
        self.mark(TODAY, "nap", False)
        self.assertEqual(journal.journal(self.path), {})  # nothing marked: the day is unknown again
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.path.with_suffix(".lock").stat().st_mode & 0o777, 0o600)
        self.assertEqual([p.name for p in self.path.parent.iterdir() if p.name.startswith(".journal-")], [])

    def test_none_of_these_keeps_the_day_and_a_habit_replaces_it(self):
        self.assertEqual(self.mark(back(1), none=True)["none"], True)
        self.assertIs(journal.marked(journal.journal(self.path), back(1), "alcohol"), False)
        self.assertIsNone(journal.marked(journal.journal(self.path), back(2), "alcohol"))
        self.assertEqual(self.mark(back(1), "sauna"), {"day": back(1), "marks": ["sauna"], "none": False})
        self.mark(back(1), none=False)
        self.assertEqual(journal.journal(self.path), {})

    def test_the_window_is_today_and_two_weeks_back_in_the_persons_time_zone(self):
        late = datetime(2026, 12, 8, 23, 30, tzinfo=timezone.utc)  # already 9 December in Berlin
        self.assertEqual(journal.mark(self.path, BERLIN, "2026-12-09", "nap", now=late)["day"], "2026-12-09")
        self.assertEqual(self.mark(back(14), "nap")["day"], back(14))
        for args, kwargs in [(("2026-12-09", "alcohol"), {}), ((back(15), "alcohol"), {}), ((TODAY, "coffee"), {}),
                             ((TODAY, "alcohol", 1), {}), ((TODAY,), {"none": 1}), ((20261208, "alcohol"), {}),
                             ((TODAY, ["alcohol"]), {}), (("08.12.2026", "alcohol"), {})]:
            with self.assertRaises(ValueError, msg=repr(args)):
                self.mark(*args, **kwargs)

    def test_summary_lists_habits_in_order_and_only_kept_days(self):
        self.mark(back(1), "stress")
        self.mark(back(1), "alcohol")
        self.path.write_text(json.dumps({"days": {**json.loads(self.path.read_text())["days"], back(3): {"marks": []}}}))
        result = journal.summary(self.path, date.fromisoformat(TODAY))
        self.assertEqual(result["days"], {back(1): {"marks": ["alcohol", "stress"], "none": False}})
        self.assertEqual(result["habits"], list(journal.HABITS))
        self.assertEqual((result["today"], result["back_days"], result["kind"]), (TODAY, 14, "reported"))
        self.path.write_text("not json")
        self.assertEqual(journal.summary(self.path, date.fromisoformat(TODAY))["days"], {})


class HabitInfluenceTests(unittest.TestCase):
    def test_a_habit_goes_with_the_next_morning_and_unkept_days_stay_out(self):
        score = {back(i): 40 if i % 2 else 70 for i in range(0, 40)}
        # Evenings with alcohol come before the odd mornings; evenings 31 days back and earlier were never kept.
        days = {back(i + 1): {"marks": ["alcohol"] if i % 2 else [], "none": not i % 2} for i in range(0, 30)}
        result = insights.influences({"score": score}, {}, TODAY, journal_days=days)
        habits = [f for f in result["factors"] if f["key"] == "habit"]
        self.assertEqual([f["rule"] for f in habits], [{"habit": "alcohol"}])  # never-marked habits are left out
        alcohol = habits[0]
        self.assertEqual((alcohol["with"]["days"], alcohol["without"]["days"]), (15, 15))
        self.assertEqual((alcohol["with"]["mean"], alcohol["without"]["mean"], alcohol["verdict"]), (40, 70, "lower"))
        self.assertIs(alcohol["today"], False)  # this morning (70) follows a day marked «none of these»
        self.assertEqual(result["journal_days"], 30)

    def test_today_says_whether_this_morning_follows_the_factor(self):
        score = {back(i): 50 for i in range(0, 30)}
        days = {back(1): {"marks": ["late_meal"]}}
        result = insights.influences({"score": score}, {}, TODAY, journal_days=days)
        self.assertIs([f for f in result["factors"] if f["key"] == "habit"][0]["today"], True)
        days[back(2)] = {"marks": ["late_meal"]}
        result = insights.influences({"score": {back(i + 1): 50 for i in range(30)}}, {}, TODAY, journal_days=days)
        self.assertEqual([f["today"] for f in result["factors"]], [None])  # no score this morning yet: unknown

    def test_no_journal_adds_no_habit_rows(self):
        result = insights.influences({"score": {TODAY: 50, back(1): 60}}, {}, TODAY)
        self.assertFalse([f for f in result["factors"] if f["key"] == "habit"])
        self.assertEqual(result["journal_days"], 0)

    def test_the_demo_journal_is_made_up_and_has_unknown_days(self):
        rows = demo.rows(BERLIN, today=date.fromisoformat(TODAY))
        days = demo.journal(rows, date.fromisoformat(TODAY))
        self.assertIn(back(1), days)
        self.assertLess(len(days), 75)  # some days were never kept
        self.assertTrue(all(journal.kept(entry) for entry in days.values()))
        self.assertTrue(set().union(*(entry["marks"] for entry in days.values())) <= set(journal.HABITS))


class FoodFieldTests(unittest.TestCase):
    LINE = "ДНЕВНИК 05.12.2026: съедено 711 ккал, ориентир 1900 ккал, белок 45 г, жиры 20 г, клетчатка 7 г"

    def test_a_diary_line_names_its_own_day_and_carries_every_total(self):
        self.assertEqual(food_log.parse(self.LINE, TODAY),
                         [("2026-12-05", {"kcal": 711, "target": 1900, "protein": 45, "fat": 20, "fiber": 7})])

    def test_several_lines_in_a_pasted_answer_and_the_later_line_for_a_day_wins(self):
        text = ("Итог за сегодня:\n" + self.LINE + "\nДНЕВНИК 06.12.2026: съедено 1 205 ккал\n"
                "дневник 05.12.2026: съедено 900 ккал, ориентир 1900 ккал\nХорошего вечера!")
        self.assertEqual(food_log.parse(text, TODAY), [("2026-12-05", {"kcal": 900, "target": 1900}),
                                                       ("2026-12-06", {"kcal": 1205})])

    def test_english_lines_and_iso_dates(self):
        self.assertEqual(food_log.parse("DIARY 2026-12-05: eaten 1,950 kcal, target 2000 kcal, protein 80 g, fibre 20 g", TODAY),
                         [("2026-12-05", {"kcal": 1950, "target": 2000, "protein": 80, "fiber": 20})])

    def test_a_bare_number_is_the_chosen_days_calories(self):
        for text, kcal in [("1900", 1900), (" 1 900 ккал ", 1900), ("1,900", 1900), ("≈2100 kcal", 2100), ("1850,5", 1850.5)]:
            self.assertEqual(food_log.parse(text, back(1)), [(back(1), {"kcal": kcal})], text)

    def test_what_cannot_be_used_says_why(self):
        for text, reason in [("", "empty"), ("   ", "empty"), ("съел много", "unknown"), ("1900 и 200", "unknown"),
                             ("ДНЕВНИК 05.12.2026: ориентир 1900 ккал", "no_kcal"),
                             ("ДНЕВНИК 31.02.2026: съедено 500 ккал", "date")]:
            with self.assertRaises(food_log.LineError, msg=text) as caught:
                food_log.parse(text, TODAY)
            self.assertEqual(caught.exception.reason, reason)

    def test_page_rows_are_the_rows_of_food_add(self):
        rows = food_log.from_page(self.LINE, TODAY, BERLIN, "Diary on the MEALTH page", now=NOW)
        same = food_log.entries("2026-12-05", {"kcal": 711, "target": 1900, "protein": 45, "fat": 20, "fiber": 7},
                                "Diary on the MEALTH page", BERLIN, now=NOW)
        self.assertEqual(rows, same)
        self.assertEqual({(row["kind"], row["via"], row["note"]) for row in rows}, {("reported", "food diary", "final")})
        today = food_log.from_page("1240", TODAY, BERLIN, "Diary on the MEALTH page", now=NOW)
        self.assertEqual([(row["metric"], row["value"], row["note"]) for row in today], [("eaten_kcal", 1240, "day not over")])

    def test_the_page_writes_only_the_last_two_weeks_and_plausible_totals(self):
        for text, day, reason in [("1900", "2026-12-09", "window"), ("1900", back(15), "window"), ("1900", None, "window"),
                                  ("1900", "yesterday", "window"), ("ДНЕВНИК 01.11.2026: съедено 1700 ккал", TODAY, "window"),
                                  ("20000", TODAY, "limit"), ("ДНЕВНИК 07.12.2026: съедено 900 ккал, белок 1500 г", TODAY, "limit")]:
            with self.assertRaises(food_log.LineError, msg=text) as caught:
                food_log.from_page(text, day, BERLIN, "page", now=NOW)
            self.assertEqual(caught.exception.reason, reason, text)


if __name__ == "__main__":
    unittest.main()
