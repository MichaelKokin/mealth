"""Vendor replies → observations. Replies here follow the vendors' published schemas; no network is used."""
import base64
import json
import unittest
from datetime import date
from zoneinfo import ZoneInfo

import _path  # noqa: F401

from mealth import jsonmap
from mealth.http import ApiError
from mealth.sources import garmin, oura, whoop, withings

BERLIN = ZoneInfo("Europe/Berlin")


class FakeApi:
    def __init__(self, pages):
        self.pages = list(pages)
        self.calls = []

    def __call__(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.pages.pop(0)


class OuraTests(unittest.TestCase):
    def test_pagination_follows_next_token_and_sends_the_token(self):
        api = FakeApi([{"data": [{"id": "a"}], "next_token": "n1"}, {"data": [{"id": "b"}], "next_token": None}])
        rows = oura.fetch("daily_sleep", "TOKEN", "2026-11-01", "2026-12-01", get=api)
        self.assertEqual([r["id"] for r in rows], ["a", "b"])
        self.assertIn("start_date=2026-11-01", api.calls[0][0])
        self.assertIn("next_token=n1", api.calls[1][0])
        self.assertEqual(api.calls[0][1]["bearer"], "TOKEN")

    def test_heartrate_uses_datetime_parameters(self):
        api = FakeApi([{"data": [], "next_token": None}])
        oura.fetch("heartrate", "T", "2026-12-01T00:00:00+01:00", "2026-12-01T06:00:00+01:00", get=api)
        self.assertIn("start_datetime=", api.calls[0][0])

    def test_documents_become_observations_with_oura_as_source(self):
        raw = {
            "daily_sleep": [{"day": "2026-12-01", "score": 81}],
            "sleep": [
                {"day": "2026-12-01", "type": "long_sleep", "total_sleep_duration": 25200, "average_hrv": 44,
                 "lowest_heart_rate": 51, "average_heart_rate": 57.5, "average_breath": 14.6,
                 "bedtime_end": "2026-12-01T07:12:00+01:00"},
                {"day": "2026-12-01", "type": "sleep", "total_sleep_duration": 1800, "average_hrv": 70,
                 "bedtime_end": "2026-12-01T15:00:00+01:00"},
                {"day": "2026-12-02", "type": "deleted", "total_sleep_duration": 30000},
            ],
            "daily_readiness": [{"day": "2026-12-01", "score": 77, "temperature_deviation": -0.12}],
            "daily_activity": [{"day": "2026-12-01", "steps": 9876, "active_calories": 512, "total_calories": 2480,
                                "score": None}],
            "daily_spo2": [{"day": "2026-12-01", "spo2_percentage": {"average": 97.1}}, {"day": "2026-12-02",
                                                                                     "spo2_percentage": None}],
            "heartrate": [{"timestamp": "2026-12-01T10:00:00+00:00", "bpm": 62, "source": "awake"},
                          {"timestamp": "2026-12-01T10:05:00+00:00", "bpm": 64, "source": "awake"}],
        }
        rows = {(r["metric"], r["day"]): r for r in oura.observations(raw, BERLIN)}
        self.assertEqual(rows[("sleep_minutes", "2026-12-01")]["value"], 420)
        self.assertEqual(rows[("hrv_night", "2026-12-01")]["value"], 44)  # the long sleep, not the nap
        self.assertEqual(rows[("steps", "2026-12-01")]["value"], 9876)
        self.assertEqual(rows[("spo2", "2026-12-01")]["value"], 97.1)
        self.assertEqual(rows[("hr_latest", "2026-12-01")]["time"], "2026-12-01T10:05:00+00:00")
        self.assertNotIn(("activity_score", "2026-12-01"), rows)  # null is not a number
        self.assertNotIn(("sleep_minutes", "2026-12-02"), rows)  # deleted sleep
        self.assertTrue(all(r["source"] == "Oura" and r["via"] == "Oura API v2" for r in rows.values()))


class OuraSyncTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        from mealth.config import Config
        from mealth.store import Store
        self.folder = tempfile.TemporaryDirectory()
        self.config = Config(self.folder.name)
        self.config.data["timezone"] = "Europe/Berlin"
        self.store = Store(self.config.store_path)

    def tearDown(self):
        self.folder.cleanup()

    def test_a_scope_not_granted_is_skipped_but_all_refused_is_an_error(self):
        today = date.today().isoformat()

        def get(url, **kwargs):
            if "heartrate" in url or "daily_spo2" in url:
                raise ApiError(403)
            if "daily_activity" in url:
                return {"data": [{"day": today, "steps": 5000}], "next_token": None}
            return {"data": [], "next_token": None}

        self.assertEqual(oura.sync(self.store, self.config, lambda provider: "T", days=3, get=get), 1)

        def refuse(url, **kwargs):
            raise ApiError(403)

        with self.assertRaises(ApiError):
            oura.sync(self.store, self.config, lambda provider: "T", days=3, get=refuse)


class WhoopTests(unittest.TestCase):
    RAW = {
        "sleep": [{"id": "s1", "cycle_id": 7, "nap": False, "end": "2026-12-01T06:30:00.000Z", "score_state": "SCORED",
                   "score": {"respiratory_rate": 15.1, "sleep_performance_percentage": 91, "stage_summary": {
                       "total_light_sleep_time_milli": 12_000_000, "total_rem_sleep_time_milli": 6_000_000,
                       "total_slow_wave_sleep_time_milli": 6_000_000}}}],
        "recovery": [{"cycle_id": 7, "sleep_id": "s1", "created_at": "2026-12-01T07:00:00Z", "score_state": "SCORED",
                      "score": {"recovery_score": 66, "resting_heart_rate": 53, "hrv_rmssd_milli": 61.2,
                                "spo2_percentage": 96.4, "skin_temp_celsius": 33.7}}],
        "cycles": [{"id": 7, "start": "2026-11-30T22:00:00Z", "end": "2026-12-01T22:30:00Z", "score_state": "SCORED",
                    "score": {"strain": 11.2, "kilojoule": 10460}, "step_count": 11241},
                   {"id": 8, "start": "2026-12-01T22:30:00Z", "score_state": "SCORED", "score": {"strain": 3.1,
                                                                                               "kilojoule": 2000}}],
        "workouts": [],
    }

    def test_recovery_and_sleep_belong_to_the_wake_day(self):
        rows = {(r["metric"], r["day"]): r for r in whoop.observations(self.RAW, BERLIN)}
        self.assertEqual(rows[("recovery_score", "2026-12-01")]["value"], 66)
        self.assertEqual(rows[("hrv_rmssd", "2026-12-01")]["value"], 61.2)
        self.assertEqual(rows[("sleep_minutes", "2026-12-01")]["value"], 400)

    def test_only_finished_scored_cycles_give_energy(self):
        rows = [r for r in whoop.observations(self.RAW, BERLIN) if r["metric"] == "total_kcal"]
        self.assertEqual([(r["day"], r["value"]) for r in rows], [("2026-12-01", 2500)])

    def test_steps_come_with_the_cycle_and_a_running_one_is_not_over(self):
        raw = {**self.RAW, "sleep": self.RAW["sleep"] + [
            {"id": "s2", "cycle_id": 8, "nap": False, "end": "2026-12-02T06:40:00.000Z", "score_state": "SCORED",
             "score": {}}]}
        raw["cycles"] = [self.RAW["cycles"][0], {**self.RAW["cycles"][1], "step_count": 7547},
                         {"id": 6, "start": "2026-11-29T22:00:00Z", "end": "2026-11-30T22:00:00Z", "score_state": "SCORED",
                          "score": {"strain": 5.0}}]  # a cycle from before WHOOP counted steps
        steps = [(r["day"], r["value"], r["note"]) for r in whoop.observations(raw, BERLIN) if r["metric"] == "steps"]
        self.assertEqual(steps, [("2026-12-01", 11241, "WHOOP: from waking to the next sleep"),
                                 ("2026-12-02", 7547, "WHOOP: from waking to the next sleep; day not over")])

    def test_pagination_uses_next_token(self):
        api = FakeApi([{"records": [1], "next_token": "x"}, {"records": [2]}])
        self.assertEqual(whoop.fetch("cycle", "T", "a", "b", get=api), [1, 2])
        self.assertIn("nextToken=x", api.calls[1][0])


class WithingsTests(unittest.TestCase):
    def test_values_are_scaled_by_their_unit_and_goals_are_skipped(self):
        groups = [{"date": 1796107200, "category": 1, "measures": [
                       {"type": 1, "value": 81450, "unit": -3}, {"type": 6, "value": 231, "unit": -1},
                       {"type": 76, "value": 5912, "unit": -2}, {"type": 999, "value": 1, "unit": 0}]},
                  {"date": 1796107200, "category": 2, "measures": [{"type": 1, "value": 75, "unit": 0}]}]
        rows = withings.observations(groups, BERLIN)
        self.assertEqual([(r["metric"], r["value"]) for r in rows],
                         [("weight", 81.45), ("body_fat", 23.1), ("muscle_mass", 59.12)])
        self.assertEqual(rows[0]["time"], "2026-12-01T07:40:00+01:00")
        self.assertEqual((rows[0]["source"], rows[0]["via"]), ("Withings", "Withings API"))

    def test_paging_and_error_status(self):
        api = FakeApi([{"status": 0, "body": {"measuregrps": [{"a": 1}], "more": 1, "offset": 5}},
                       {"status": 0, "body": {"measuregrps": [{"b": 2}], "more": 0}}])
        self.assertEqual(len(withings.fetch("T", 0, get=api)), 2)
        self.assertEqual(api.calls[1][1]["form"]["offset"], 5)
        self.assertEqual(api.calls[0][1]["form"]["category"], 1)
        with self.assertRaises(ApiError):
            withings.fetch("T", 0, get=FakeApi([{"status": 401}]))


def jwt(exp):
    body = base64.urlsafe_b64encode(json.dumps({"exp": exp}).encode()).decode().rstrip("=")
    return f"header.{body}.signature"


class MemoryKeychain:
    def __init__(self, items=None):
        self.items = dict(items or {})

    def load(self, service, account):
        return self.items.get((service, account))

    def save(self, service, account, payload):
        self.items[(service, account)] = payload


class GarminTests(unittest.TestCase):
    def test_key_is_exchanged_for_a_token_and_the_token_is_reused(self):
        chain = MemoryKeychain({("MEALTH Garmin", "personal-api"): {"api_key": "KEY"}})
        calls = []

        def post(url, **kwargs):
            calls.append((url, kwargs))
            return jwt(1_000_000 + 86400) + "\n"

        token = garmin.access_token(store=chain, post=post, now=lambda: 1_000_000)
        self.assertEqual(calls[0][1]["headers"], {"Authorization": "ApiKey KEY"})
        self.assertTrue(calls[0][0].endswith("/personal-api-key/token"))
        self.assertEqual(garmin.access_token(store=chain, post=post, now=lambda: 1_000_100), token)
        self.assertEqual(len(calls), 1)

    def test_a_refused_key_asks_for_a_new_one(self):
        chain = MemoryKeychain({("MEALTH Garmin", "personal-api"): {"api_key": "OLD"}})

        def post(url, **kwargs):
            raise ApiError(401)

        with self.assertRaises(garmin.NeedsKey):
            garmin.access_token(store=chain, post=post)

    def test_range_and_day_endpoints(self):
        self.assertEqual(garmin.calls("steps", date(2026, 12, 1), date(2026, 12, 3)),
                         ["/usersummary-service/stats/steps/daily/2026-12-01/2026-12-03"])
        self.assertEqual(len(garmin.calls("sleep", date(2026, 12, 1), date(2026, 12, 3))), 3)

    def test_mapping_is_explicit_and_skips_missing_numbers(self):
        reply = [{"calendarDate": "2026-12-01", "totalSteps": 10234}, {"calendarDate": "2026-12-02", "totalSteps": None}]
        mapping = {"endpoint": "daily-summaries", "items": "", "day": "calendarDate", "value": "totalSteps",
                   "metric": "steps", "unit": "steps"}
        rows, skipped = garmin.observations({"daily-summaries": [reply]}, [mapping])
        self.assertEqual([(r["day"], r["value"], r["source"]) for r in rows], [("2026-12-01", 10234, "Garmin")])
        self.assertEqual(skipped, 1)


class JsonMapTests(unittest.TestCase):
    def test_paths_lists_and_scale(self):
        reply = {"dailySleepDTO": {"calendarDate": "2026-12-01", "sleepTimeSeconds": 25200,
                                   "scores": [{"value": 83}]}}
        rows, _ = jsonmap.apply(reply, {"items": "dailySleepDTO", "day": "calendarDate", "value": "sleepTimeSeconds",
                                        "metric": "sleep_minutes", "unit": "min", "scale": 1 / 60},
                                source="Garmin", via="Garmin Connect Personal API")
        self.assertEqual(rows[0]["value"], 420)
        self.assertEqual(jsonmap.get_path(reply, "dailySleepDTO.scores.0.value"), 83)

    def test_outline_lists_fields_to_map(self):
        lines = jsonmap.outline([{"calendarDate": "2026-12-01", "totalSteps": 1}])
        self.assertIn("0.totalSteps: int = 1", lines)


if __name__ == "__main__":
    unittest.main()
