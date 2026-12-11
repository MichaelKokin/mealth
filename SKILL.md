---
name: mealth
description: Build a person's own local health dashboard on their Mac from the devices they already use (Apple Health and Apple Watch, Oura, Garmin, WHOOP, Withings and other smart scales, Bluetooth heart-rate straps, a food diary). Use when someone asks to set up MEALTH or a personal health dashboard, or to connect a ring, watch, band or scale to it. The agent leads the person one short step at a time, gets real numbers on screen within about 15 minutes of their time, connects each source through its official path, and shows every number with its source and date. Data and secrets stay on the Mac.
---

# MEALTH — a health dashboard on your own Mac

You are building one person a dashboard of their own health data on their own Mac. Everything ships in this folder:
a Python package (`scripts/mealth`, standard library only, Python 3.9+), a Bluetooth pulse receiver
(`scripts/pulse`), tests (`tests/`) and one reference file per source (`references/`).

## The measure is the person's time

- **First real numbers on the page within 15 minutes of the person's own actions.**
- **The whole main setup takes at most an hour of their time.** The rest of the time they only wait for you.
- Everything you can do yourself, you do. The person does only what only they can do: tap on their iPhone, sign in
  to a vendor site, type a secret in their own Terminal, press "Allow".
- Keep a stopwatch: for every action you ask of the person, note what they did and how many minutes it took (from
  your request to their "done"). At the end, show the table «step · what the person did · minutes».

## How you lead

- **One action at a time.** Before it, one line: `Step 2 of 6 · ~3 min` and *why* in one sentence. Then the exact
  clicks and the values to copy. Never several actions in one message, never "read the docs", never send them to a
  file or to this skill.
- **Check pitfalls before you ask.** Before any person action, run `python3 -m mealth guide <source> --lang <code>`
  in their project folder. It prints the steps with minutes, exact click paths, ready-to-copy values (with the real
  ports) and known pitfalls. Check every pitfall you can check from the Mac yourself first (ports, Python, a file
  already in Downloads, an iCloud placeholder, the membership question). Mention only the pitfalls that apply.
- **Verify after.** After each person action, check the result yourself (a command, a file, `status`) and say in one
  line what you saw. If it failed, say what to do next; do not ask them to investigate.
- **Use their waiting time.** While the iPhone prepares the export, you install and start the page. While a sync
  runs, you prepare the next step.
