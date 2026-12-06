# Withings scales — Withings Public API

**Leading the person:** `python3 -m mealth guide withings` prints each step with minutes, the exact click path, ready-to-copy values with this Mac's ports, and the known pitfalls; check those before asking. The Connect page (`/#connect`) shows the same with «Copy» buttons.

Checked 2026-12-06: https://developer.withings.com/ (developer guide: Public Health Data API, OAuth web flow, access
and refresh tokens) and the API reference (Measure - Getmeas, OAuth2 - Getaccesstoken).

## Facts

- The Public API is "designed for individuals and partners without a formal contract"; setting up a developer
  account has "no prerequisites, and free access is provided" (limits are on Withings' API plans page).
- Authorize `https://account.withings.com/oauth2_user/authorize2` (`response_type=code`, `client_id`, `scope`,
  `redirect_uri`, `state`). Scopes: `user.info`, `user.metrics`, `user.activity`, `user.sleepevents`. MEALTH asks
  only for `user.metrics`.
- Token: `POST https://wbsapi.withings.net/v2/oauth2` with `action=requesttoken`, `grant_type`, `client_id`,
  `client_secret`, `code`, `redirect_uri`. The reply is `{"status": 0, "body": {...}}`; a non-zero status is an error.
- **The authorization code is valid for 30 seconds.** Access token: 3 hours. Refresh token: 1 year, and **every
  refresh returns a new refresh token**; the old one stops working 8 hours later or once the new access token is used.
- Redirect URI rules (http vs https, localhost) are not stated. Withings' own sample uses `localhost:3000`.

## Connect

8781 below is the default `callback_port`; if `mealth.json` sets another, use that number everywhere.

1. https://developer.withings.com/dashboard/ → create an application (Public API) → callback URL
   `http://localhost:8781/callback`. If the form insists on https, register `https://localhost:8781/callback` and use
   `connect withings --paste --redirect https://localhost:8781/callback` — and paste quickly, the code lives 30 s.
2. In Terminal: `python3 -m mealth connect withings` → Client ID, Client Secret (hidden), Allow.
3. `connect` loads the last year itself. Agent: `status`; if the first load failed, `python3 -m mealth sync withings --days 365`.

## Getmeas

`POST https://wbsapi.withings.net/measure` with `action=getmeas`, `meastypes=1,5,6,8,76,77,88,4`, `category=1`
(real measures; 2 would be the person's goals), `lastupdate=<unix time>`; pages with `more` and `offset`. Each measure
group has `date` (unix time) and `measures[]` of `{type, value, unit}`, where the real value is `value × 10^unit`
(72400 with unit −3 is 72.4 kg).

| meastype | Meaning | Metric |
| --- | --- | --- |
| 1 | Weight (kg) | `weight` |
| 5 | Fat Free Mass (kg) | `lean_mass` |
| 6 | Fat Ratio (%) | `body_fat` |
| 8 | Fat Mass Weight (kg) | `fat_mass` |
| 76 | Muscle Mass (kg) | `muscle_mass` |
| 77 | Hydration (kg) | `hydration` |
| 88 | Bone Mass (kg) | `bone_mass` |
| 4 | Height (m) | `height` (converted to cm) |

Other documented types (blood pressure 9/10, heart pulse 11, SpO₂ 54, temperature 71/73, pulse wave velocity 91,
visceral fat 170 and more) are not mapped yet; add with a test if the person has that device.

## Through Apple Health instead

The Withings app can write weight and body composition to Apple Health; which types exactly is not verified here.
Withings support says accounts created after 13 October 2026 need a Withings+ subscription to export to Apple
Health (path in the app: Profile → gear → Export health data to Apple Health). If the person has no Withings+,
use the API above: it needs no subscription.
