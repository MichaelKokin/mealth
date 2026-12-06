---
name: mealth
description: Build a person's own local health dashboard on their Mac from the devices they already use (Apple Health and Apple Watch, Oura, Garmin, WHOOP, Withings and other smart scales, Bluetooth heart-rate straps, a food diary). Use when someone asks to set up MEALTH or a personal health dashboard, or to connect a ring, watch, band or scale to it. The agent interviews the person about their sources, writes a plan, connects each source through its official path, and shows every number with its source and date. Data and secrets stay on the Mac.
---

# MEALTH — a health dashboard on your own Mac

You are helping one person build a dashboard of their own health data on their own Mac. Everything ships in this
folder: a small Python package (`scripts/mealth`, standard library only, Python 3.9+), a Bluetooth pulse receiver
(`scripts/pulse`), tests (`tests/`) and one reference file per source (`references/`). Your job is to find out what
the person has, agree on a plan, set it up step by step, and prove each step works.

Speak the person's language. Ask short questions, a few at a time. Do the technical work yourself; the person only
does what only they can do: sign in to vendor sites, type secrets, export from the iPhone, press "Allow".

## Rules that never bend

1. **The data stays on this Mac.** The page listens on `127.0.0.1` only. Do not upload, sync to a cloud, paste health
   data into web tools, or add analytics. Do not search the disk for health files; ask where they are.
2. **Secrets live in the macOS Keychain.** The person types Client Secrets and API keys in *their own Terminal*
   (`python3 -m mealth connect …` asks with hidden input). Never ask for a secret in chat, never print, log, write
   or commit one. If a secret appears in the chat anyway, tell the person to revoke it and create a new one.
3. **No number without a source and a date.** The store refuses rows without `source`, `via` and `day`; never work
   around it. Calculated numbers are marked `computed` and name their inputs. Device estimates keep the device name.
   If a value is a profile setting rather than a measurement, mark it `profile`.
4. **Official paths only.** Use the vendor's official API or Apple Health. Do not use unofficial or reverse-engineered
   APIs, scraped web sessions, or the person's account password. If there is no official path, say so and use Apple
   Health.
5. **Consent before anything outward or lasting.** Ask before: creating developer apps or accounts, installing
   background services or the pulse app, changing iPhone or Mac settings, deleting anything, putting the project in
   git, publishing or sharing anything. One "yes" covers one action.
6. **Not a medical device.** Show data and the method behind each calculation. Do not diagnose or give treatment
   advice; for health worries, suggest a doctor.

## Step 0 — Look at the Mac (no questions yet)

- `sw_vers -productVersion`, `python3 --version` (3.9+ is enough; the one in Xcode Command Line Tools works),
  `xcrun --find swiftc` (only needed for live pulse). If `python3` is missing, ask before installing the Command Line
  Tools (`xcode-select --install`).
- Time zone: `python3 -c "import os;print(os.path.realpath('/etc/localtime').split('zoneinfo/')[-1])"`.
- Ports: the page uses 8780 and the OAuth return address 8781 by default. Check they are free:
  `lsof -nP -iTCP:8780 -iTCP:8781 -sTCP:LISTEN`. If something listens there, it is another program: never send it
  requests. Pick two free ports and write them into `mealth.json` (`port`, `callback_port`) in Step 3.
- Run this folder's tests once: `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests` (from this skill's
  folder). They work in temporary folders and never touch the Keychain, launchd or the network. They must pass
  before you build anything for the person.

## Step 1 — Interview

Ask in this order and stop asking once you know enough. Offer examples, accept "I don't know".

1. **Where should the dashboard live?** Suggest `~/MEALTH`. Language of the page (ru/en). Confirm the time zone you found.
2. **What do you wear or step on?** Ring, watch, band, chest strap, smart scale, blood-pressure cuff, glucose sensor —
   brand and model. Phone: iPhone or Android.
3. **Does each device already sync to Apple Health?** (iPhone: Health → profile picture → Apps / Devices.) If they
   are not sure, that is fine: the Apple Health export will show it, each record carries its source name.
4. **Which numbers matter to you?** Sleep, weight trend and body composition, resting heart rate and HRV, steps,
   calories, recovery/readiness. This decides what to connect first and what to leave out.
5. **Do you keep a food diary?** None / an app that writes to Apple Health (Yazio, MyFitnessPal, Lifesum…) / a chat
   with an AI / notes. Only needed for the calorie balance.
6. **Live pulse on the page?** Only if a device broadcasts standard Bluetooth heart rate (WHOOP Heart Rate Broadcast,
   Polar or Garmin straps, a watch in broadcast mode). Oura and Apple Watch do not do this on their own.
7. **Should it run by itself?** Keep the page open in the background and sync every 15 minutes (launchd), or only
   when they run a command.
