"""«Заряд», «Что сегодня отличается», «С чем связано восстановление»: what goes into each number, which source gives
what, and when a readout stays silent. All data here is synthetic."""
import math
import tempfile
import unittest
from datetime import date, timedelta
from statistics import mean, variance
from zoneinfo import ZoneInfo

import _path  # noqa: F401

from mealth import demo, insights
from mealth.config import Config
from mealth.sources import oura, whoop
from mealth.store import Store

TODAY = "2026-12-06"
WHOOP_BANDS = insights.PROFILES["recovery_score"]["bands"]
BERLIN = ZoneInfo("Europe/Berlin")


def back(days, today=TODAY):
    return (date.fromisoformat(today) - timedelta(days=days)).isoformat()


def history(count, value, today=TODAY):
    """`count` days before today, value(i) for the day i + 1 days back."""
    return {back(i + 1, today): value(i) if callable(value) else value for i in range(count)}


class ChargeTests(unittest.TestCase):
    def test_morning_charge_stays_as_measured_and_load_is_ranked_among_comparable_days(self):
        loads = [8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19]
        series = {"score": {**history(12, 80), **{back(i + 20): 20 for i in range(5)}, TODAY: 75},
                  "load": {**history(12, lambda i: loads[i]), **{back(i + 20): 2 for i in range(5)}, TODAY: 10.5}}
        result = insights.charge(series, TODAY, WHOOP_BANDS, 21, 1)
        self.assertEqual(result["typical"], {key: round(insights.quantile(loads, share), 1)
                                             for key, share in (("low", .25), ("mid", .5), ("high", .75))})
        self.assertEqual((insights.quantile(loads, .25), insights.quantile(loads, .5)), (10.75, 13.5))
        self.assertEqual((result["morning"], result["zone"], result["matched"], result["days"]), (75, "green", True, 12))
        self.assertEqual((result["passed"], result["scale"]), (3, 21))
        self.assertEqual((result["since"], result["until"]), (back(12), back(1)))
        # Nothing is subtracted from the morning score.
        self.assertFalse({"left", "remaining", "reserve"} & set(result))

    def test_too_few_days_in_the_zone_fall_back_to_all_days(self):
        series = {"score": {**history(6, 80), **{back(i + 7): 40 for i in range(6)}, TODAY: 90},
                  "load": {**history(12, 10), TODAY: 25}}
        result = insights.charge(series, TODAY, WHOOP_BANDS, 21)
        self.assertFalse(result["matched"])
        self.assertEqual((result["days"], result["passed"]), (12, 12))

    def test_only_finished_days_are_history_and_zero_load_is_fine(self):
        series = {"score": {**history(12, 70), TODAY: 70}, "load": {**history(12, 0), TODAY: 0}}
        result = insights.charge(series, TODAY, WHOOP_BANDS, 21)
        self.assertEqual((result["typical"], result["passed"]), ({"low": 0, "mid": 0, "high": 0}, 0))
        # Today's own load is never part of the history it is compared with.
        alone = insights.charge({"score": {**history(12, 70), TODAY: 70}, "load": {TODAY: 15}}, TODAY, WHOOP_BANDS, 21)
        self.assertIsNone(alone["typical"])

    def test_no_charge_before_the_morning_is_scored_and_no_typical_day_without_ten_days(self):
        self.assertEqual(insights.charge({"score": history(30, 70)}, TODAY), {"ready": False, "day": TODAY})
        result = insights.charge({"score": {**history(9, 70), TODAY: 70}, "load": history(9, 10)}, TODAY, WHOOP_BANDS)
        self.assertTrue(result["ready"])
        self.assertIsNone(result["typical"])
        self.assertNotIn("passed", result)

    def test_without_vendor_bands_every_day_is_comparable(self):
        series = {"score": {**history(6, 90), **{back(i + 7): 30 for i in range(6)}, TODAY: 88},
                  "load": {**history(12, lambda i: 400 + 10 * i), TODAY: 455.4}}
        result = insights.charge(series, TODAY, None, None, 0)
        self.assertEqual((result["zone"], result["matched"], result["days"]), (None, False, 12))
        # Active calories: whole numbers, and a scale rounded up from the largest day, as there is no fixed maximum.
        self.assertEqual((result["load"], result["typical"]["mid"], result["scale"]), (455, 455, 600))
        self.assertIsInstance(result["typical"]["low"], int)


