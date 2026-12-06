"""Food diary and the energy balance: eaten from the diary, spent from the scale, device days only give the shape."""
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import _path  # noqa: F401

from mealth import energy, food_log
from mealth.config import Config
from mealth.store import Store

BERLIN = ZoneInfo("Europe/Berlin")


def days(start, count):
    first = date.fromisoformat(start)
    return [(first + timedelta(days=n)).isoformat() for n in range(count)]


class FormulaTests(unittest.TestCase):
    def test_spending_is_food_minus_what_the_body_lost_by_the_forbes_rule(self):
        span = days("2026-01-01", 22)
        eaten = {day: {"kcal": 2000, "final": True} for day in span[:21]}
        weights = {day: 90 - n * 0.5 / 7 for n, day in enumerate(span)}
        fat = {day: 30 for day in span}
        result = energy.formula(eaten, weights, fat, span[20])
        fat_mass = sum(weights[d] * 0.3 for d in span) / len(span)
        share = fat_mass / (fat_mass + 10.4)
        per_kg = share * 9440 + (1 - share) * 1816
        self.assertTrue(result["ready"])
        self.assertEqual(result["kcal"], round(2000 + 0.5 / 7 * per_kg))
        self.assertEqual((result["kg_per_week"], result["range"], result["food_days"], result["weigh_days"]),
                         (-0.5, 0, 21, 22))
        self.assertTrue(result["settled"])
        self.assertEqual(result["eaten"] - result["stores"], result["kcal"])

    def test_noisy_weight_gives_a_range_and_a_short_diary_is_not_settled(self):
        span = days("2026-01-01", 11)
        eaten = {day: {"kcal": 2000, "final": True} for day in span[:10]}
        weights = dict(zip(span, (70.2, 70.9, 70.5, 70.9, 70.6, 70.0, 70.6, 70.1, 70.5, 70.2, 70.3)))
        result = energy.formula(eaten, weights, {day: 29 for day in span}, span[9])
        self.assertTrue(result["ready"])
        self.assertGreater(result["range"], 300)
        self.assertEqual((result["low"] < result["kcal"] < result["high"], result["settled"]), (True, False))

    def test_without_enough_complete_days_or_body_fat_there_is_no_formula(self):
        span = days("2026-01-01", 10)
        weights = {day: 86 for day in span}
        partial = {day: {"kcal": 2000, "final": False} for day in span}
        self.assertFalse(energy.formula(partial, weights, {d: 29 for d in span}, span[-1])["ready"])
        whole = {day: {"kcal": 2000, "final": True} for day in span}
        self.assertFalse(energy.formula(whole, weights, {}, span[-1])["fat"])
        self.assertFalse(energy.formula(whole, dict(list(weights.items())[:4]), {d: 29 for d in span}, span[-1])["ready"])


class DayTests(unittest.TestCase):
    def test_device_days_are_scaled_to_the_formula(self):
        spent = {"ready": True, "until": "2026-01-03", "kcal": 2500, "from": "2026-01-02", "to": "2026-01-04"}
        rows = energy.energy_days({"2026-01-02": 2000, "2026-01-03": 3000},
                                  {"2026-01-02": {"kcal": 2000, "final": True}, "2026-01-03": {"kcal": 2600, "final": True}},
                                  [spent])
        self.assertEqual(spent["device"], 2500)
        self.assertEqual(rows["2026-01-02"], {"eaten": 2000, "food_final": True, "device": 2000, "burned": 2000, "balance": 0})
        self.assertEqual(rows["2026-01-03"]["balance"], -400)

    def test_days_before_the_diary_keep_only_the_device_number(self):
        span = days("2026-01-01", 60)
        device = {day: 2000 for day in span}
        eaten = {day: {"kcal": 2000, "final": True} for day in span[10:]}
        early = {"ready": True, "until": span[30], "kcal": 2400, "from": span[10], "to": span[31]}
        late = {"ready": True, "until": span[59], "kcal": 2600, "from": span[32], "to": span[59]}
        rows = energy.energy_days(device, eaten, [late, early])
        self.assertEqual(rows[span[5]], {"device": 2000})
        self.assertEqual(rows[span[17]]["burned"], 2400)
        self.assertEqual(rows[span[46]]["burned"], 2600)


class FoodLogTests(unittest.TestCase):
    def test_a_day_becomes_final_only_after_it_ended_or_when_said(self):
        evening = datetime(2026, 12, 5, 20, 0, tzinfo=BERLIN)
        rows = food_log.entries("2026-12-05", {"kcal": 1800, "protein": 110}, "ChatGPT · food diary", BERLIN, now=evening)
        self.assertEqual({r["note"] for r in rows}, {"day not over"})
        self.assertEqual({(r["metric"], r["kind"], r["source"]) for r in rows},
                         {("eaten_kcal", "reported", "ChatGPT · food diary"), ("protein_g", "reported", "ChatGPT · food diary")})
        morning = datetime(2026, 12, 6, 8, 0, tzinfo=BERLIN)
        again = food_log.entries("2026-12-05", {"kcal": 1800}, "ChatGPT · food diary", BERLIN,
                                 reported_at=evening.isoformat(), now=morning)
        self.assertEqual(again[0]["note"], "final")
        said = food_log.entries("2026-12-05", {"kcal": 1800}, "Notebook", BERLIN, final=True, now=evening)
        self.assertEqual(said[0]["note"], "final")

    def test_impossible_entries_are_refused(self):
        now = datetime(2026, 12, 5, 20, 0, tzinfo=BERLIN)
        for day, values, stated in (("2026-12-06", {"kcal": 100}, None), ("2026-12-05", {"kcal": 99999}, None),
                                    ("2026-12-05", {"protein": 10, "kcal": None}, None),
                                    ("2026-12-05", {"kcal": 100}, "2026-12-07T10:00:00+01:00")):
            with self.subTest(day=day, values=values):
                with self.assertRaises(ValueError):
                    food_log.entries(day, values, "Notebook", BERLIN, reported_at=stated, now=now)


class SummaryTests(unittest.TestCase):
    def test_summary_names_the_diary_scale_and_device_it_used(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Config(folder)
            config.data["timezone"] = "Europe/Berlin"
            store = Store(config.store_path)
            span = days("2026-10-01", 30)
            rows = []
            for n, day in enumerate(span):
                stated = datetime.fromisoformat(day + "T21:00:00+01:00")
                rows += food_log.entries(day, {"kcal": 2100}, "ChatGPT · food diary", BERLIN,
                                         reported_at=stated.isoformat(), now=datetime(2026, 11, 2, tzinfo=timezone.utc))
                for metric, value, unit in (("weight", 85 - n * 0.05, "kg"), ("body_fat", 24, "%")):
                    rows.append({"metric": metric, "value": value, "unit": unit, "day": day, "time": day + "T07:30:00+01:00",
                                 "source": "Renpho", "via": "Apple Health export 2026-11-02"})
                rows.append({"metric": "total_kcal", "value": 2300, "unit": "kcal", "day": day, "source": "Oura",
                             "via": "Oura API v2"})
            store.add(rows, today=date(2026, 11, 2))
            result = energy.summary(store, config)
            self.assertTrue(result["formula"]["ready"])
            self.assertEqual(result["sources"], {"food": ["ChatGPT · food diary"], "scale": "Renpho", "device": "Oura"})
            self.assertIn("balance", result["days"][span[-1]])


if __name__ == "__main__":
    unittest.main()
