# Apple Health (Apple Watch, iPhone and every app that writes to Health)

There is no official way to read Apple Health from a Mac: HealthKit runs on iPhone, iPad, Apple Watch and Apple
Vision Pro (developer.apple.com/healthkit, checked 2026-12-06). The general path is the export file.

## Export (the person does this on the iPhone, ~5 minutes)

`python3 -m mealth guide apple_health` prints these steps with minutes and pitfalls; the Agent page shows them too.

1. Health → profile picture → Apps → each device's app → turn its data on (otherwise the export lacks it).
2. Health → profile picture → **Export All Health Data** (the last button of the profile page; labels are translated
   on an iPhone in another language) → Export. The iPhone prepares the file for 1–10 minutes, 100 MB – 2 GB.
3. In the Share sheet: AirDrop → the Mac. The file lands in `~/Downloads`. If AirDrop does not see the Mac: on the
   Mac, Control Center → AirDrop → Everyone for 10 minutes. Fallback: Save to Files → iCloud Drive
   (`~/Library/Mobile Documents/com~apple~CloudDocs/` on the Mac).

`python3 -m mealth import-apple --find` lists `.zip` files from the last 14 days in exactly those two places (no
wider search), with size, date and whether the file is still only in iCloud. The import recognises the export by its
content (`<HealthData`), not by file names, which are localized. A file that is only an iCloud placeholder is
downloaded first (`brctl download`); if it does not arrive, the Agent page says what to click.

Then: `python3 -m mealth import-apple "<path>/export.zip"`. Re-importing the same or a newer file is safe: rows are
keyed by metric, day, time and source, so nothing doubles.

`python3 -m mealth import-apple --auto` imports the newest export in those two places, once: a file already imported
(same size and time) is left alone, and with nothing there it prints nothing. That is what the background job runs:
`services install --yes` (only after the person agrees) adds `local.mealth.apple`, which watches Downloads and the top
of iCloud Drive and imports a new export as soon as it lands. Other folders: `"sources": {"apple_health": {"places":
["~/…"]}}`. To watch one exact file instead, set `"sources": {"apple_health": {"export_path": "<absolute path>"}}`.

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
| SleepAnalysis stages (AsleepCore, AsleepDeep, AsleepREM, Awake) | `sleep_light`, `sleep_deep`, `sleep_rem`, `sleep_awake` | the same way, each stage on its own; only from devices that tell the stages apart |
| Workout | `workout_minutes`, `workout_kcal`, `workout_km` | one row each at the workout's end, the activity type in the note; energy and distance from the attributes or `WorkoutStatistics` |

Each row's `source` is the record's `sourceName` (for example "Oura", "Renpho", "Garmin Connect", the watch's name),
and `via` is "Apple Health export YYYY-MM-DD" with the export date. Values in units the importer does not know are
counted under `unknown_unit:…` in the result and skipped, never guessed.

## Things to tell the person

- The export is a snapshot: the page is as fresh as the last export, unless Health Auto Export sends the days
  after it (below) or an API does.
- Several sources often write the same thing (iPhone and watch steps). They stay separate; choose with `prefer`.
- A device's app decides what it writes to Health. Check on the iPhone: Health → profile → Apps → <app> → which
  types are turned on. Body fat must be on for the energy balance.

## Every day: Health Auto Export (`apple_live`)

Apple gives no way to read Health from a Mac every day. The iPhone app Health Auto Export can: an automation writes
the day's data as JSON to iCloud Drive (files named like `HealthAutoExport-2026-12-05.json`). Automations need its
Premium plan ($6.99 a year or $24.99 once, US prices; Basic has none), and the files pass through iCloud, so offer it
when the person wants Apple data fresh without exports, and only with their consent. `python3 -m mealth guide
apple_live` prints the steps with the app's own labels (Export → Automated → New Automation; Automation Type iCloud
Drive, Data Type Health Metrics, Export Format JSON, Export Version 2, Summarize Data on, Time Grouping Days, Date
Range Day), checked against help.healthyapps.dev and in the app on 2026-12-08.

**Why files come late.** Apple lets no app read Health while the iPhone is locked, so the app exports only while the
iPhone is unlocked and iOS gives it background time ("a desired background cadence, not a guaranteed schedule").
Its help asks for Background App Refresh on, Low Power Mode off and the app left open (not swiped away). For a
reliable daily run: Enable Reminders → Every Day (the notification's Open & Sync runs it in one tap), or a Shortcuts
Time of Day automation with Run Automation, which still needs the iPhone unlocked at that moment. Missed days:
Export Existing Data → Manual Upload → Begin Export.

- **Where MEALTH reads:** the app's own iCloud folder, one subfolder per automation
  (`~/Library/Mobile Documents/iCloud~com~ifunography~HealthExport/Documents/<automation>/`, shown as iCloud Drive →
  Auto Export), and nothing else.
  Other folders: `"sources": {"apple_live": {"folders": ["~/…"]}}`. `"enabled": false` turns it off.
- **When:** `python3 -m mealth sync` reads it whenever that folder exists (also `sync apple_live` alone); the `sync`
  service does it every 15 minutes. Each file is read once per version (its time and size are kept in
  `data/apple-live.json`), so iCloud may move old files off the Mac. A new file that is still only in iCloud is
  asked for (`brctl download`) and read on the next run. The app writes a day's file again later; the new version
  replaces what the old one gave, and a row it no longer has (a device since merged into `Apple Health`) is removed.
- **Devices merged by the app:** with Summarize Data on, the app asks Apple Health for totals across devices and names
  them "Apple Watch|iPhone". Such a metric becomes one stream, source `Apple Health`, with the devices in its note.
  Use Time Grouping **Days**: each number is then Apple Health's own day total, the one the Health app shows. With
  Minutes the app adds up minute totals, and on a real day that gave 22,907 steps where the Health app showed 20,000.
  Without Summarize Data each device keeps its own row, as in the export.
- **Unfinished days:** a file written before its day ended marks that day `day not over`; the next file of that day
  replaces the numbers and clears the mark. Charts leave such a day out of averages.
- **Read:** `step_count`, `active_energy`, `basal_energy_burned` (sums); `heart_rate` (the minute averages),
  `resting_heart_rate`, `heart_rate_variability` (SDNN), `respiratory_rate`, `blood_oxygen_saturation` (means);
  `weight_body_mass`, `body_fat_percentage`, `lean_body_mass`, `body_mass_index`, `height`, `waist_circumference`
  (every reading with its time); `sleep_analysis` (the nightly summary: hours asleep, on the day of waking). Other
  metrics are ignored; an unknown unit is counted, never guessed. `via` is "Health Auto Export YYYY-MM-DD", the day
  the file was written.
- The Agent page shows when the last file came and warns after two days without one.
