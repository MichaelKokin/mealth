"""The numbers behind the fuller Charts page: workouts put together again, this week against the week before, month
by month, one whole day, sleep stages from each vendor, workout energy inside the day's spending, and the demo person
having something for every chart. Nothing is invented: too few days leave a number out."""
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from zipfile import ZipFile
from zoneinfo import ZoneInfo

import _path  # noqa: F401

from mealth import demo, demo_history, energy, metrics, story, workouts
from mealth.config import Config
from mealth.sources import apple_health, oura, whoop
from mealth.store import Store

BERLIN = ZoneInfo("Europe/Berlin")


def back(today, n):
    return (date.fromisoformat(today) - timedelta(days=n)).isoformat()


def row(metric, value, day, source="Oura", note=None, time=None, route="Oura API v2"):
    return {"metric": metric, "value": value, "unit": metrics.unit_of(metric), "day": day, "source": source,
            "via": route, "route": route, "note": note, "time": time, "fetched_at": "2026-12-16T08:00:00Z"}


class WorkoutTests(unittest.TestCase):
    def test_rows_at_one_moment_are_one_session_and_the_sport_comes_from_the_note(self):
        end = "2026-12-01T19:00:00+01:00"
        rows = [row("workout_minutes", 42, "2026-12-01", "WHOOP", "WHOOP workout: Functional-Fitness", end, "WHOOP API v2"),
                row("workout_kcal", 380, "2026-12-01", "WHOOP", "WHOOP workout: Functional-Fitness", end, "WHOOP API v2"),
                row("workout_strain", 12.4, "2026-12-01", "WHOOP", "WHOOP workout: Functional-Fitness", end, "WHOOP API v2"),
                row("workout_minutes", 30, "2026-12-02", "Apple Watch", "Apple Health workout: traditional strength training",
                    "2026-12-02T08:00:00+01:00", "Apple Health export"),
                row("steps", 9000, "2026-12-01")]
        found = workouts.sessions(rows)
        self.assertEqual(len(found), 2)
        self.assertEqual((found[0]["sport"], found[0]["minutes"], found[0]["kcal"], found[0]["strain"]),
                         ("functional_fitness", 42, 380, 12.4))
        self.assertEqual(found[1]["sport"], "strength")
        self.assertIsNone(workouts.sport_of("WHOOP workout"))

    def test_one_source_is_counted_and_a_sum_needs_every_session(self):
        found = [{"day": "2026-12-01", "source": "WHOOP", "minutes": 40, "kcal": 300, "sport": "running"},
                 {"day": "2026-12-01", "source": "Apple Watch", "minutes": 41, "sport": "running"},
                 {"day": "2026-12-03", "source": "WHOOP", "minutes": 20, "sport": "yoga"}]
        self.assertEqual(workouts.main_source(found), "WHOOP")
        self.assertEqual(workouts.main_source(found, ["apple watch"]), "Apple Watch")
        total = workouts.totals([s for s in found if s["source"] == "WHOOP"])
        self.assertEqual((total["count"], total["days"], total["minutes"]), (2, 2, 60))
        self.assertNotIn("kcal", total)  # one of the two has no energy: no sum rather than a short one
        self.assertEqual(total["sports"], [("running", 1), ("yoga", 1)])

    def test_weeks_start_on_monday_and_begin_with_the_first_workout(self):
        found = [{"day": "2026-11-17", "minutes": 30}, {"day": "2026-11-19", "minutes": 45}, {"day": "2026-12-02", "minutes": 20}]
        weeks = workouts.weekly(found, "2026-12-03", weeks=12)
        self.assertEqual([w["week"] for w in weeks], ["2026-11-16", "2026-11-23", "2026-11-30"])
        self.assertEqual([(w["count"], w["minutes"]) for w in weeks], [(2, 75), (0, 0), (1, 20)])
        self.assertEqual([w["open"] for w in weeks], [False, False, True])
        self.assertEqual(workouts.weekly([], "2026-12-03"), [])

    def test_summary_reads_the_store_and_keeps_hidden_metrics_out(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Config(folder)
            config.data["timezone"] = "Europe/Berlin"
            store = Store(config.store_path)
            end = "2026-12-01T19:00:00+01:00"
            store.add([row("workout_minutes", 50, "2026-12-01", note="Oura workout: walking", time=end),
                       row("workout_km", 4.3, "2026-12-01", note="Oura workout: walking", time=end)], today=date(2026, 12, 3))
            result = workouts.summary(store, config, 30, today=date(2026, 12, 3))
            self.assertEqual((result["source"], result["totals"]["count"], result["totals"]["km"]), ("Oura", 1, 4.3))
            self.assertEqual(result["sessions"][0]["sport"], "walking")
            config.data["hide"] = ["workout_km"]
            self.assertNotIn("km", workouts.summary(store, config, 30, today=date(2026, 12, 3))["sessions"][0])


class StoryTests(unittest.TestCase):
    TODAY = "2026-12-15"

    def daily(self, metric, values, source="Oura", start=1):
        return [row(metric, value, back(self.TODAY, start + i), source) for i, value in enumerate(values) if value is not None]

    def test_this_week_is_seven_complete_days_against_the_seven_before(self):
        steps = self.daily("steps", [9000] * 7 + [7000] * 7)
        steps.append(row("steps", 100, self.TODAY))  # today is still growing: never counted
        sleep = self.daily("sleep_minutes", [420, None, None, None, None, 400, 410] + [400] * 7)  # three days only
        result = story.week({"steps": steps, "sleep_minutes": sleep}, self.TODAY)
        self.assertEqual([item["metric"] for item in result], ["steps"])
        self.assertEqual((result[0]["now"], result[0]["before"], result[0]["change"]), (9000, 7000, 2000))
        self.assertEqual((result[0]["split"], result[0]["until"], result[0]["from"]), ("2026-12-08", "2026-12-14", "2026-12-01"))

    def test_one_source_per_metric_the_one_with_most_days(self):
        rows = self.daily("resting_hr", [55] * 14, "WHOOP") + self.daily("resting_hr", [70] * 5, "Apple Watch")
        result = story.week({"resting_hr": rows}, self.TODAY)
        self.assertEqual((result[0]["source"], result[0]["change"]), ("WHOOP", 0))

    def test_months_need_three_days_each_and_three_months_in_all(self):
        rows = [row("weight", 82, "2026-09-0" + str(d)) for d in (1, 2, 3)]
        rows += [row("weight", 81, "2026-10-1" + str(d)) for d in (1, 2, 3, 4)]
        rows += [row("weight", 80, "2026-11-20"), row("weight", 79.6, "2026-11-21")]  # two days: November is left out
        self.assertEqual(story.months({"weight": rows}, self.TODAY), [])
        rows += [row("weight", 79.5, "2026-12-0" + str(d)) for d in (1, 2, 3)]
        result = story.months({"weight": rows}, self.TODAY)[0]
        self.assertEqual([p["month"] for p in result["points"]], ["2026-09", "2026-10", "2026-12"])
        self.assertEqual((result["first"]["value"], result["last"]["value"], result["last"]["open"]), (82, 79.5, True))

    def test_a_day_shows_each_metric_beside_its_own_usual_and_leaves_workouts_out(self):
        day = "2026-12-10"
        rows = [row("sleep_minutes", 400 + i, back(day, i)) for i in range(1, 11)]
        rows += [row("sleep_minutes", 380, day), row("sleep_minutes", 500, day, "Apple Watch", route="Apple Health export"),
                 row("weight", 80.1, day, "Renpho", route="Apple Health export"),
                 row("workout_minutes", 30, day, note="Oura workout: yoga", time=day + "T08:00:00+01:00"),
                 row("steps", 5000, "2026-12-11")]
        found = story.day_values(rows, day, prefer_for=lambda metric: ["Oura"])
        self.assertEqual([item["metric"] for item in found], ["weight", "sleep_minutes"])  # body first, as on the page
        sleep = found[1]
        self.assertEqual((sleep["value"], sleep["source"], sleep["others"], sleep["usual"], sleep["usual_days"]),
                         (380, "Oura", 1, 405.5, 10))
        self.assertIsNone(found[0]["usual"])
        self.assertEqual(story.day_values(rows, day, hidden={"weight"})[0]["metric"], "sleep_minutes")


    def test_the_day_from_the_store_lists_its_workouts_apart(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Config(folder)
            config.data["timezone"] = "Europe/Berlin"
            store = Store(config.store_path)
            day, end = "2026-12-10", "2026-12-10T19:00:00+01:00"
            store.add([row("sleep_minutes", 400, day), row("workout_minutes", 35, day, note="Oura workout: yoga", time=end),
                       row("workout_kcal", 150, day, note="Oura workout: yoga", time=end)], today=date(2026, 12, 11))
            result = story.day(store, config, day)
            self.assertEqual([v["metric"] for v in result["values"]], ["sleep_minutes"])
            self.assertEqual([(s["sport"], s["minutes"], s["kcal"]) for s in result["workouts"]], [("yoga", 35, 150)])


class StageTests(unittest.TestCase):
    def test_whoop_gives_stages_efficiency_and_the_numbers_of_each_workout(self):
        raw = {"sleep": [{"id": "s1", "cycle_id": 7, "nap": False, "end": "2026-12-01T06:30:00.000Z", "score_state": "SCORED",
                          "score": {"sleep_efficiency_percentage": 92.5, "stage_summary": {
                              "total_light_sleep_time_milli": 12_000_000, "total_rem_sleep_time_milli": 6_000_000,
                              "total_slow_wave_sleep_time_milli": 4_800_000, "total_awake_time_milli": 1_800_000}}}],
               "recovery": [], "cycles": [],
               "workouts": [{"start": "2026-12-01T17:00:00Z", "end": "2026-12-01T17:45:00Z", "score_state": "SCORED",
                             "sport_name": "running", "score": {"strain": 13.1, "kilojoule": 2092, "average_heart_rate": 148,
                                                                "max_heart_rate": 176, "distance_meter": 7350}}]}
        rows = {r["metric"]: r for r in whoop.observations(raw, BERLIN)}
        self.assertEqual((rows["sleep_light"]["value"], rows["sleep_rem"]["value"], rows["sleep_deep"]["value"],
                          rows["sleep_awake"]["value"], rows["sleep_efficiency"]["value"]), (200, 100, 80, 30, 92.5))
        self.assertEqual((rows["workout_minutes"]["value"], rows["workout_kcal"]["value"], rows["workout_hr_avg"]["value"],
                          rows["workout_hr_max"]["value"], rows["workout_km"]["value"]), (45, 500, 148, 176, 7.35))
        self.assertEqual({r["time"] for k, r in rows.items() if k.startswith("workout_")}, {rows["workout_strain"]["time"]})
        self.assertEqual(workouts.sessions(rows.values())[0]["sport"], "running")

    def test_oura_gives_stages_efficiency_and_workouts(self):
        raw = {"sleep": [{"day": "2026-12-01", "type": "long_sleep", "total_sleep_duration": 25200, "deep_sleep_duration": 4800,
                          "rem_sleep_duration": 6000, "light_sleep_duration": 14400, "awake_time": 1500, "efficiency": 91,
                          "bedtime_end": "2026-12-01T07:12:00+01:00"}],
               "workout": [{"activity": "cycling", "calories": 410.5, "distance": 18000, "start_datetime": "2026-12-01T18:00:00+01:00",
                            "end_datetime": "2026-12-01T19:05:00+01:00"}, {"activity": "walking", "calories": 90}]}
        rows = {r["metric"]: r for r in oura.observations(raw, BERLIN)}
        self.assertEqual((rows["sleep_deep"]["value"], rows["sleep_rem"]["value"], rows["sleep_light"]["value"],
                          rows["sleep_awake"]["value"], rows["sleep_efficiency"]["value"]), (80, 100, 240, 25, 91))
        self.assertEqual((rows["workout_minutes"]["value"], rows["workout_kcal"]["value"], rows["workout_km"]["value"]), (65, 410.5, 18))
        self.assertEqual(rows["workout_kcal"]["note"], "Oura workout: cycling")
        self.assertIn("workout", oura.COLLECTIONS)
        self.assertIn("workout", oura.PROVIDER["scopes"].split())

    def test_apple_health_gives_stages_and_workouts_with_their_statistics(self):
        export = "\n".join([
            '<?xml version="1.0" encoding="UTF-8"?>', '<HealthData locale="en_US">',
            '<ExportDate value="2026-12-03 09:00:00 +0100"/>',
            *[f'<Record type="HKCategoryTypeIdentifierSleepAnalysis" sourceName="Apple Watch" value="HKCategoryValueSleepAnalysis{v}" '
              f'startDate="{s}" endDate="{e}"/>' for v, s, e in (
                  ("AsleepCore", "2026-12-01 00:00:00 +0100", "2026-12-01 03:00:00 +0100"),
                  ("AsleepDeep", "2026-12-01 03:00:00 +0100", "2026-12-01 04:00:00 +0100"),
                  ("AsleepREM", "2026-12-01 04:00:00 +0100", "2026-12-01 05:30:00 +0100"),
                  ("Awake", "2026-12-01 05:30:00 +0100", "2026-12-01 05:45:00 +0100"))],
            '<Workout workoutActivityType="HKWorkoutActivityTypeRunning" duration="0.75" durationUnit="h" sourceName="Apple Watch" '
            'startDate="2026-12-01 18:00:00 +0100" endDate="2026-12-01 18:45:00 +0100">',
            '<WorkoutStatistics type="HKQuantityTypeIdentifierActiveEnergyBurned" sum="1673.6" unit="kJ"/>',
            '<WorkoutStatistics type="HKQuantityTypeIdentifierDistanceWalkingRunning" sum="8200" unit="m"/>',
            '</Workout>', '</HealthData>'])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "export.zip"
            with ZipFile(path, "w") as archive:
                archive.writestr("apple_health_export/export.xml", export)
            rows = {r["metric"]: r for r in apple_health.read_export(path, BERLIN)["rows"]}
        self.assertEqual((rows["sleep_light"]["value"], rows["sleep_deep"]["value"], rows["sleep_rem"]["value"],
                          rows["sleep_awake"]["value"], rows["sleep_minutes"]["value"]), (180, 60, 90, 15, 330))
        self.assertEqual((rows["workout_minutes"]["value"], rows["workout_kcal"]["value"], rows["workout_km"]["value"]), (45, 400, 8.2))
        self.assertEqual((rows["workout_km"]["note"], rows["workout_km"]["via"]), ("Apple Health workout: running", "Apple Health export 2026-12-03"))
        self.assertEqual(apple_health.sport_name("HKWorkoutActivityTypeTraditionalStrengthTraining"), "traditional strength training")


class EnergyWorkoutTests(unittest.TestCase):
    def test_workout_energy_is_scaled_like_its_day_and_never_above_it(self):
        days = energy.energy_days({"2026-12-01": 2500, "2026-12-02": 2400}, {}, workouts={"2026-12-01": 600, "2026-12-02": 3000})
        self.assertEqual((days["2026-12-01"]["workouts"], days["2026-12-02"]["workouts"]), (600, 2400))
        self.assertNotIn("workouts", energy.energy_days({"2026-12-01": 2500}, {})["2026-12-01"])


class DemoTests(unittest.TestCase):
    def test_the_demo_person_has_stages_and_about_three_workouts_a_week_and_old_numbers_stay(self):
        today = date(2026, 12, 15)
        rows = demo.rows(BERLIN, today=today)
        metrics_found = {r["metric"] for r in rows}
        for metric in ("sleep_deep", "sleep_rem", "sleep_light", "sleep_awake", "sleep_efficiency", "workout_minutes", "workout_kcal", "workout_km"):
            self.assertIn(metric, metrics_found)
        found = workouts.sessions(rows)
        self.assertTrue(30 <= len(found) <= 80, len(found))
        self.assertTrue(all(s["source"] == "Oura (demo)" and s["sport"] for s in found))
        days = {r["day"]: r for r in rows if r["metric"] == "sleep_minutes"}
        light = {r["day"]: r["value"] for r in rows if r["metric"] == "sleep_light"}
        deep = {r["day"]: r["value"] for r in rows if r["metric"] == "sleep_deep"}
        rem = {r["day"]: r["value"] for r in rows if r["metric"] == "sleep_rem"}
        self.assertTrue(all(light[d] + deep[d] + rem[d] == days[d]["value"] for d in days))
        result = story.week({m: [r for r in rows if r["metric"] == m] for m in story.WEEK}, today.isoformat())
        self.assertGreaterEqual(len(result), 5)
        self.assertGreaterEqual(len(story.months({m: [r for r in rows if r["metric"] == m] for m in story.MONTHS}, today.isoformat())), 3)


    def test_the_demo_weight_moves_gently_with_no_cliff(self):
        today = date(2026, 12, 15)
        rows = demo.rows(BERLIN, today=today) + demo_history.rows(BERLIN, today=today)
        weights = {}
        for r in rows:
            if r["metric"] == "weight":
                weights.setdefault(r["day"], r["value"])
        weeks = {}
        for day, value in weights.items():
            weeks.setdefault(date.fromisoformat(day).isocalendar()[:2], []).append(value)
        means = [sum(v) / len(v) for _, v in sorted(weeks.items())]
        self.assertGreater(len(means), 30)
        jumps = [abs(b - a) for a, b in zip(means, means[1:])]
        self.assertLessEqual(max(jumps), 1.5, max(jumps))
        self.assertLess(abs(means[-1] - means[-5]), 2.5)  # the last month too


if __name__ == "__main__":
    unittest.main()
