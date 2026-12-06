"""Withings scales through the official Withings Public API (Measure - Getmeas).

A free developer app is enough to read your own data. Access tokens live 3 hours, refresh tokens a year, and every
refresh returns a new refresh token (the old one dies 8 hours later). Values arrive as integer × 10^unit.
"""
from __future__ import annotations

import time
from datetime import date, datetime, timedelta, timezone

from ..http import ApiError, request
from ..timeutil import iso

MEASURE = "https://wbsapi.withings.net/measure"
VIA = "Withings API"
SOURCE = "Withings"
PROVIDER = {
    "name": "withings", "label": "Withings",
    "authorize_url": "https://account.withings.com/oauth2_user/authorize2",
    "token_url": "https://wbsapi.withings.net/v2/oauth2",
    "scopes": "user.metrics",
    "style": "withings",
}
# meastype → (metric, unit); codes from the Getmeas reference.
TYPES = {
    1: ("weight", "kg"), 5: ("lean_mass", "kg"), 6: ("body_fat", "%"), 8: ("fat_mass", "kg"),
    76: ("muscle_mass", "kg"), 77: ("hydration", "kg"), 88: ("bone_mass", "kg"), 4: ("height", "cm"),
}


def fetch(token: str, since: int, get=request) -> list:
    """Measure groups changed since a unix time; category 1 = real measures (2 would be goals)."""
    form = {"action": "getmeas", "meastypes": ",".join(str(code) for code in TYPES), "category": 1,
            "lastupdate": since}
    groups = []
    while True:
        reply = get(MEASURE, form=dict(form), bearer=token)
        if reply.get("status") != 0:
            raise ApiError(400, f"withings_status_{reply.get('status')}")
        body = reply.get("body") or {}
        groups.extend(body.get("measuregrps") or [])
        if not body.get("more"):
            return groups
        form["offset"] = body.get("offset")


def observations(groups: list, tz) -> list:
    out = []
    for group in groups:
        if group.get("category", 1) != 1:
            continue
        moment = datetime.fromtimestamp(group["date"], timezone.utc).astimezone(tz)
        for measure in group.get("measures") or []:
            known = TYPES.get(measure.get("type"))
            if not known or not isinstance(measure.get("value"), int) or not isinstance(measure.get("unit"), int):
                continue
            metric, unit = known
            value = measure["value"] * 10 ** measure["unit"]
            if metric == "height":
                value *= 100  # metres → centimetres
            out.append({"metric": metric, "value": round(value, 3), "unit": unit, "day": moment.date().isoformat(),
                        "time": iso(moment), "source": SOURCE, "via": VIA, "kind": "measured"})
    return out


def sync(store, config, token_for, days: int = 30, get=request) -> int:
    token = token_for(PROVIDER)
    since = int(time.mktime((date.today() - timedelta(days=days)).timetuple()))
    return store.add(observations(fetch(token, since, get=get), config.tz))