class WhyTests(unittest.TestCase):
    def series(self):
        return {"score": {**history(28, lambda i: 50 + i), TODAY: 40},
                "hrv": {**history(28, lambda i: 60 + i % 5), TODAY: 41},
                "resting": {**history(28, lambda i: 55 + i % 3), TODAY: 56},
                "sleep": {**history(28, 450), TODAY: 330}, "sleep_need": {**history(28, 480), TODAY: 480},
                "bedtime": {**history(28, 23.5), TODAY: 23.6},
                "load": history(29, 10), "workouts": {back(40): 1},
                "training_before": {**history(28, lambda i: 18 if i % 2 else None), TODAY: 21.5}}

    def test_unusual_inputs_are_ranked_against_the_four_weeks_before(self):
        result = insights.why_today(self.series(), TODAY)
        self.assertEqual((result["score"], result["side"], result["count"], result["of"]), (40, "lower", 28, 28))
        self.assertEqual(result["median"], 64)
        self.assertEqual([factor["key"] for factor in result["factors"]], ["hrv", "sleep_gap", "bedtime"])
        self.assertEqual(result["unusual"], 4)
        gap = result["factors"][1]
        self.assertEqual((gap["value"], gap["sleep"], gap["need"], gap["side"], gap["count"]), (-150, 330, 480, "lower", 28))
        # The usual resting pulse and yesterday's ordinary load were compared and are not unusual.
        self.assertEqual(result["compared"], ["hrv", "resting", "sleep_gap", "load_before", "bedtime", "late_workout"])

    def test_without_a_sleep_need_the_sleep_itself_is_compared(self):
        series = self.series()
        del series["sleep_need"]
        result = insights.why_today(series, TODAY)
        self.assertIn("sleep", result["compared"])
        self.assertNotIn("sleep_gap", result["compared"])
        sleep = next(factor for factor in result["factors"] if factor["key"] == "sleep")
        self.assertEqual((sleep["value"], sleep["side"]), (330, "lower"))

    def test_late_training_is_ranked_by_how_often_it_ends_at_eight_or_later(self):
        series = self.series()
        series.update(hrv={**history(28, 50), TODAY: 50}, sleep={**history(28, 450), TODAY: 450},
                      bedtime={**history(28, 23.5), TODAY: 23.5}, training_before={back(3): 22.0, TODAY: 21.5})
        result = insights.why_today(series, TODAY)
        self.assertEqual([factor["key"] for factor in result["factors"]], ["late_workout"])
        late = result["factors"][0]
        self.assertEqual((late["value"], late["count"], late["of"], late["day"]), (21.5, 27, 28, back(1)))

    def test_missing_inputs_are_not_called_usual(self):
        result = insights.why_today({"score": {**history(20, 60), TODAY: 30}}, TODAY)
        self.assertEqual((result["factors"], result["compared"]), ([], []))
        thin = insights.why_today({"score": {**history(20, 60), TODAY: 30}, "hrv": {**history(5, 50), TODAY: 20}}, TODAY)
        self.assertEqual(thin["compared"], [])

    def test_rank_names_the_side_of_the_value_itself(self):
        self.assertEqual(insights.rank(5, [1, 2, 3, 9]), ("higher", 3))
        self.assertEqual(insights.rank(2, [1, 5, 6, 7]), ("lower", 3))
        self.assertEqual(insights.rank(4, [4, 4]), ("lower", 0))

    def test_silent_without_two_weeks_to_compare(self):
        result = insights.why_today({"score": {**history(13, 60), TODAY: 30}}, TODAY)
        self.assertEqual(result, {"ready": False, "day": TODAY, "days": 13, "need_days": 14})


