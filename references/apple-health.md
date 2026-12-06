# Apple Health (Apple Watch, iPhone and every app that writes to Health)

There is no official way to read Apple Health from a Mac: HealthKit runs on iPhone, iPad, Apple Watch and Apple
Vision Pro (developer.apple.com/healthkit, checked 2026-12-06). The general path is the export file.

## Export (the person does this on the iPhone, ~5 minutes)

`python3 -m mealth guide apple_health` prints these steps with minutes and pitfalls; the Connect page shows them too.

1. Health → profile picture → Apps → each device's app → turn its data on (otherwise the export lacks it).
2. Health → profile picture → **Export All Health Data** (the last button of the profile page; labels are translated
   on an iPhone in another language) → Export. The iPhone prepares the file for 1–10 minutes, 100 MB – 2 GB.
3. In the Share sheet: AirDrop → the Mac. The file lands in `~/Downloads`. If AirDrop does not see the Mac: on the
   Mac, Control Center → AirDrop → Everyone for 10 minutes. Fallback: Save to Files → iCloud Drive
   (`~/Library/Mobile Documents/com~apple~CloudDocs/` on the Mac).

`python3 -m mealth import-apple --find` lists `.zip` files from the last 14 days in exactly those two places (no
wider search), with size, date and whether the file is still only in iCloud. The import recognises the export by its
content (`<HealthData`), not by file names, which are localized. A file that is only an iCloud placeholder is
downloaded first (`brctl download`); if it does not arrive, the Connect page says what to click.

Then: `python3 -m mealth import-apple "<path>/export.zip"`. Re-importing the same or a newer file is safe: rows are
keyed by metric, day, time and source, so nothing doubles.

To re-import automatically whenever the person replaces the file, set
`"sources": {"apple_health": {"export_path": "<absolute path to export.zip>"}}` in `mealth.json`; the `services`
command then installs a launchd job that watches that file (only after the person agrees).

## What is imported

| Apple type | Metric | Per day |
| --- | --- | --- |
| StepCount | `steps` | sum per source |
| ActiveEnergyBurned, BasalEnergyBurned | `active_kcal`, `basal_kcal` | sum per source |
| DietaryEnergyConsumed, DietaryProtein | `eaten_kcal`, `protein_g` (kind `reported`) | sum per source |
| HeartRate, RestingHeartRate | `hr_avg`, `resting_hr` | mean per source |
| HeartRateVariabilitySDNN | `hrv_sdnn` (SDNN, not comparable with RMSSD) | mean per source |
| RespiratoryRate, OxygenSaturation | `respiratory_rate`, `spo2` | mean per source |
| BodyMass, BodyFatPercentage, LeanBodyMass, BodyMassIndex, Height, WaistCircumference | `weight`, `body_fat`, `lean_mass`, `bmi`, `height`, `waist` | every reading with its exact time |
| SleepAnalysis (asleep stages only) | `sleep_minutes` | per source, to the day you woke up; overlaps count once, a gap over 90 minutes starts a new sleep |

Each row's `source` is the record's `sourceName` (for example "Oura", "Renpho", "Garmin Connect", the watch's name),
and `via` is "Apple Health export YYYY-MM-DD" with the export date. Values in units the importer does not know are
counted under `unknown_unit:…` in the result and skipped, never guessed.

## Things to tell the person

- The export is a snapshot. Without an API, the page is as fresh as the last export.
- Several sources often write the same thing (iPhone and watch steps). They stay separate; choose with `prefer`.
- A device's app decides what it writes to Health. Check on the iPhone: Health → profile → Apps → <app> → which
  types are turned on. Body fat must be on for the energy balance.
- Third-party apps can push Health data to files automatically (for example Health Auto Export). That would need a
  new adapter, is paid software, and sends data through the app; offer it only if the person asks.
