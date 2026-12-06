# Provenance: every number has a source and a date

This is the rule that makes the dashboard trustworthy. It is enforced in code (`mealth/store.py`), not only in the
page.

## Every row carries

| Field | Meaning | Example |
| --- | --- | --- |
| `metric`, `value`, `unit` | what and how much | `resting_hr`, 52, `bpm` |
| `day` | the calendar day it belongs to, in the person's time zone (sleep → the day they woke up) | `2026-12-05` |
| `time` | the exact moment with its time zone, when known | `2026-12-05T07:12:00+01:00` |
| `source` | who measured or wrote it: the device or app | `Oura`, `Renpho`, `Food diary` |
| `via` | how it reached this Mac | `Oura API v2`, `Apple Health export 2026-12-01` |
| `kind` | `measured`, `reported` (a person or app wrote it down), `computed` (MEALTH calculated it), `profile` (an account setting with no measurement time) | `measured` |
| `fetched_at` | when MEALTH received it | `2026-12-05T08:00:03+00:00` |
| `note` | optional | `final` |

The store refuses a row without source, via, day, unit or a finite value, with an unknown kind (an absent kind
means `measured`), a day more than one day ahead, or a time without a time zone. One bad row stops the whole batch;
nothing is silently fixed.

## Rules for agents

- Never type a number into the store or the page by hand to "fill a gap". A missing day stays empty.
- Never merge two sources into one number. Steps from the iPhone and from a watch are two rows; `prefer` picks which
  one is shown, and the page lists the others under it.
- Computed numbers say so on the page and name their inputs.
- When the person asks "where does this number come from", answer from the row: source, via, day/time, fetched_at.
- Units are converted only by a fixed, documented factor (Withings 10^unit, kJ → kcal, seconds → minutes, m → cm).
  An unknown unit is counted and skipped, never guessed.

## On the page

A card is drawn only with its provenance line: source · via · date (and time). Clicking a card opens the table of
recent values, every row with its source. Demo rows say "demo" in both source and via.