class InfluenceTests(unittest.TestCase):
    def test_welch_interval_and_verdict_come_from_exact_numbers(self):
        a, b = [40, 45, 50, 42, 48, 41, 47, 44, 46, 43], [60, 65, 58, 62, 61, 66, 59, 63, 64, 57, 60, 62]
        result = insights.compare(a, b)
        va, vb = variance(a) / len(a), variance(b) / len(b)
        df = (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1))
        half = insights.T95[math.floor(df)] * math.sqrt(va + vb)
        shown = round(round(mean(a), 1) - round(mean(b), 1), 1)
        self.assertEqual((result["diff"], result["low"], result["high"], result["verdict"], result["digits"]),
                         (shown, round(shown - round(half, 1), 1), round(shown + round(half, 1), 1), "lower", 1))
        self.assertEqual((result["with"], result["without"]), ({"days": 10, "mean": 44.6}, {"days": 12, "mean": 61.4}))
        self.assertEqual(insights.compare(a[:9], b)["verdict"], "few")
        self.assertEqual(insights.compare(a + b, b + a)["verdict"], "unclear")

    def test_rounding_never_moves_a_bound_across_zero(self):
        # Exact intervals ≈ [−0.045; 2.445] and [0.131; 1.669]: whole numbers would flip both verdicts.
        unclear = insights.compare([60] * 5 + [63] * 5, [60] * 9 + [63])
        self.assertEqual((unclear["verdict"], unclear["low"] <= 0 <= unclear["high"]), ("unclear", True))
        higher = insights.compare([60] * 5 + [62] * 5, [60] * 9 + [61])
        self.assertEqual((higher["verdict"], higher["low"] > 0), ("higher", True))
        self.assertEqual((higher["with"]["mean"], higher["without"]["mean"], higher["diff"]), (61.0, 60.1, 0.9))

    def test_more_decimals_only_when_one_decimal_would_cross_zero(self):
        # The exact lower bound is about +0.02: at one decimal it would read 0.0 and look like «unclear».
        result = insights.compare([61.0, 61.1, 60.9, 61.05, 60.95] * 2, [60.9, 60.8, 61.0, 60.85, 60.95] * 2)
        self.assertEqual(result["verdict"], "higher")
        self.assertGreater(result["low"], 0)
        self.assertGreater(result["digits"], 1)

    def test_no_spread_inside_the_groups_shows_the_plain_difference(self):
        result = insights.compare([50] * 10, [60] * 10)
        self.assertEqual((result["verdict"], result["diff"], result["low"], result["high"], result["spread"]),
                         ("lower", -10.0, -10.0, -10.0, False))

    def test_t_quantile_is_close_beyond_the_table(self):
        self.assertEqual((insights.t95(30), insights.t95(29.5), insights.t95(0.4)), (2.042, 2.045, 12.706))
        for df, exact in ((31, 2.0395), (40, 2.0211), (60, 2.0003), (120, 1.9799), (1000, 1.9623)):
            self.assertAlmostEqual(insights.t95(df), exact, delta=0.0005)

    def test_groups_follow_the_night_and_day_before_each_morning(self):
        days = 60
        short = {i for i in range(days) if i % 3 == 0}
        series = {"score": history(days, lambda i: 40 + i % 4 if i in short else 70 + i % 5),
                  "sleep": history(days, lambda i: 360 if i in short else 470), "sleep_need": history(days, 480),
                  "load": history(days + 1, lambda i: 10 + i % 7), "bedtime": history(days, 23.5),
                  "workouts": {back(days + 5): 1}, "training_before": history(days, lambda i: 21 if i % 2 else 9)}
        food = {"basis": "target",
                "days": {back(i + 1): {"eaten": 2500, "target": 2000, "food_final": True} for i in range(5)}}
        result = insights.influences(series, food, TODAY)
        by_key = {factor["key"]: factor for factor in result["factors"]}
        self.assertEqual((result["days"], result["since"], result["until"]), (days, back(days), back(1)))
        self.assertEqual((by_key["short_sleep"]["with"]["days"], by_key["short_sleep"]["without"]["days"]), (20, 40))
        self.assertEqual(by_key["short_sleep"]["verdict"], "lower")
        self.assertEqual(by_key["short_sleep"]["rule"], {"minutes": 60, "basis": "need"})
        self.assertEqual((by_key["late_workout"]["with"]["days"], by_key["late_workout"]["without"]["days"]), (30, 30))
        self.assertEqual(by_key["late_bed"]["with"]["days"], 0)
        self.assertEqual(by_key["late_bed"]["verdict"], "few")
        self.assertEqual(by_key["ate_over"]["with"]["days"], 4)
        self.assertEqual(by_key["ate_over"]["verdict"], "few")
        self.assertEqual(result["skipped"], [])

    def test_without_a_sleep_need_short_sleep_is_an_hour_below_the_persons_own_median(self):
        series = {"score": history(40, lambda i: 50 if i % 4 == 0 else 70),
                  "sleep": history(40, lambda i: 330 if i % 4 == 0 else 450)}
        result = insights.influences(series, {}, TODAY)
        short = result["factors"][0]
        self.assertEqual((short["key"], short["rule"]), ("short_sleep", {"minutes": 60, "basis": "median", "usual": 450}))
        self.assertEqual((short["with"]["days"], short["verdict"]), (10, "lower"))
        # What the source cannot give is not tested and is named.
        self.assertEqual(result["skipped"], ["late_workout", "heavy_day", "late_bed", "ate_over"])

    def test_the_year_is_365_dates_with_today_and_empty_data_gives_no_factors(self):
        series = {"score": {back(364): 50, back(365): 50, TODAY: 60}}
        self.assertEqual(insights.influences(series, {}, TODAY)["since"], back(364))
        self.assertEqual(insights.influences({}, {}, TODAY), {"since": None, "until": None, "days": 0, "factors": [], "journal_days": 0})

    def test_training_is_unknown_before_workouts_are_recorded_or_without_the_night(self):
        series = {"score": history(5, 60), "bedtime": {back(1): 23, back(3): 23, back(4): 23},
                  "workouts": {back(3): 1}, "training_before": {back(1): 21}}
        rows = insights.mornings(series)
        self.assertEqual(rows[back(1)]["training"], 21)
        self.assertNotIn("training", rows[back(2)])  # no night recorded
        self.assertNotIn("training", rows[back(3)])  # the day before is earlier than the first workout
        self.assertNotIn("training", rows[back(4)])


