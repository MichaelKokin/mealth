# WHOOP — WHOOP Developer API v2

**Leading the person:** `python3 -m mealth guide whoop` prints each step with minutes, the exact click path, ready-to-copy values with this Mac's ports, and the known pitfalls; check those before asking. The Agent page (`/#agent`) shows the same with «Copy» buttons.

From a dashboard that ran on this API daily for weeks (late 2026), and https://developer.whoop.com/api/.

## Facts

- Authorize `https://api.prod.whoop.com/oauth/oauth2/auth`, token `https://api.prod.whoop.com/oauth/oauth2/token`.
- Scopes: `read:recovery read:sleep read:cycles read:workout read:body_measurement offline` (`offline` gives a
  refresh token; the refresh request also sends `scope=offline`).
- WHOOP rotates the refresh token on every refresh. If the reply is lost (a Mac in Power Nap), the old token is
  already dead and the person must connect again; MEALTH therefore refreshes only when the Mac is fully awake.
- Collections: `/developer/v2/recovery`, `/activity/sleep`, `/cycle`, `/activity/workout`, with `start`, `end`,
  `limit=25` and paging by `nextToken`.
- The API gives summaries, not continuous heart rate. WHOOP documents Heart Rate Broadcast over Bluetooth for live
  pulse ([bluetooth-heart-rate.md](bluetooth-heart-rate.md)).
- Cycles carry `step_count` since 23 September 2026 under the same `read:cycles` scope
  ([WHOOP's announcement](https://www.community.whoop.com/t/step-count-now-available-in-the-whoop-developer-api/16424),
  checked 2026-12-08). The count runs from waking to the next sleep, so it differs from midnight-to-midnight counts
  in other apps; the running cycle's count is still growing and is marked `day not over`.
- `user/measurement/body` returns the profile weight without a measurement time. MEALTH does not show it as a
  weigh-in.
- A `http://localhost:8781/...` redirect URL is accepted by WHOOP (used in practice).

## Connect

8781 below is the default `callback_port`; if `mealth.json` sets another, use that number everywhere.

1. WHOOP Developer Platform (https://developer.whoop.com) → create an app with the scopes above and the redirect URL
   `http://localhost:8781/callback`.
2. In Terminal: `python3 -m mealth connect whoop` → Client ID, Client Secret (hidden), Allow.
3. `connect` loads the last 90 days itself. Agent: `status`; if the first load failed, `python3 -m mealth sync whoop --days 90`.

## Day rules

- Recovery and sleep belong to the day the person woke up (`sleep.end` in the local time zone).
- A cycle runs from falling asleep to falling asleep and belongs to the day its night ended; a cycle's energy
  (`kilojoule` / 4.184 → `total_kcal`) counts only when the cycle is finished (`end` set) and `SCORED`. A running
  cycle whose night has not ended yet is skipped: labelled by its start it would overwrite yesterday's final strain.
- Bedtime is the sleep onset on the local clock in hours, 24+ after midnight (00:30 → 24.5); the row's time is the
  onset itself. A workout belongs to the day it ended.
- Naps are skipped for sleep totals.

| Record | Field → metric |
| --- | --- |
| recovery `score` | `recovery_score`, `resting_heart_rate` → `resting_hr`, `hrv_rmssd_milli` → `hrv_rmssd` (ms), `spo2_percentage` → `spo2`, `skin_temp_celsius` → `skin_temp` |
| sleep `score.stage_summary` | light + REM + slow-wave milliseconds → `sleep_minutes`; each of them and awake → `sleep_light`, `sleep_rem`, `sleep_deep`, `sleep_awake`; `respiratory_rate`; `sleep_performance_percentage` → `sleep_performance`; `sleep_efficiency_percentage` → `sleep_efficiency` |
| sleep `score.sleep_needed` | `baseline_milli` + `need_from_sleep_debt_milli` + `need_from_recent_strain_milli` + `need_from_recent_nap_milli` → `sleep_need` (min) |
| sleep `start` | → `bedtime` (unit `clock`) |
| cycle `score` | `strain`; finished `kilojoule` → `total_kcal` |
| workout `score` | at the workout's `end`, with `sport_name` in the note: `strain` → `workout_strain`; `end − start` → `workout_minutes`; `kilojoule` → `workout_kcal`; `average_heart_rate`, `max_heart_rate` → `workout_hr_avg`, `workout_hr_max`; `distance_meter` → `workout_km` |

The morning cards use all of these ([insights.md](insights.md)); a workout from strain 8 counts there as training.
