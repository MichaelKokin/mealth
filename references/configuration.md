# mealth.json

`python3 -m mealth init` creates it in the project folder; the agent fills it in after the interview. It holds no
secrets: tokens and keys live in the Keychain. A full example: `examples/mealth.example.json`.

| Key | Meaning | Default |
| --- | --- | --- |
| `language` | page, guide and terminal language: any dictionary in `mealth/web/lang/` (`en`, `ru`, `es` ship); the page's menu changes it | `en` |
| `profile` | what «About me» shows besides the numbers: `{"name": "Alex", "born": "1990-03-14"}` (or just the year); both optional, set by `init --name --born` | none |
| `timezone` | IANA name, decides which day a number belongs to | the Mac's own zone |
| `port` | the page at `http://127.0.0.1:<port>/` | 8780 |
| `callback_port` | the OAuth return address `http://localhost:<port>/callback` | 8781 |
| `sources.<name>.enabled` | `sync` with no names syncs every enabled API source | set by `connect` |
| `sources.apple_health.export_path` | absolute path of `export.zip`; the background job re-imports when it changes | none |
| `sources.apple_health.places` | folders where `import-apple --auto` and its background job look for a new export | Downloads and the top of iCloud Drive |
| `sources.apple_live.folders` | folders with Health Auto Export JSON files ([apple-health.md](apple-health.md)) | the app's own iCloud folders |
| `sources.apple_live.enabled` | `false` stops `sync` from reading Health Auto Export files | read when the folder exists |
| `sources.garmin.map` | how Garmin reply fields become metrics ([garmin.md](garmin.md)) | none: Garmin sync refuses to guess |
| `prefer.<metric>` | which sources or routes the page shows first for that metric, in order; `"*"` applies to every metric without its own list | the most recent reading |
| `highest` | metrics whose card and chart show, each day, the largest reading of any device: a device left on the charger counts too few steps, not too many. A `prefer.<metric>` list for that metric wins (`"*"` does not) | `["steps"]` |
| `skip` | metric keys never collected: importers and syncs drop them before the store, e.g. `["skin_temp_deviation"]` | `[]` |
| `plan` | the sources agreed in the plan, in order, e.g. `["apple_health", "oura"]`; the Agent page shows these first, with their status | the sources already set up |
| `hide` | metric keys the page does not show, e.g. `["skin_temp_deviation"]`; the rows stay in the store and come back when removed from the list | `[]` |

## prefer

```json
"prefer": {
  "weight": ["Renpho"],
  "sleep_minutes": ["Oura", "Apple Watch"],
  "total_kcal": ["Oura"],
  "*": ["Oura"]
}
```

An entry is a source name exactly as `python3 -m mealth status` lists it under `sources` ("Oura", "Renpho"), or a
route: the `via` without its date ("Oura API v2", "Apple Health export"). A source name covers all its routes, the
most recent first; a route picks one path of one device. The others stay in the store and appear under the card as
"also: …", with the route when it is the same device.

## Changing the port

Edit `port` or `callback_port`, then restart the page (`services install --yes` again if it runs in the background).
If `callback_port` changes, the redirect URI registered with Oura, WHOOP and Withings must change too.