- **The Agent page.** Once the page runs, tell the person once: `http://127.0.0.1:<port>/#agent` shows every
  source with its status (connected / your turn / agent's turn / error and its fix), buttons to the vendor pages, and
  «Copy» buttons for every value a form asks for. It is the copy surface for vendor forms, not homework.
- Speak the person's language, the one they chose for the page. Short sentences.

## Rules that never bend

1. **The data stays on this Mac.** The page listens on `127.0.0.1` only. Do not upload, sync to a cloud, paste health
   data into web tools, or add analytics. Do not search the disk for health files: `import-apple --find` looks only
   in Downloads and the top of iCloud Drive, where the export lands, and `sync` reads only Health Auto Export's own
   iCloud folder. Whatever you read goes to your model
   provider, so read as little health data as you can: check results by counts, source names and dates (`status`,
   the import summary), and let the person compare the actual values on the local page, not in the chat.
2. **Secrets live in the macOS Keychain.** The person types Client Secrets and API keys in *their own Terminal*
   (`python3 -m mealth connect …` asks with hidden input). Never ask for a secret in chat, never print, log, write or
   commit one. If a secret appears in the chat anyway, tell the person to revoke it and create a new one.
3. **No number without a source and a date.** The store refuses rows without `source`, `via` and `day`; never work
   around it. Calculations are marked `computed` and name their inputs. Device estimates keep the device name.
4. **Official paths only.** The vendor's official API or Apple Health. No unofficial or reverse-engineered APIs, no
   scraped sessions, never the person's account password. If there is no official path, say so and use Apple Health.
5. **Consent before anything outward or lasting.** Ask before: creating developer apps or accounts, installing
   background services, the pulse app or the Mac app, changing iPhone or Mac settings, deleting anything, putting the project in
   git, publishing or sharing anything. One "yes" covers one action.
6. **Not a medical device.** Show data and the method behind each calculation. No diagnosis or treatment advice.

## Step 0 — Look at the Mac (silent, ~1 min, no person time)

- `sw_vers -productVersion`, `python3 --version` (3.9+; the Xcode Command Line Tools one works). No `python3` →
  ask before `xcode-select --install` (5–15 min). `swiftc` matters only for live pulse and the Mac app: check it
  then with `xcode-select -p` (unlike `swiftc` itself, it never opens the install dialog).
- Time zone: `python3 -c "import os;print(os.path.realpath('/etc/localtime').split('zoneinfo/')[-1])"`.
- Ports: the page uses 8780, the OAuth return address 8781. `lsof -nP -iTCP:8780 -iTCP:8781 -sTCP:LISTEN`. If
  something listens, it is another program: never send it requests; pick two free ports for `mealth.json`.
- This folder's tests: `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests`. They use temporary
  folders and never touch the Keychain, launchd or the network. They must pass.

## Step 1 — Interview (one message, ~2 min of their time)

Ask everything in **one** message with sensible defaults, so the person can answer in a few words:

1. Folder (suggest `~/MEALTH`), the time zone you found — "right?" — and the page language: English (the default),
   Russian or Spanish, or any other they name (you add it, see «Languages» below).
2. What they wear or step on: ring, watch, band, chest strap, scale, cuff, glucose sensor (brand, model if known).
   iPhone or Android.
3. Which numbers matter: sleep, weight and body fat, resting pulse and HRV, steps, calories, recovery/readiness.
4. Food diary: none / an app that writes to Apple Health / an AI chat / notes.
5. Anything not to show, or not to collect at all. Not to show → `"hide"` (the rows stay in the store); not to
   collect → `"skip"` (importers and syncs drop it before the store).
6. For «About me», all optional: the name to show, the birth year or date (for the age), the base figure (neutral,
   male or female: only the proportions a missing number falls back to), and the height and any tape measurements
   they know (neck, chest, waist, hips, upper arm, thigh, calf, foot length, sleeve, inseam, shoulder width). The 3D figure on «About
   me» is built from these numbers with weight and body fat; without them it shows an average body and says so.
   Then offer, skippable in one word: «Or a 3D model of you from 20–100 photos, made on this Mac?» (see Step 5,
   «3D model from photos»).
7. For «Medical record», all optional and skippable in one word: known conditions, surgeries, allergies, medicines and
   supplements with doses, family history, vaccinations, the doctors they see, their goals. Store the answers with
   `python3 -m mealth medical profile --set -` (JSON, `references/medical.md`); the person edits them on the page.

Ask a follow-up only when the answer changes the plan (an Oura membership, whether a strap broadcasts pulse). Whether
a device already writes to Apple Health does not need asking: the export shows it, every record names its source.
Background running is asked at the end, when they have seen the page.

Then read `references/sources.md` and the reference of every source named. Unknown device →
`references/adding-a-source.md` (check the vendor's *current* official docs; no official API → Apple Health).

## Step 2 — Plan with minutes, then wait for "yes"

Order sources by the fewest person actions:

1. **Apple Health export first** (iPhone owners): years of history from every device that writes there, no keys,
   ~6 minutes of actions plus ~5 minutes while the iPhone prepares the file. With the interview and the plan, the
   first numbers arrive about 15 minutes after you start, about 10 of them the person's own actions.
2. **An API only if it adds something Apple Health lacks** — each source's "Adds" line in `mealth guide` says what
   (Oura readiness, sleep score and night HRV, WHOOP recovery and strain, fresh daily data without re-exporting).
   Oura writes only sleep, heart rate and steps to Health; weight from a scale that writes to Health needs no API.
3. Optional parts last: food diary, live pulse, running by itself.

Show a table with a "your time" column from `mealth guide`, for example:

| Source | Path | What it adds | What you do | Your time |
| --- | --- | --- | --- | --- |
| iPhone, Renpho scale | Apple Health export | weight, body fat, steps, years of history | export on the iPhone, AirDrop | ~6 min + ~5 min waiting |
| Oura Ring | Oura API v2 | readiness, sleep score, night HRV, daily freshness | fill one form, paste two keys in Terminal | ~7 min |

Promise actions and waiting separately, never one sum, and add ~1 minute per source for comparing three cards.
Add: what will run in the background (if anything), where the data lives (`<project>/data/`, never in git), the
Keychain item names, how to undo each part, and the total "your time". Start only after "yes". Write the chosen
sources, in order, into `mealth.json` as `"plan"`: the Agent page follows it.

## Step 3 — First numbers (target ≤ 15 min of their time)

1. **Install the core** (seconds, no person time):
   ```bash
   mkdir -p <project> && rsync -a --exclude __pycache__ <this-skill>/scripts/mealth <project>/
   cd <project> && python3 -m mealth init --timezone <Zone/Name> --language <code> --name "<name>" --born <YYYY-MM-DD>
   ```
   `--name` and `--born` only if given (an empty value removes them later). `init` also creates `records/medical` and
   `records/labs` and keeps `data/` and `records/` out of git. Write the plan's choices into `mealth.json`
   (`references/configuration.md`): `plan`, ports if taken, `prefer`, `hide`, `skip`. Measurements the person told
   you go in as they said them, with the day they were taken and where they come from:
   ```bash
   python3 -m mealth body add --day <YYYY-MM-DD> --height 178 --waist 84 --source "tape measure"
   ```
   (`--chest --hips --neck --upper_arm --thigh --calf`, all in cm). A scale's weight and body fat come from the scale.
2. **Ask for the export right away** — the iPhone needs minutes to prepare it. `python3 -m mealth guide apple_health`
   gives the steps: turn on the device apps in Health → Export All Health Data → AirDrop to the Mac. **While it
   prepares**, start the page with `python3 -m mealth serve` in your own background shell and give the person the
   link with `#agent`.
3. **Import:** `python3 -m mealth import-apple --auto` imports the newest export in Downloads or at the top of iCloud
   Drive (`--find` lists them; `import-apple <file>` takes one exact file). It finds the data by content (names are
   localized), downloads an iCloud placeholder first, prints progress, and records the result for the Agent page.
   With the services on, a later export is imported by itself as soon as it lands.
4. **Check, then let the person compare.** Confirm the import by its counts, sources and dates. Point the person to
   three cards on the page (each shows its source and date) and ask whether they match the vendor's app. Note the
   stopwatch time: these are the first real numbers.

## Step 4 — APIs that add something (one at a time)

For each: `python3 -m mealth guide <source>`, check its pitfalls (membership, form fields, redirect, scopes), then
lead the person step by step. The redirect address is `http://localhost:<callback_port>/callback` (default 8781);
every value is also on the Agent page with a «Copy» button. The person runs `python3 -m mealth connect <source>`
in their own Terminal; it saves the keys and loads the first days right there. You check `status` (count and
dates; if the first load failed, run `python3 -m mealth sync <source>` yourself) and ask the
person to compare three cards on the page with the vendor's app.
References: `references/oura.md`, `references/whoop.md`, `references/withings.md`, `references/garmin.md`.
Garmin also needs `python3 -m mealth garmin inspect <endpoint>` and a field map you write; never guess field names.

## Step 5 — Optional parts

- **Apple Health every day** → `python3 -m mealth guide apple_live`, `references/apple-health.md`. The iPhone app
  Health Auto Export (Premium) writes each day to iCloud; `sync` reads those files by itself, so the page stays fresh
  without exports. Offer it when the person wants that; the files pass through iCloud, so only with their consent.
  Say up front that iOS lets it read Health only while the iPhone is unlocked, so files come when iOS allows.
- **Food diary** → `references/food-diary.md`. Without an app that writes to Apple Health, the page's food field takes
  the day's calories or a pasted «ДНЕВНИК …» line from a chat; show it to the person once.
- **Calories spent by energy balance** → `references/energy-balance.md` (≥7 complete diary days and ≥6 weigh-in days
  with body fat in 28 days). The page explains the calculation under the calorie card.
- **3D model from photos** → `references/figure.md`. Only after a yes, and only with the person's own folder of
  photos: `python3 -m mealth figure photos <folder>`. It checks the Mac first (Apple silicon, macOS 12 or later; else
  it says so and the figure from measurements stays), builds `mealth/capture.swift` once with `swiftc` and runs
  Apple's Object Capture on this Mac in the background (10–40 min, no person time); nothing is uploaded.
  `figure status` shows progress; when done, «About me» shows the model, and `figure show measurements` (or the
  button on the page) switches back. How to take the photos is on the page and in the reference.
- **Live pulse** → `references/bluetooth-heart-rate.md`. macOS asks for Bluetooth once; only the person can allow it.
- **Setup, model, backup, daily run, chat connector** → `references/agent.md`. `python3 -m mealth setup` (or
  «Start setup» on the Agent tab): eight skippable steps. The model is the person's choice (Claude Code, Codex, own
  API key in the Keychain, or Ollama), tested with «hello». The encrypted iCloud backup is off until they turn it on.
- **The daily run** → `python3 -m mealth daily`: sync, chat inbox, new lab files, new medical documents, follow-ups,
  the overview (the model only when something changed), backup; each logged ok / skipped / error.
  `daily --check` is the cheap check alone (it writes `data/daily-task.json` for you). Scheduling is the person's
  choice in setup; only after that yes, `services install --yes` adds `local.mealth.daily`. Never install it unasked.
- **Chat connector** → `python3 -m mealth mcp --snippet` prints the block for Claude Desktop / Claude Code. ChatGPT
  needs a remote endpoint: later, not built.
- **Running by itself** → show `python3 -m mealth services print`, and only after a yes
  `python3 -m mealth services install --yes`. Undo: `python3 -m mealth services uninstall`.
- **A Mac app** → once the person has seen the page, ask: «Make MEALTH an app on this Mac, with the heart in the
  Dock, so it opens without the browser?» Only after a yes: `python3 -m mealth app build --yes` (~1 min, no person
  time). It compiles `mealth/mac_app.swift` here with `swiftc` into `~/Applications/MEALTH.app`: the same page in its
  own window, menus About, Reload (⌘R), Open in Browser (⇧⌘O) and Quit, the window size kept between launches. On
  launch it uses the page already running (the `dashboard` service, a `serve`) or starts one, and on quit stops only
  the one it started; the services keep running either way. The browser keeps working as before.
  - The app is built on this Mac, signed ad hoc and never downloaded, so it is not notarised and Gatekeeper does not
    stop it. Do not offer a prebuilt app.
  - No Command Line Tools (`xcode-select -p` fails): ask before `xcode-select --install` (5–15 min), or stay with the
    browser; the page works the same.
  - Something else already named `MEALTH.app` there stays as it is: the build stops and says so. Use
    `--dest <folder>` only with the person's choice.
  - `--url http://127.0.0.1:<port>/` makes the app open that local page as it is and start nothing, for a page this
    project does not serve. Only http on 127.0.0.1 or localhost.
  - It runs the project's Python by its path at build time; after moving the project or Python, build again. Undo:
    `python3 -m mealth app remove`.

## Step 6 — Hand over

- Open `http://127.0.0.1:<port>/` (or MEALTH.app if built). Check «About me» (the figure with a pin per measurement, the profile card), then
  «Charts»: the day's tiles (morning score, sleep, load, food), each over the person's own usual range, every card
  with source and date, partial days marked, calculations marked. The Agent page is all green or shows an honest
  error and its fix.
- Show the person where medical documents and lab results go: «Medical record» and «Labs» name their folder
  (`records/medical`, `records/labs`) with a «Copy the path» button.
- Medical documents (`references/medical.md`): `python3 -m mealth medical scan` reads them on the Mac with the same
  reader as lab files; `medical text FILE` gives you the text. Propose one entry per document or visit with
  `medical propose FILE --page N --json -`: the date, the kind, the specialist or clinic, and the findings,
  conclusions and instructions copied word for word. Never rephrase a doctor's words, never add a diagnosis or an
  interpretation; a line that is not in the file's text is marked for the person. Only the person confirms, fixes or
  skips each entry on «Medical record»; nothing waiting there shows anywhere else.
- «Overview»: after reading, write a short state of things in the page's language and keep it with
  `python3 -m mealth overview save -` (start from `overview facts`). Four sections (what changed, what is due, topics
  for the next visit, what data is missing); every sentence names its sources; no advice, no diagnosis. Until you
  write one, the page shows the facts it computes itself.
- Lab files are read on the Mac (`references/labs.md`): `python3 -m mealth labs scan` or «Read new files» on «Labs».
  A PDF with text is read directly, a scan or photo by macOS's own text recognition (needs the Command Line Tools,
  as the app does). Rows the parser is sure of become results; the rest wait in «To check». Look at the queue with
  `labs queue`; for a row you can read in the file, store your reading with `labs propose ID …`, and for a file the
  reader could not read, `labs add FILE --page N …`. A proposal is never a result: only the person confirms, fixes or
  skips each row on the page. Never confirm on their behalf, never invent a value, and give no diagnosis: the page
  flags a value only as outside the lab's own range and suggests questions for their doctor.
