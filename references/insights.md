# Charge, what is different today, what goes with the morning score

Three cards under the day's tiles and the day journal. They need a **morning score from the device itself**.
Without one they are not shown at all; the rest of the page does not change. The calculation is
`scripts/mealth/insights.py`, served at `/api/insights`. Every figure is MEALTH's own calculation (`kind: computed`):
it names its inputs and dates, and compares the person only with their own past days.

## Which source gives what

| | WHOOP | Oura | Garmin | Apple Health only |
| --- | --- | --- | --- | --- |
| Morning score | recovery `recovery_score` (%) | readiness `readiness_score` | Body Battery `body_battery` (field map) | none: cards hidden |
| Vendor zones for «same zone» days | green 67+, yellow 34–66, red 0–33 | 85+ optimal, 70–84 good, 60–69 fair, 0–59 pay attention ([Oura support](https://support.ouraring.com/hc/en-us/articles/360025589793-Readiness-Score)) | not verified: all days are compared, and the page says so | — |
| Day load | strain, scale 0–21 | active calories `active_kcal`, no fixed maximum | active calories (field map) | — |
| HRV / resting pulse | `hrv_rmssd` / `resting_hr` | `hrv_night` / `lowest_hr_night` | `hrv_night` / `resting_hr` (field map) | — |
| Sleep | `sleep_minutes` against WHOOP's `sleep_need` | `sleep_minutes` against the person's own median | the same as Oura | — |
| Bedtime | sleep `start` → `bedtime` | `bedtime_start` → `bedtime` | not available through the field map | — |
| Breathing, temperature | `respiratory_rate`, `skin_temp` | `respiratory_rate`, `skin_temp_deviation` | — | — |
| Late training | workouts with strain 8+ (`workout_strain`) | not counted | not counted | — |

Every input comes from the **same source as the score** (and the same route when that route has the metric), so a
morning is never stitched together from two devices. The food diary is the only exception: it has no device. A
metric in `hide` is left out of the cards as well. If several scores exist, the most recent morning wins, and on a
tie WHOOP, then Oura, then Garmin. Within one score, the source is chosen by `prefer`, then by the number of rows.

Oura's `bedtime_start` follows the same documented `sleep` model as `bedtime_end`. Check it against the Oura app
once (`bedtime` card) when connecting. Garmin's Body Battery, HRV and bedtime come only through the field map the
agent writes from `garmin inspect` ([garmin.md](garmin.md)). So with Garmin, late bedtime, temperature and late
training are skipped, and the page says so.

## What each card does

- **Charge.** This morning's score as the device measured it. Nothing is subtracted from it: a share of a nonlinear
  score is not a reserve of strength. Today's load so far is placed among the final load of comparable days: the
  finished days of the last 90 (never today) whose morning fell in the same vendor zone. If fewer than 10 match, or
  the vendor has no verified zones, all of those days are used, and the page says which. Fewer than 10 days → no
  typical value.
- **What is different today.** The score against the 28 days before (needs 14). Each input this morning is ranked
  among the same 28 days. «Unusual» means beyond at least ¾ of them; the three most unusual are shown. Only inputs
  that were actually compared (at least 14 days) can be called usual; a missing one is not mentioned.
- **What goes with the morning score.** Over the last 365 dates (today included), the mean score on mornings after
  a factor against mornings without it, with a Welch 95% interval of the difference. The factors:

  | Factor | Rule | When it is skipped |
  | --- | --- | --- |
  | Short sleep | WHOOP: at least 60 min below the sleep need; others: at least 60 min below the person's median | no sleep data |
  | Late training | a training (WHOOP strain 8+) ending at 20:00 or later | not WHOOP: MEALTH has no training intensity |
  | Heavy / active day before | load in the top quarter of the period | no load |
  | Late bedtime | at least an hour after the median bedtime | no bedtime |
  | Ate over | the day before: eaten above the person's `target_kcal`, or, without one, above the calories spent by the energy balance; complete diary days only | no complete diary days |
  | A habit from the day journal (one row each) | marked on the day before in «Журнал дня»; only kept days count | never marked in the period: no row |

  The page lists every skipped factor and why. Each factor also carries `today`: whether this morning comes after it
  (true / false, or null when it is not known yet).

## The day's tiles above them

«Сегодня» opens with up to four tiles: the morning score, sleep, load (WHOOP strain on its 0–21 scale; without WHOOP,
steps, or else active calories) and food. Each is a number over a line: the band is the person's own usual range, the
25th to 75th percentile of the 28 days before that day (needs 7), the dot is the day's value (hollow when the latest
value is from an earlier day), the tick is the food target. Everything is drawn in the page's one accent colour; only
food over its target takes the flag colour. Vendor zones are named in words only («WHOOP green zone», «“good” on the
Oura scale»), never as traffic-light colours, and the tiles give no advice about the day. «Charge» follows the same
rule: the battery and the load line are in the accent, the zone is a word.

## The day journal and «From your own data»

«Журнал дня» sits under the day's tiles: eight habits (`alcohol`, `late_meal` after 21:00, `late_caffeine` after
14:00, `screen_in_bed`, `nap`, `sauna`, `stress`, `ill`), one tap each, for yesterday or today; until 15:00 in the
person's time zone it opens on yesterday. Days up to 14 back can be marked. `scripts/mealth/journal.py` keeps them
in `data/journal.json` (0600, written atomically under a lock; the demo uses `data/demo-journal.json`), served at
`GET/POST /api/journal`.

- **A day counts only once something is marked**, «none of these» included. A day with nothing marked is unknown,
  never «no habit», and stays out of both groups.
- A habit of day D goes with the score of the morning D + 1, by the same Welch comparison and the same 10/10 minimum
  as the other factors. A habit never marked in the period gets no row. Until a single evening is kept, the card says
  that habits appear once the person starts marking them.
- **«From your own data»** under the day's line on «Сегодня» lists only factors with `today: true` and a clear
  difference (lower or higher), as facts about the person's own days: «Вчера: ужин после 21:00 — после таких дней
  твоя готовность в среднем на 4,6 балла ниже (68,0 против 72,6)». Unclear and too-small comparisons say nothing
  there, and nothing tells the person what to do.
- The marks are the person's own report. The agent never marks the journal for them.

## Rules that keep it honest

- Day labels: the score, sleep, sleep need, bedtime and the training before the night belong to the morning they
  end on. The day's load belongs to its own day. A training is bound to the next night itself: from noon of the day
  before to that night's sleep onset. There is no fixed 04:00 cut, so a clock change does not move it.
- The verdict (lower / higher / unclear) comes from the exact numbers. The page rounds to one decimal and shows more
  decimals only when a bound would otherwise land on the wrong side of zero. Fewer than 10 days in either group →
  «too little data».
- WHOOP's sleep need is WHOOP's own number: baseline + sleep debt + recent strain − recent naps.
- WHOOP strain is final only once its cycle has ended. A running cycle whose night has not ended yet is left out
  rather than labelled with the wrong day.
- Wording is about association, never cause: factors come together, neighbouring days are alike, and several
  comparisons are made, so the intervals are approximate. No medical conclusions. The page is in Russian and
  English.