class AdapterTests(unittest.TestCase):
    NEED = {"baseline_milli": 27_000_000, "need_from_sleep_debt_milli": 1_800_000,
            "need_from_recent_strain_milli": 600_000, "need_from_recent_nap_milli": -600_000}

    def whoop_raw(self):
        night = {"nap": False, "score_state": "SCORED", "score": {"sleep_needed": self.NEED}}
        return {
            "cycles": [
                {"id": 1, "start": "2026-12-04T23:00:00Z", "end": "2026-12-05T23:40:00Z", "score_state": "SCORED",
                 "score": {"strain": 12.3}},
                {"id": 2, "start": "2026-12-05T23:40:00Z", "score_state": "SCORED", "score": {"strain": 2.1}},
                {"id": 5, "start": "2026-12-06T23:20:00Z", "score_state": "SCORED", "score": {"strain": 0.4}}],
            "recovery": [{"cycle_id": cycle, "sleep_id": sleep, "score_state": "SCORED",
                          "score": {"recovery_score": value, "resting_heart_rate": 52, "hrv_rmssd_milli": 60.0}}
                         for cycle, sleep, value in ((4, "c", 60), (1, "a", 70), (2, "b", 55))],
            "sleep": [{**night, "id": "a", "cycle_id": 1, "start": "2026-12-04T23:00:00Z", "end": "2026-12-05T07:00:00Z"},
                      {**night, "id": "b", "cycle_id": 2, "start": "2026-12-05T23:40:00Z", "end": "2026-12-06T07:00:00Z"},
                      {**night, "id": "c", "cycle_id": 4, "start": "2026-12-03T23:45:00Z", "end": "2026-12-04T07:00:00Z"}],
            "workouts": [
                {"id": "run", "start": "2026-12-05T19:00:00Z", "end": "2026-12-05T20:10:00Z", "score_state": "SCORED",
                 "sport_name": "running", "score": {"strain": 12.1}},
                {"id": "walk", "start": "2026-12-05T21:00:00Z", "end": "2026-12-05T22:00:00Z", "score_state": "SCORED",
                 "score": {"strain": 5.0}},
                {"id": "late", "start": "2026-12-03T22:30:00Z", "end": "2026-12-03T23:30:00Z", "score_state": "SCORED",
                 "score": {"strain": 9.0}}]}

    def test_whoop_gives_sleep_need_bedtime_and_workouts_and_skips_a_running_cycle_without_its_night(self):
        rows = whoop.observations(self.whoop_raw(), BERLIN)
        by = {}
        for row in rows:
            by.setdefault(row["metric"], {})[row["day"]] = row["value"]
        self.assertEqual(by["sleep_need"]["2026-12-06"], 480)
        self.assertEqual(by["bedtime"], {"2026-12-05": 24.0, "2026-12-06": 24.67, "2026-12-04": 24.75})
        # Yesterday's closed cycle keeps its final strain; today's running cycle has its night and is today's
        # strain so far; the cycle whose night is still going is left out rather than stamped with a wrong day.
        self.assertEqual(by["strain"], {"2026-12-05": 12.3, "2026-12-06": 2.1})
        workouts = sorted((row["day"], row["value"], row.get("note")) for row in rows if row["metric"] == "workout_strain")
        self.assertEqual(workouts, [("2026-12-04", 9.0, "WHOOP workout"), ("2026-12-05", 5.0, "WHOOP workout"),
                                    ("2026-12-05", 12.1, "WHOOP workout: running")])
        onset = next(row for row in rows if row["metric"] == "bedtime" and row["day"] == "2026-12-06")
        self.assertEqual(onset["time"][:16], "2026-12-05T23:40")

    def test_oura_bedtime_is_the_local_clock_of_the_main_sleep(self):
        raw = {"sleep": [
            {"day": "2026-12-01", "type": "long_sleep", "total_sleep_duration": 25200,
             "bedtime_start": "2026-12-01T00:30:00+01:00", "bedtime_end": "2026-12-01T07:30:00+01:00"},
            {"day": "2026-12-02", "type": "long_sleep", "total_sleep_duration": 25200,
             "bedtime_start": "2026-12-01T22:15:00Z", "bedtime_end": "2026-12-02T06:30:00+01:00"}]}
        rows = {row["day"]: row for row in oura.observations(raw, ZoneInfo("Europe/Berlin")) if row["metric"] == "bedtime"}
        self.assertEqual((rows["2026-12-01"]["value"], rows["2026-12-02"]["value"]), (24.5, 23.25))
        self.assertEqual(rows["2026-12-01"]["unit"], "clock")


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.config = Config(self.folder.name)
        self.config.data["timezone"] = "Europe/Berlin"
        self.store = Store(self.config.store_path)

    def tearDown(self):
        self.folder.cleanup()

    def add(self, metric, values, source, unit="score", via=None):
        self.store.add([{"metric": metric, "value": value, "unit": unit, "day": day, "source": source,
                         "via": via or f"{source} API"} for day, value in values.items()])

    def test_training_is_bound_to_the_next_night_in_the_local_clock(self):
        self.store.add(whoop.observations(AdapterTests().whoop_raw(), BERLIN))
        found = insights.collect(self.store, self.config, TODAY)
        self.assertEqual(found["metric"], "recovery_score")
        # Berlin is UTC+1 in December: the run ends at 21:10 before the night to the 6th, the walk (strain 5) is not
        # training, and 00:30 on the 4th comes before the night that starts at 00:45 and ends that morning.
        self.assertEqual(found["series"]["training_before"], {"2026-12-06": 21.17, "2026-12-04": 24.5})
        self.assertEqual(found["inputs"]["training"], "workout_strain")

    def test_apple_health_alone_has_no_morning_score_so_the_cards_are_not_shown(self):
        self.add("sleep_minutes", history(30, 420), "Apple Watch", "min", "Apple Health")
        self.add("resting_hr", history(30, 55), "Apple Watch", "bpm", "Apple Health")
        self.assertEqual(insights.summary(self.store, self.config, TODAY),
                         {"available": False, "day": TODAY, "reason": "no_score"})

    def test_a_hidden_score_hides_the_cards(self):
        self.add("recovery_score", {**history(30, 60), TODAY: 70}, "WHOOP", "%")
        self.config.data["hide"] = ["recovery_score"]
        self.assertFalse(insights.summary(self.store, self.config, TODAY)["available"])

    def test_oura_gives_readiness_with_active_calories_and_says_late_training_is_skipped(self):
        self.add("readiness_score", {**history(40, lambda i: 70 + i % 9), TODAY: 82}, "Oura")
        self.add("active_kcal", {**history(40, lambda i: 300 + 15 * (i % 11)), TODAY: 120}, "Oura", "kcal")
        self.add("hrv_night", {**history(40, 45), TODAY: 30}, "Oura", "ms")
        self.add("lowest_hr_night", history(40, 50), "Oura", "bpm")
        self.add("sleep_minutes", {**history(40, 430), TODAY: 400}, "Oura", "min")
        self.add("hrv_night", history(40, 99), "Garmin", "ms")  # another device: never mixed into Oura's mornings
        result = insights.summary(self.store, self.config, TODAY)
        self.assertTrue(result["available"])
        self.assertEqual((result["kind"], result["score"]["vendor"], result["score"]["source"]), ("computed", "Oura", "Oura"))
        self.assertEqual((result["load"]["metric"], result["load"]["unit"]), ("active_kcal", "kcal"))
        self.assertEqual(result["inputs"]["resting"], "lowest_hr_night")
        self.assertFalse(result["has_need"])
        self.assertEqual(result["charge"]["zone"], "good")
        self.assertIsInstance(result["charge"]["load"], int)
        self.assertIn({"key": "late_workout", "reason": "no_intensity"}, result["skipped"])
        hrv = next(factor for factor in result["why"]["factors"] if factor["key"] == "hrv")
        self.assertEqual((hrv["value"], hrv["side"]), (30, "lower"))

    def test_garmin_body_battery_has_no_verified_zones_and_no_temperature(self):
        self.add("body_battery", {**history(20, 60), TODAY: 75}, "Garmin")
        self.add("active_kcal", history(20, 500), "Garmin", "kcal")
        self.add("skin_temp_deviation", history(20, 0.1), "Garmin", "°C")
        result = insights.summary(self.store, self.config, TODAY)
        self.assertEqual((result["score"]["vendor"], result["score"]["bands"], result["charge"]["zone"]),
                         ("Garmin", None, None))
        self.assertNotIn("temp", result["inputs"])

    def test_the_most_recent_morning_wins_and_whoop_wins_a_tie(self):
        self.add("recovery_score", history(20, 60, back(3)), "WHOOP", "%")
        self.add("readiness_score", {**history(20, 70), TODAY: 75}, "Oura")
        self.assertEqual(insights.summary(self.store, self.config, TODAY)["score"]["vendor"], "Oura")
        self.add("recovery_score", {TODAY: 66}, "WHOOP", "%")
        self.assertEqual(insights.summary(self.store, self.config, TODAY)["score"]["vendor"], "WHOOP")

    def test_food_compares_with_the_target_when_there_is_one_and_with_spent_otherwise(self):
        self.add("readiness_score", {**history(20, 70), TODAY: 75}, "Oura")
        days = {back(2): {"eaten": 2600, "burned": 2400, "food_final": True},
                back(1): {"eaten": 1900, "burned": 2300, "food_final": False}}
        spent = insights.summary(self.store, self.config, TODAY, days)
        self.assertEqual(spent["food_basis"], "spent")
        self.add("target_kcal", {back(30): 2000}, "Food diary", "kcal")
        target = insights._food(self.store, self.config, days)
        self.assertEqual((target["basis"], target["days"]), ("target", {back(2): {"eaten": 2600, "target": 2000,
                                                                                    "food_final": True}}))

    def test_the_demo_shows_all_three_readouts(self):
        self.store.add(demo.rows(self.config.tz, today=date.fromisoformat(TODAY)))
        from mealth import energy
        result = insights.summary(self.store, self.config, TODAY, energy.summary(self.store, self.config)["days"])
        self.assertTrue(result["available"])
        self.assertTrue(result["charge"]["ready"] and result["charge"]["typical"])
        self.assertTrue(result["why"]["ready"])
        # Whether a demo interval crosses zero depends on the date; that every card has enough mornings does not.
        self.assertGreaterEqual(sum(factor["verdict"] != "few" for factor in result["influences"]["factors"]), 2)
        self.assertEqual(result["skipped"], [{"key": "late_workout", "reason": "no_intensity"}])
        self.assertTrue(all(row["source"].endswith("(demo)") for row in self.store.rows("readiness_score")))


if __name__ == "__main__":
    unittest.main()
