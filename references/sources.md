# Sources: which path for which device

Checked against the vendors' own pages on 2026-12-06. Vendors change their APIs: before connecting, open the linked
page again and adjust if it changed. "Not verified" means we did not find it stated on an official page.

| Device | Best path | Fallback | Reference |
| --- | --- | --- | --- |
| Apple Watch, iPhone | Apple Health export (no Mac API exists) | — | [apple-health.md](apple-health.md) |
| Oura Ring | Oura API v2, OAuth 2.0 (personal tokens deprecated Dec 2025) | Apple Health (sleep, heart rate, steps; no readiness or HRV) | [oura.md](oura.md) |
| Garmin watches, Garmin Index scale | Garmin Connect Personal API (personal key) | Apple Health | [garmin.md](garmin.md) |
| WHOOP | WHOOP Developer API v2, OAuth 2.0; live pulse over Bluetooth | Apple Health | [whoop.md](whoop.md) |
| Withings scales | Withings Public API, OAuth 2.0 | Apple Health (Withings+ for accounts created after 13 Oct 2026) | [withings.md](withings.md) |
| Renpho, Xiaomi / Zepp Life, Eufy and other scales | Apple Health (no official personal API found) | the vendor's own data export | [other-scales.md](other-scales.md) |
| Polar, Garmin straps, WHOOP broadcast, other HR straps | Bluetooth Heart Rate service 0x180D, live on the Mac | — | [bluetooth-heart-rate.md](bluetooth-heart-rate.md) |
| Food diary (app, AI chat, notes) | Apple Health (apps) or `mealth food add` | — | [food-diary.md](food-diary.md) |
| Polar watches (training data) | Polar AccessLink API exists (polar.com/accesslink-api); no adapter here yet | Apple Health | [adding-a-source.md](adding-a-source.md) |
| Anything else | the vendor's current official developer docs | Apple Health | [adding-a-source.md](adding-a-source.md) |

## How to choose

- **iPhone owner, any devices:** start with the Apple Health export. One file brings years of history from every
  device that writes there, each record labelled with its source app.
- **Fresh data every few minutes without exporting:** add the device's official API on top (Oura, Garmin, WHOOP,
  Withings). The same day may then arrive by two routes (say Oura via its API and via Apple Health): both are kept
  apart, and `prefer` in `mealth.json` names the source or the route the page shows first, e.g.
  `"sleep_minutes": ["Oura API v2"]` ([configuration.md](configuration.md)).
- **Android, no iPhone:** Apple Health is not available; use the official APIs. Health Connect (Android) has no Mac
  path and is not covered here.
- **Never:** unofficial libraries that log in with the account password, scraped web sessions, reverse-engineered
  endpoints. They break the vendor's terms and put the account at risk.

## What each path costs the person

| Path | Person does | Agent does |
| --- | --- | --- |
| Apple Health export | taps Export on the iPhone, saves the zip to iCloud Drive or AirDrops it | `import-apple --auto` (or the service, by itself) |
| Apple Health every day | installs Health Auto Export (paid automations) and turns on one automation to iCloud Drive | nothing: `sync` reads the files |
| OAuth API (Oura, WHOOP, Withings) | creates a free developer app on the vendor site, types Client ID / Secret in Terminal, presses Allow | `connect` instructions, `sync`, checks |
| Garmin Personal API | creates a personal API key, pastes it in Terminal | `garmin inspect`, writes the mapping, `sync` |
| Bluetooth pulse | turns on broadcast on the device, allows Bluetooth for "MEALTH Pulse" | builds and installs the receiver |
