"""Garmin through the official Garmin Connect Personal API (for one person's own data).

The person creates a Personal API key on Garmin Connect Web (Settings → Personal API Key), chooses how long it
lives (30 days to a year) and runs `python3 -m mealth connect garmin` to paste it into the Keychain. A key is
exchanged for a 24-hour access token; there are no refresh tokens, a new token is simply requested.

Endpoint paths come from Garmin's official client (github.com/garmin/connect-personal-api-python). Garmin
documents the reply fields on its Swagger page, so this adapter does not guess them: `garmin inspect` saves a
real reply and prints its fields, and the agent writes the mapping into mealth.json (see references/garmin.md).
"""
from __future__ import annotations

import base64
import getpass
import json
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path

from .. import jsonmap, keychain
from ..http import ApiError, request

BASE = "https://personal.connectapi.garmin.com"
TOKEN_PATH = "/personalapitoken-service/personal-api/personal-api-key/token"
VIA = "Garmin Connect Personal API"
SOURCE = "Garmin"
ACCOUNT = "personal-api"
# name → (path template, "range" for start/end in one call or "day" for one call per day)
ENDPOINTS = {
    "daily-summaries": ("/usersummary-service/v2/dailysummaries?startDate={start}&endDate={end}", "range"),
    "steps": ("/usersummary-service/stats/steps/daily/{start}/{end}", "range"),
    "stress": ("/usersummary-service/stats/stress/daily/{start}/{end}", "range"),
    "sleep-summaries": ("/sleep-service/sleep/dailySleepSummariesByDate?startDate={start}&endDate={end}", "range"),
    "sleep": ("/sleep-service/sleep/dailySleep?date={day}", "day"),
    "heart-rate": ("/wellness-service/wellness/dailyHeartRate?date={day}", "day"),
    "hrv-summaries": ("/hrv-service/hrv/daily/{start}/{end}", "range"),
    "weight": ("/weight-service/weight/range/{start}/{end}?includeAll=true", "range"),
    "body-battery": ("/wellness-service/wellness/bodyBattery/reports/daily?startDate={start}&endDate={end}", "range"),
    "vo2-max": ("/metrics-service/metrics/maxmet/daily/{start}/{end}", "range"),
    "spo2": ("/wellness-service/wellness/daily/spo2acclimation/{day}", "day"),
}


class NeedsKey(RuntimeError):
    """No key saved, or Garmin refused it (expired or deleted): create a new one and run connect garmin."""


def jwt_expiry(token: str) -> float:
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return float(json.loads(base64.urlsafe_b64decode(payload))["exp"])
    except (IndexError, KeyError, TypeError, ValueError):
        return time.time() + 3600  # unknown: treat as short-lived


def access_token(store=keychain, post=request, now=time.time) -> str:
    service = keychain.service_name("Garmin")
    saved = store.load(service, ACCOUNT)
    if not saved or not saved.get("api_key"):
        raise NeedsKey("garmin")
    if saved.get("token") and saved.get("expires_at", 0) - now() > 3600:
        return saved["token"]
    try:
        token = post(BASE + TOKEN_PATH, method="POST", headers={"Authorization": "ApiKey " + saved["api_key"]},
                     as_text=True).strip()
    except ApiError as error:
        if error.status in (401, 403):
            raise NeedsKey("garmin") from None
        raise
    saved.update(token=token, expires_at=jwt_expiry(token))
    store.save(service, ACCOUNT, saved)
    return token


def connect(store=keychain, ask_secret=getpass.getpass) -> None:
    if not sys.stdin.isatty() and ask_secret is getpass.getpass:
        raise SystemExit("Run this in your own Terminal: it asks for your Garmin Personal API key.")
    key = ask_secret("Garmin Personal API key (hidden): ").strip()
    if not key:
        raise SystemExit("No key entered.")
    store.save(keychain.service_name("Garmin"), ACCOUNT, {"api_key": key})
    access_token(store=store)
    print("Saved to the Keychain as «MEALTH Garmin». Next: python3 -m mealth garmin inspect daily-summaries")


def calls(name: str, start: date, end: date) -> list:
    template, style = ENDPOINTS[name]
    if style == "range":
        return [template.format(start=start.isoformat(), end=end.isoformat())]
    days = (end - start).days
    return [template.format(day=(start + timedelta(days=n)).isoformat()) for n in range(days + 1)]


def fetch(name: str, token: str, start: date, end: date, get=request) -> list:
    return [get(BASE + path, bearer=token) for path in calls(name, start, end)]


def save_raw(raw_dir: Path, name: str, replies: list) -> Path:
    raw_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = raw_dir / f"garmin-{name}.json"
    path.write_text(json.dumps(replies, ensure_ascii=False, indent=1), encoding="utf-8")
    os.chmod(path, 0o600)
    return path


def observations(replies_by_endpoint: dict, mappings: list) -> tuple:
    rows, skipped = [], 0
    for mapping in mappings:
        for reply in replies_by_endpoint.get(mapping["endpoint"], []):
            found, missed = jsonmap.apply(reply, mapping, source=SOURCE, via=VIA)
            rows.extend(found)
            skipped += missed
    return rows, skipped


def sync(store, config, token_for=None, days: int = 30, get=request) -> int:
    mappings = config.source("garmin").get("map") or []
    if not mappings:
        raise SystemExit("Garmin has no field mapping yet. Run `python3 -m mealth garmin inspect <endpoint>` "
                         "and add the mapping to mealth.json (references/garmin.md).")
    token = access_token()
    end, start = date.today(), date.today() - timedelta(days=days)
    replies = {name: fetch(name, token, start, end, get=get) for name in {m["endpoint"] for m in mappings}}
    rows, skipped = observations(replies, mappings)
    if skipped:
        print(f"Garmin: {skipped} items had no number in the mapped field and were skipped.")
    return store.add(rows)
