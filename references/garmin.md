# Garmin — Garmin Connect Personal API

**Leading the person:** `python3 -m mealth guide garmin` prints each step with minutes, the exact click path, ready-to-copy values with this Mac's ports, and the known pitfalls; check those before asking. The Connect page (`/#connect`) shows the same with «Copy» buttons.

Checked 2026-12-06: https://developer.garmin.com/gc-developer-program/overview/ (tier "Personal"), the Personal API
page and FAQ on developer.garmin.com, and Garmin's own client https://github.com/garmin/connect-personal-api-python
(Apache-2.0).

## Facts

- The **Personal API** gives one person programmatic access to their own Garmin Connect data: activity data (JSON and
  .FIT), health data (JSON), women's health data (JSON). Delivery: pull only. It "is not intended for commercial
  applications serving multiple end users"; the business Developer Program is for organizations and not needed here.
- Key: Garmin Connect Web → https://connect.garmin.com/app/settings/personalApiToken → Create Key → accept the terms
  → choose expiry (30, 90, 180 days or one year) → Create. **The key is shown once.** Garmin emails about a week
  before it expires. Deleting the key disables it and every token made from it.
- Token: `POST https://personal.connectapi.garmin.com/personalapitoken-service/personal-api/personal-api-key/token`
  with header `Authorization: ApiKey <key>`. The reply body is the access token (a JWT). It is valid for 24 hours or
  until the key expires. There are no refresh tokens: request a new token.
- Data requests: `GET https://personal.connectapi.garmin.com<path>` with `Authorization: Bearer <token>`.
- Reply fields are documented on Garmin's Swagger page
  (https://developer.garmin.com/gc-developer-program/personal/swagger-docs/), which needs a browser. MEALTH does not
  guess them; see "Mapping" below.

## Endpoints (from Garmin's official client)

| Name in MEALTH | Path |
| --- | --- |
| `daily-summaries` | `/usersummary-service/v2/dailysummaries?startDate=&endDate=` |
| `steps` | `/usersummary-service/stats/steps/daily/{start}/{end}` |
| `stress` | `/usersummary-service/stats/stress/daily/{start}/{end}` |
| `sleep-summaries` | `/sleep-service/sleep/dailySleepSummariesByDate?startDate=&endDate=` |
| `sleep` | `/sleep-service/sleep/dailySleep?date=` (one call per day) |
| `heart-rate` | `/wellness-service/wellness/dailyHeartRate?date=` (one call per day) |
| `hrv-summaries` | `/hrv-service/hrv/daily/{start}/{end}` |
| `weight` | `/weight-service/weight/range/{start}/{end}?includeAll=true` (Garmin Index scale and manual entries) |
| `body-battery` | `/wellness-service/wellness/bodyBattery/reports/daily?startDate=&endDate=` |
| `vo2-max` | `/metrics-service/metrics/maxmet/daily/{start}/{end}` |
| `spo2` | `/wellness-service/wellness/daily/spo2acclimation/{date}` (one call per day) |

## Connect

1. The person creates the key (above) and, in Terminal: `cd <project> && python3 -m mealth connect garmin`, pastes
   the key (hidden). It goes to the Keychain item «MEALTH Garmin»; MEALTH also caches the 24-hour token there.
2. Agent: `python3 -m mealth garmin inspect daily-summaries` (and `sleep-summaries`, `weight`, `hrv-summaries` as
   needed). Each saves the real reply to `data/raw/garmin-<name>.json` (mode 600, never in git) and prints field paths
   with types and an example value.
3. Agent writes the mapping into `mealth.json` from what it saw — only fields that are clearly the metric, in the
   unit shown. Ask the person if a field's meaning is unclear. Example shape (field names are placeholders; use the
   ones `inspect` printed):

```json
"garmin": {"enabled": true, "map": [
  {"endpoint": "daily-summaries", "items": "", "day": "<date field>", "value": "<steps field>",
   "metric": "steps", "unit": "steps"},
  {"endpoint": "sleep-summaries", "items": "<list path>", "day": "<date field>", "value": "<sleep seconds field>",
   "metric": "sleep_minutes", "unit": "min", "scale": 0.016666667}
]}
```

4. `python3 -m mealth sync garmin --days 30`; compare three values with the Garmin Connect app.

For the morning cards ([insights.md](insights.md)), map, if the person wants them: Body Battery at waking →
`body_battery` (unit `score`), the night's HRV → `hrv_night` (ms), resting heart rate → `resting_hr`, active
calories → `active_kcal`, sleep → `sleep_minutes`. Garmin's Body Battery ranges are not verified, so the charge
compares with all days. Bedtime is not available: the field map scales numbers but cannot turn a sleep-start
timestamp into a clock time, so late bedtime is skipped. Temperature and late training are not counted either.

Items whose mapped field is missing or not a number are counted and skipped. Paths use dots; a number picks a list
element (`scores.0.value`).

## Through Apple Health instead

Garmin Connect can share data with Apple Health (Garmin Connect app → connected apps). Which types it writes is not
verified here; the import labels them with Garmin's source name.
