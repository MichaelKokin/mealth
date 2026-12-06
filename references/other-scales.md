# Other smart scales: Renpho, Xiaomi / Zepp Life, Eufy and the rest

Checked 2026-12-06. For these brands we found **no official API that a single person can use** to read their own
measurements. Do not use unofficial libraries that log in with the account password.

## The path: the scale's app → Apple Health → export

1. In the scale's app turn on Apple Health sync (usually Settings → Apple Health / Health). On the iPhone allow the
   types: Health → profile → Apps → <scale app> → turn on at least Weight and Body Fat Percentage, and Lean Body Mass
   if offered.
2. Weigh in once and check that the reading appears in Health → Body Measurements → Weight, with the scale's app
   as the source.
3. Export Apple Health and import it ([apple-health.md](apple-health.md)). Rows arrive with the app's own source
   name, for example "Renpho", "Zepp Life", "EufyLife" — whatever the app writes as `sourceName`.

Which types each app writes to Apple Health is decided by the app and is **not verified here**: look at the import
result (`counts`) and at the page. Body fat is needed for the energy balance; muscle and bone are optional.

## Brands with an official API

| Scale | Path |
| --- | --- |
| Withings | Withings Public API — [withings.md](withings.md) |
| Garmin Index | Garmin Connect Personal API, `weight` endpoint — [garmin.md](garmin.md) |
| Any scale that writes to Garmin Connect, Oura or another connected account | that account's API, if its weight is exposed there |

## Without an iPhone

Many scale apps also sync to Google Fit / Health Connect or let the person export a CSV. Neither has a reader here.
If the person wants it, write an importer for their real export file ([adding-a-source.md](adding-a-source.md)),
with every row's source = the scale app and via = "<app> export <date>".

## Several scales, or a scale and a profile weight

Every reading keeps its source. WHOOP and Oura profile weights are typed by the person and have no measurement
time; they are not weigh-ins and are not shown as such. When two real scales disagree, `prefer.weight` decides which
one the page and the energy balance use ([configuration.md](configuration.md)).
