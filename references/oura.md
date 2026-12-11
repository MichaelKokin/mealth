# Oura Ring — Oura API v2

**Leading the person:** `python3 -m mealth guide oura` prints each step with minutes, the exact click path, ready-to-copy values with this Mac's ports, and the known pitfalls; check those before asking. The Agent page (`/#agent`) shows the same with «Copy» buttons.

Checked 2026-12-06 against the official OpenAPI spec (`cloud.ouraring.com/v2/static/json/openapi-1.43.json`, the
spec behind https://cloud.ouraring.com/v2/docs) and https://cloud.ouraring.com/docs/authentication.

## Facts

- Base URL `https://api.ouraring.com`, collections at `/v2/usercollection/<name>`. V1 is sunset.
- **OAuth 2.0 only.** "Personal access tokens were deprecated in December 2025 and are no longer available."
- Authorize `https://cloud.ouraring.com/oauth/authorize`, token `https://api.ouraring.com/oauth/token`,
  authorization code flow with PKCE (S256) recommended; `client_secret` is required in the token request.
- **The refresh token is single-use**: each refresh returns a new one. MEALTH saves it before using the new access token.
- Every request must send a `User-Agent`; requests without one may get 403.
- An API application is limited to 10 users until Oura approves it — enough for one person.
- 403 = a scope was not granted, or "the user's Oura subscription has expired". 429 = rate limit; `Retry-After`
  says how many seconds to wait.
- Sleep syncs when the person opens the Oura app; activity and stress may sync in the background.
- Scopes: `email`, `personal`, `daily`, `heartrate`, `workout`, `tag`, `session`, `spo2`, `heart_health`.
  MEALTH asks only for `daily heartrate spo2 workout`. The person can untick any of them; MEALTH then skips that collection
  (an Oura connection made before `workout` was asked for keeps working without workouts; connect again to add them).

## Connect (the person, about 5 minutes)

8781 below is the default `callback_port`; if `mealth.json` sets another, use that number everywhere.

1. Sign in at https://cloud.ouraring.com/oauth/applications → create a new application.
2. Redirect URI: `http://localhost:8781/callback`. Oura's docs do not say whether `http://localhost` is accepted.
   If the form refuses it, register `https://localhost:8781/callback` and connect with
   `python3 -m mealth connect oura --paste --redirect https://localhost:8781/callback`: the browser will show an error
   page after Allow, and the person copies that page's address into Terminal.
3. In Terminal: `cd <project> && python3 -m mealth connect oura`, type Client ID and Client Secret (hidden), press
   Allow in the browser. Tokens go to the Keychain item «MEALTH Oura».
4. `connect` loads the last 90 days itself. Agent: `status`; if the first load failed, `python3 -m mealth sync oura --days 90`.

Revoke: Oura account → connected apps, or delete the application; delete «MEALTH Oura» in Keychain Access.

## What MEALTH reads

| Collection | Field → metric |
| --- | --- |
| `daily_sleep` | `score` → `sleep_score` |
| `sleep` (main period of the day: `type` `long_sleep`, else the longest; `deleted` and `rest` skipped) | `total_sleep_duration` s → `sleep_minutes`; `average_hrv` → `hrv_night`; `lowest_heart_rate` → `lowest_hr_night`; `average_heart_rate` → `hr_night_avg`; `average_breath` → `respiratory_rate`; `deep_sleep_duration`, `rem_sleep_duration`, `light_sleep_duration`, `awake_time` s → `sleep_deep`, `sleep_rem`, `sleep_light`, `sleep_awake` min; `efficiency` → `sleep_efficiency`; time = `bedtime_end`; `bedtime_start` → `bedtime` (local clock in hours, 24+ after midnight, time = the onset) |
| `daily_readiness` | `score` → `readiness_score`; `temperature_deviation` °C → `skin_temp_deviation` |
| `daily_activity` | `steps`; `active_calories` → `active_kcal`; `total_calories` → `total_kcal`; `score` → `activity_score` |
| `daily_spo2` | `spo2_percentage.average` → `spo2` |
| `workout` | at `end_datetime`, with `activity` in the note: minutes from `start_datetime` → `workout_minutes`; `calories` → `workout_kcal`; `distance` m → `workout_km` |
| `heartrate` (last 6 hours) | latest `bpm` → `hr_latest` with its `timestamp` and `source` |

Every collection takes `start_date`/`end_date` (`heartrate` takes `start_datetime`/`end_datetime`) and pages with
`next_token`. A night belongs to Oura's `day` field, the day you woke up. Values that are `null` are skipped.

The morning cards ([insights.md](insights.md)) use readiness with Oura's own zones, active calories as the day's
load, and the person's median sleep (Oura's API gives no sleep need). Late training is not counted: MEALTH has no
training intensity from Oura. Check the `bedtime` card against the Oura app once when connecting.

Other documented collections, not mapped yet: `daily_stress`, `daily_resilience`, `daily_cardiovascular_age`,
`vO2_max`, `session`, `sleep_time`, `tag`, `enhanced_tag`, `rest_mode_period`, `ring_configuration`,
`ring_battery_level`, `personal_info`. Map one only if the person wants it, with a test.

## Through Apple Health instead

The Oura app can share data with Apple Health: ☰ → Settings → Data sharing: Apple Health → Connect to Health. Oura's
support page lists what it writes: sleep with stages, heart rate, steps, active energy, respiratory rate, weight,
workouts. Readiness, sleep score, night HRV and resting heart rate do not go there; they need the API. After an
export, the importer shows every Oura row with source "Oura".
