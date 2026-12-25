# MEALTH — your health dashboard, built by your own AI agent

[Русская версия](README.ru.md)

MEALTH is a skill for Claude Code or Codex. Give it to your agent and it builds you a health dashboard **on your
own Mac** from the devices you already use: it asks what you wear and weigh yourself on, writes a plan, connects each
source through its official path, and shows every number with where it came from and when.

- Oura instead of WHOOP? Garmin instead of Apple Watch? A Renpho scale? The agent adapts to what you have.
- Every number on the page says its source (the device or app), the path it came by, and its date.
- Your data lives in a folder on your Mac and the page runs at `127.0.0.1`; keys go to the macOS Keychain. What
  leaves the Mac: requests to the model you choose, and the encrypted backup to iCloud Drive if you turn it on.
- With WHOOP, Oura or Garmin the page also compares this morning with your own past days: the charge, what is
  different today, and what goes with your recovery. These are associations, not causes.
- The page speaks English, Russian or Spanish (a menu in the header), and your agent can add any other language by
  translating one dictionary file.

![About me: a 3D figure from your own measurements next to today's numbers](docs/images/hero.webp)

<sub>All screenshots show demo data: Alex Rowan is a made-up person.</sub>

## A look around

<table>
<tr>
<td width="50%"><img src="docs/images/overview.webp" alt="Overview"><br><b>Overview</b> — years of numbers, visits and lab tests on one page, each line linked to its source.</td>
<td width="50%"><img src="docs/images/body.webp" alt="Body"><br><b>Body</b> — every measurement as a card, with its history and where each reading came from.</td>
</tr>
<tr>
<td><img src="docs/images/charts.webp" alt="Charts"><br><b>Charts</b> — today against your usual days: sleep, heart, movement and food.</td>
<td><img src="docs/images/medical-record.webp" alt="Medical record"><br><b>Medical record</b> — dates and questions from your own documents, gathered for your next visit.</td>
</tr>
<tr>
<td><img src="docs/images/labs.webp" alt="Labs"><br><b>Labs</b> — what changed since the same lab's previous test, against the lab's own ranges.</td>
<td><img src="docs/images/agent.webp" alt="Agent"><br><b>Agent</b> — setup, the model you chose, the daily run, and what leaves the Mac.</td>
</tr>
</table>

<table>
<tr>
<td width="25%"><img src="docs/images/mobile-about.webp" alt="About me in a narrow window"></td>
<td width="25%"><img src="docs/images/mobile-charts.webp" alt="Charts in a narrow window"></td>
<td width="50%"><img src="docs/images/tour.webp" alt="A tour of the tabs"><br>The page also fits a narrow window; on the right, a quick tour of the tabs.</td>
</tr>
</table>

## Give it to your agent

**Claude Code**

```bash
git clone https://github.com/MichaelKokin/mealth.git ~/.claude/skills/mealth
```

Then in Claude Code: *"Set up MEALTH for me"*.

**Codex**

```bash
git clone https://github.com/MichaelKokin/mealth.git ~/.agents/skills/mealth
```

Then in Codex: `$mealth` or *"Set up MEALTH for me"*. Codex also finds skills in a project's `.agents/skills/`.

**Without installing, any agent:** open Claude Code or Codex in the downloaded folder and say *"Read SKILL.md in this
folder and set up MEALTH for me."*

The agent installs the dashboard into a folder of your choice (it suggests `~/MEALTH`), not into the skill folder.

## What it connects

| Device | Path |
| --- | --- |
| Apple Watch, iPhone and any app that writes to Apple Health | Apple Health export; every day with the iPhone app Health Auto Export |
| Oura Ring | Oura API v2 (OAuth) |
| Garmin watches, Garmin Index scale | Garmin Connect Personal API |
| WHOOP | WHOOP Developer API v2 (OAuth) + live pulse over Bluetooth |
| Withings scales | Withings Public API (OAuth) |
| Renpho, Xiaomi / Zepp Life, Eufy and other scales | through Apple Health (no official personal API found) |
| Chest straps and other Bluetooth heart-rate sensors | live pulse, Bluetooth Heart Rate service on the Mac |
| Food diary: an app, an AI chat, notes | Apple Health or daily totals you state |

Details, verified against the vendors' documentation, are in [`references/`](references/). For anything else the
agent checks the vendor's current official docs; if there is no official API, it says so and uses Apple Health.

## What you do and what the agent does

**Your time is the measure.** The first real numbers reach the page after about 15 minutes of your actions; the
whole main setup takes under an hour. The agent leads one step at a time: before each it says "Step 2 of 6 · ~3 min"
and why, after it checks the result itself. It starts with the Apple Health export: years of history, no keys, no
developer sites. It adds an API only when it gives something Health lacks. The Agent page shows each source's
status, buttons to the vendor pages and a «Copy» button for every value a form asks for.

You answer a few questions, sign in to vendor sites, export from the iPhone, type secrets into **your own
Terminal** (never into the chat) and press "Allow". The agent does the rest: installs, configures, syncs, and shows
you three real values from each source to check against the vendor's app.

It asks before anything outward or lasting: creating developer apps, installing background services or the Mac
app, changing settings, deleting, publishing.

The page opens in the browser at `http://127.0.0.1:8780/`, or, if you like, as **MEALTH.app** with its own window and
the heart in the Dock: `python3 -m mealth app build --yes` compiles it on your Mac from `scripts/mealth/mac_app.swift`.
It is built locally and never downloaded, so it is not notarised and needs no Gatekeeper exception.

## Requirements

- macOS with Python 3.9 or newer (the one from Xcode Command Line Tools is enough). Standard library only: nothing
  to install from the internet.
- For APIs: a free developer app or personal key at the vendor (the agent tells you what to click).
- For live pulse: Xcode Command Line Tools (`swiftc`) and a device that broadcasts standard Bluetooth heart rate.
- For the Mac app: Xcode Command Line Tools (`xcode-select --install`). Without them the page works in the browser.

## The page

| Section | What it shows |
| --- | --- |
| About me | a 3D figure built from your height, weight, body fat and tape measurements (not a photo), an «Inside» view with the main organs as a plain schematic, and a card with your body, measurements, today live and sleep; share a picture of the numbers you choose, see where each number comes from, download the figure as a 3D model. Optionally, a 3D model from your own photos, made on your Mac with Apple's Object Capture |
| Overview | «Health since YYYY»: key numbers with their change over the years, a short state of things from all sources with each sentence linked to its source, illness and treatment by topic across the years, weight and body composition, key lab tests, heart, sleep and steps, and a list by year |
| Body | every measurement as a card; tap one for its history and the source of each reading; changes over time; add a measurement on the page |
| Charts | the day's tiles, this week against the week before, the day journal, food, pulse and calories, then charts by group for 7 days up to all time, month by month, workouts and eaten against spent by day; «All values» opens a chart with its statistics, a date opens every number of that day |
| Medical record | entries read from your documents (you confirm each), «What matters now» (visits to book, rechecks, questions for the doctor, missing results), topics by body system with a status and a strip of years, conditions, medicines, allergies, vaccinations, a timeline, and your own answers |
| Labs | lab results read from your PDFs and photos on this Mac: what changed since the same lab's previous test, topics and questions for your doctor, what is outside the lab's range, every test by body system; rows the reader was not sure about wait for you to confirm |
| Agent | setup, the model you chose and its test, the daily run of the last 14 days, storage and the encrypted backup, the chat connector, what leaves the Mac; your sources, their status, the next step and the values to copy into vendor forms |

Tell the agent your height and measurements ("178 cm, waist 84") and it adds them with the day and where they come
from (`python3 -m mealth body add`). Medical documents and lab results go into `records/medical` and `records/labs`
in your MEALTH folder. They stay on your Mac and are never added to git.

## Day journal and food

Under the day's tiles on «Charts» sits the day journal: eight habits (alcohol, dinner after 21:00, coffee after
14:00, screen in bed, daytime nap, sauna, high stress, feeling ill). One tap marks a habit for yesterday or today, a
second tap clears it; days up to two weeks back can be marked. If none of them happened, tap «None of these»: an
unmarked day does not count. Once there are at least 10 days with a habit and 10 without, «What goes with …» shows
the device's morning score after such days and without them, and «From your own data» under the tiles names those
that came before this morning. An association in your own days, not a cause and not advice. Without a morning score
(WHOOP, Oura, Garmin) the marks are kept but there is nothing to compare them with.