8. **Anything not to collect or not to show?** Not to show → `"hide"` in `mealth.json` (the data stays in the
   store). Not to collect → leave that source or field out of the plan.

Then read `references/sources.md` and the reference file of every source they named. If a device is not listed,
follow `references/adding-a-source.md`: check the vendor's *current* official developer docs; if there is no official
personal API, the path is Apple Health.

## Step 2 — Plan, then wait for "yes"

Write a short plan in the chat, for example:

| Source | Path | What it gives | What you do | Secret |
| --- | --- | --- | --- | --- |
| Oura Ring | Oura API v2 (OAuth) | sleep, readiness, HRV at night, steps, calories, SpO₂ | create an API app at cloud.ouraring.com, type Client ID/Secret in Terminal | Keychain «MEALTH Oura» |
| Renpho scale | Apple Health export | weight and body fat with time of each weigh-in | turn on Renpho → Apple Health, export from iPhone | none |

Add: the order of steps, what will run in the background (if anything), where the data lives (`<project>/data/`,
never in git), and how to undo each part. Start only after the person agrees.

## Step 3 — Install the core

```bash
mkdir -p <project> && rsync -a --exclude __pycache__ <this-skill>/scripts/mealth <project>/
cd <project> && python3 -m mealth init --timezone <Zone/Name> --language <ru|en>
python3 -m mealth demo && python3 -m mealth serve --demo     # optional preview, labelled "demo"
```

`<project>` is the folder from the interview, e.g. `~/MEALTH`. `init` writes `mealth.json`, creates `data/`
(mode 700) and a `.gitignore` that excludes it. Write the plan's choices into `mealth.json`
(`references/configuration.md`): ports if the defaults are taken, enabled sources, the preferred source per metric
when two devices or two routes give the same thing (`"prefer": {"steps": ["Oura"], "weight": ["Withings"]}`),
and metrics not to show (`"hide"`).

## Step 4 — Connect sources, one at a time, cheapest first

1. **Apple Health export first** if they have an iPhone: it brings years of history from every device that writes
   there. `references/apple-health.md`. Then `python3 -m mealth import-apple <path>/export.zip`.
2. **Official APIs** for fresh data without exports: `references/oura.md`, `references/garmin.md`,
   `references/withings.md`, `references/whoop.md`. The person creates their developer app or key on the vendor site
   (you tell them exactly what to click and the redirect URL `http://localhost:<callback_port>/callback`, by
   default `http://localhost:8781/callback`), then runs
   `python3 -m mealth connect <source>` in their own Terminal. You then run `python3 -m mealth sync <source>`.
3. **Garmin** needs one extra step: `python3 -m mealth garmin inspect <endpoint>` saves a real reply on the Mac and
   prints its fields; you write the field mapping into `mealth.json`. Never guess field names.

After each source: run `python3 -m mealth status`, show the person three real values *with their source and date*,
and ask whether they match what the vendor's app shows. Fix before moving on.

## Step 5 — Optional parts

- **Food diary** → `references/food-diary.md` (`python3 -m mealth food add …`, or an app through Apple Health).
- **Calories spent by energy balance** → `references/energy-balance.md`. Needs ≥7 complete diary days and ≥6 days of
  weigh-ins with body fat in the last 28 days. Explain that it is a calculation and how it works.
- **Live pulse** → `references/bluetooth-heart-rate.md`. Installs a small background app; macOS asks for Bluetooth
  access once, only the person can allow it.
- **Running by itself** → `python3 -m mealth services print`, show what it installs, and only after a yes:
  `python3 -m mealth services install --yes`. Undo: `python3 -m mealth services uninstall`. The services run with
  the same `python3` that ran the command.

## Step 6 — Hand over

- Open `http://127.0.0.1:<port>/` (by default 8780; `python3 -m mealth serve`). Check every card shows a source
  and a date, today's partial days are marked, and calculations say "computed".
- Tell the person, in plain words: where the data is (`<project>/data`), where each secret is (Keychain item names),
  how to revoke each connection on the vendor's site, how to remove services, and that deleting the project folder removes
  everything local.
- Leave a short `README.md` in their project folder with these facts and the commands they will use again.

## When something fails

- `needs authorization` → the token was revoked or expired: the person runs `connect` again.
- HTTP 403 from Oura → a scope was not granted or the Oura membership has lapsed. HTTP 429 → wait (Retry-After).
- Garmin `NeedsKey` → the personal key expired (30 days to 1 year): create a new one on Garmin Connect.
- A device's numbers differ from its app → compare day boundaries and time zone first (`references/provenance.md`).
- Do not "fix" missing data by inventing, carrying forward or averaging values. An empty card is honest.