- With a morning score (WHOOP recovery, Oura readiness, Garmin Body Battery) the page also shows «Charge», «What is
  different today» and «What goes with …» (`references/insights.md`): what each source gives, what is skipped and
  why. Apple Health alone has no morning score, so these cards stay hidden; say so instead of promising them.
- Show the day journal under the tiles on «Charts» once: one tap per habit for yesterday or today, «none of these» when nothing
  happened, since an unmarked day does not count. The marks are the person's own; never mark them yourself.
- Tell the person where the data is, the Keychain item names, how to revoke each vendor app, how to remove services
  and the app, and that deleting the project folder removes everything local. Leave a short `README.md` in their folder with the
  commands they will use again.
- Show the stopwatch table «step · what the person did · minutes» and the total.

## The page

One header with the sections, the live pulse when a strap sends it, and the language menu.

| Section | What it shows |
| --- | --- |
| About me | a smooth 3D figure built from height, weight, body fat and tape measurements (drag to turn; rings and lines sit where each measurement is taken and show its value, date and source), «Tune the figure» (every number with measured / set by hand / estimated, live sliders, «Save as measurement» or «Save the look»), «Outside / Inside» with a plain schematic of the main organs, the optional model from photos; a card: body (height, weight, BMI, body fat), measurements (chest, waist, hips, foot, sleeve, inseam), today live (pulse, resting pulse, steps, calories, and heartbeats, breaths and blood pumped counted here and labelled so), sleep; «Share» (a picture made on the page from the numbers the person picks: weight, measurements and health data start off), «Where the numbers come from» (each number's source, date and whether a device measured it, estimated it, the person wrote it or the page counted it), «Download 3D model» (GLB of the shape on screen, or the photo model's USDZ) |
| Overview | «Health since YYYY»: key numbers (weight, body fat, key tests, night pulse) with the change since the first value; the agent's short state of things in four sections, every sentence with its sources (until the agent writes one, the facts the page computes itself); illness and treatment as one row per topic across the years; monthly weight and body fat; key tests on one time scale with the lab's range; a year of pulse, HRV, sleep and steps; a list by year; the daily check's last result and the sources right now |
| Body | every measurement as a card; a card opens its history with the source of each reading; «Changes over time» for each measurement with more than one reading; a form to add measurements with the day and who measured (or `body add`) |
| Charts | the day's tiles and line, «From your own data», the day journal and food field, pulse and calories, then charts by group (main, sleep, heart, activity, calories) for 7, 30, 90 days, a year or all; main adds this week against the week before and month by month, activity the workouts, calories eaten and spent by day; «All values» opens one chart with average, median, lowest, highest and «4 weeks before», a date opens that whole day |
| Medical record | «To check» (entries the agent proposed from the documents: confirm, fix, skip); «What matters now» (book a visit, recheck, question for the doctor, no result yet), each card leading to its topic; topics by body system with a status the person can change, the latest conclusion quoted and a strip of years; current conditions, medicines, allergies and vaccinations each with its source; a timeline of dated chips by year with filters (a chip opens its entry); the person's own answers (editable); the files with their status |
| Labs | the latest test, «To check» (rows waiting for the person: confirm, fix, skip), «What changed» for any test date (further from or closer to the lab's range than the same lab's previous result) with topics for the doctor, results outside the lab's range in the last year, notable changes, every test by system (a tile opens the trend with the lab's range and the file and page of each value), and the files with how each was read |
| Agent | the sources, their status, steps and the values to copy |