The same card has a food field, for people whose food is counted by an AI chat or a notebook rather than an app.
Type the chosen day's calories (`1900`) or paste the chat's line whole:
`DIARY 05.12.2026: eaten 1850 kcal, target 1900 kcal, protein 92 g, fat 61 g, fiber 24 g` (the Russian
`ДНЕВНИК … съедено …` works too). The line names its own day, and there may be several. These are the same records
`python3 -m mealth food add` writes; the latest one for a day counts. The journal is `data/journal.json`, food goes
into the store, all of it only on this Mac.

## Languages

English is the default; Russian and Spanish come with it. The agent asks during setup, and the header's menu
switches any time (the choice is kept in `mealth.json`). Every word lives in `scripts/mealth/web/lang/<code>.json`.
To get another language, ask your agent: it copies the English file, translates it, and the tests check that no key
is missing. Numbers, dates and units follow the chosen language.

## Try the page without any devices

```bash
mkdir -p /tmp/mealth-demo && cp -R scripts/mealth /tmp/mealth-demo/
cd /tmp/mealth-demo && python3 -m mealth init && python3 -m mealth demo && python3 -m mealth serve --demo
```

Open `http://127.0.0.1:8780/`. Every demo number is labelled "demo".

## Inside

```
SKILL.md              the instructions your agent follows
references/           one file per source: official API, auth, fields; plus the rules (agent.md: setup, model, backup, daily run, chat connector)
scripts/mealth/       the dashboard: store, importers, API clients, energy balance, morning readouts, local page
scripts/mealth/web/   the page, its language dictionaries (lang/) and decorations
scripts/mealth/mac_app.swift   MEALTH.app: the page in its own window (built on your Mac)
scripts/mealth/lab_read.swift  reads lab PDFs and photos on your Mac (PDFKit and macOS text recognition)
scripts/pulse/        Bluetooth heart-rate receiver for macOS (Swift) and its installer
tests/                python3 -m unittest discover -s tests
examples/             a sample mealth.json
```

## Contributing

Ideas and fixes are welcome: [suggest an improvement](https://github.com/MichaelKokin/mealth/issues/new?template=feature_request.yml)
or [report a bug](https://github.com/MichaelKokin/mealth/issues/new?template=bug_report.yml). Never attach medical
data, tokens or screenshots of your own page; use the demo. Details: [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE).

## Not a medical device

MEALTH shows your data and how each calculation was made. It does not diagnose or advise treatment. For health
questions, see a doctor.
