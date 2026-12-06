# Adding a source that is not covered

For a device or service with no file here (Polar, Fitbit, Suunto, COROS, Dexcom, a lab portal, a CSV export).

## First, find the official path

1. Open the vendor's own developer pages today. Note the date, the URL, the auth method, the scopes, the endpoints
   and the documented reply fields. Write them into a new `references/<source>.md` in the person's copy, with "not
   verified" where a page does not say something.
2. If there is no official API for one person, say so to the person and offer the Apple Health path or the vendor's
   own data export file. Do not use unofficial libraries, account passwords, scraped sessions or reverse-engineered
   endpoints.
3. If the API is for businesses only (contracts, approval), say so; do not apply on the person's behalf.

## Then write the adapter

Copy the shape of `scripts/mealth/sources/oura.py` (OAuth) or `garmin.py` (a personal key + mapping):

- `PROVIDER` with authorize/token URLs and the fewest scopes that give the metrics the person asked for;
- `fetch()` with paging and a `User-Agent`;
- `observations(raw, tz)` that turns only documented fields into rows with `source`, `via` ("<Vendor> API vN"),
  `kind`, `day` (the day it belongs to in the person's zone) and `time` when known;
- `sync(store, config)` that returns the number of rows saved.

Secrets: `mealth.keychain` under the service name "MEALTH <Vendor>", typed by the person in their own Terminal.

Use an existing metric key from `scripts/mealth/metrics.py` when the meaning is the same (RMSSD and SDNN are not the
same); add a new key with its group, unit, Russian and English names otherwise.

## Tests before real data

Add a test with a small reply copied from the vendor's documented example (not the person's data): rows, units, the
day rule, skipped nulls, paging. Run `python3 -m unittest discover -s tests`. Then sync a few days of real data and
compare three values with the vendor's own app together with the person.

## If the person's file is a CSV export

Write a small importer for exactly that file's columns. Each row: source = the app, via = "<app> export <date of the
file>", kind = measured or reported. Re-importing the same file must not double anything (the store's key is metric,
day, time, source).