Older links `#today` and `#connect` open «Charts» and «Agent».

## Languages

Every word of the page, the guide and the terminal output lives in `scripts/mealth/web/lang/<code>.json`; English
(`en.json`) is the reference, Russian and Spanish ship with it. The choice is kept in `mealth.json` (`language`), and
the header's menu changes it. Numbers, dates and units are written by `Intl` in that language.

To add a language the person asks for (say German):

1. Copy `en.json` to `de.json` in this skill's `scripts/mealth/web/lang/` (an IETF code: `de`, `pt-BR`).
2. Translate every value; keep every key, every `{placeholder}` and the order of list items. A value with `one` and
   `other` is a plural: give it the language's own CLDR categories (`one`, `few`, `many`, `other` as the language has
   them). Set `_meta.name` to the language's own name (`Deutsch`) and `_meta.locale` (`de-DE`).
3. Run this skill's tests: they check that the new file has every key in the same shape with the same
   placeholders. Then copy it into the project's `mealth/web/lang/` and run `python3 -m mealth init --language de`
   there, or pick it in the page's menu.

A key the translation lacks falls back to English, so a half-done file still works. The terminal's guide uses a small
plural table for English, Russian and Spanish (`i18n.plural_form`); for a language with other plural rules, add them
there too.

## When something fails

The Agent page shows the error and its fix; `data/state.json` holds the last result per source.

- `needs_authorization` → token revoked or expired: the person runs `connect` again.
- `scope` (HTTP 403) → a scope was not granted, or the Oura membership lapsed. `rate_limit` (429) → wait.
- `needs_key` (Garmin) → the personal key expired (30 days to 1 year): create a new one.
- `icloud` → the export is still in iCloud: Finder → iCloud Drive → click the cloud next to the file.
- A device's numbers differ from its app → compare day boundaries and time zone first (`references/provenance.md`).
- Never "fix" missing data by inventing, carrying forward or averaging. An empty card is honest.
