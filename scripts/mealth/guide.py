"""The setup guide: for every source, what it adds, what the person does step by step (with minutes and the exact
values to paste), what the agent checks, and the known pitfalls. One text for both readers: the agent runs
`python3 -m mealth guide <source>`, the person sees the same steps on the Agent page. The words live in the language
dictionaries (web/lang/<code>.json, under «guide»); this file keeps the order, minutes, links and values to paste.

Checked against the vendors' pages on 2026-12-06. Field labels on vendor forms come from the vendors' docs where they
publish them, otherwise from several setup guides; the agent still compares them with the screen the person sees.
"""
from __future__ import annotations

from . import i18n

ORDER = ("apple_health", "apple_live", "oura", "garmin", "withings", "whoop", "pulse", "food")


def _t(key: str, params: dict | None = None) -> dict:
    """A text of the guide: its key in the language dictionaries (web/lang/*.json, under «guide»)."""
    return {"key": "guide." + key, "params": params or {}}


def values(config) -> dict:
    port, callback = config.data.get("port", 8780), config.data.get("callback_port", 8781)
    return {
        "redirect": f"http://localhost:{callback}/callback",
        "redirect_https": f"https://localhost:{callback}/callback",
        "home": f"http://localhost:{port}/",
        "privacy": f"http://localhost:{port}/privacy",
        "project": str(config.root),
    }


def sources(config) -> dict:
    v = values(config)
    cd = f'cd "{v["project"]}" && '

    def _t(key: str) -> dict:  # noqa: F811 — the module's _t with this Mac's addresses filled in
        return {"key": "guide." + key, "params": v}

    result = {
        "apple_health": {
            "name": "Apple Health",
            "devices": _t("apple_health.devices"),
            "adds": _t("apple_health.adds"),
            "needs": _t("apple_health.needs"),
            "steps": [
                {"who": "person", "minutes": 2,
                 "do": _t("apple_health.steps.0.do"),
                 "why": _t("apple_health.steps.0.why")},
                {"who": "person", "minutes": 1, "wait_minutes": 5,
                 "wait": _t("apple_health.steps.1.wait"),
                 "do": _t("apple_health.steps.1.do"),
                 "why": _t("apple_health.steps.1.why")},
                {"who": "person", "minutes": 2,
                 "do": _t("apple_health.steps.2.do"),
                 "why": _t("apple_health.steps.2.why")},
                {"who": "agent", "minutes": 3,
                 "do": _t("apple_health.steps.3.do"),
                 "check": "python3 -m mealth import-apple --find"},
            ],
            "pitfalls": [
                _t("apple_health.pitfalls.0"),
                _t("apple_health.pitfalls.1"),
                _t("apple_health.pitfalls.2"),
                _t("apple_health.pitfalls.3"),
                _t("apple_health.pitfalls.4"),
                _t("apple_health.pitfalls.5"),
                _t("apple_health.pitfalls.6"),
                _t("apple_health.pitfalls.7"),
            ],
        },
        "apple_live": {
            "name": _t("apple_live.name"),
            "devices": _t("apple_live.devices"),
            "adds": _t("apple_live.adds"),
            "needs": _t("apple_live.needs"),
            "steps": [
                {"who": "person", "minutes": 2, "url": "https://apps.apple.com/app/id1115567069",
                 "do": _t("apple_live.steps.0.do"),
                 "why": _t("apple_live.steps.0.why")},
                {"who": "person", "minutes": 4, "url": "https://help.healthyapps.dev/en/health-auto-export/automations/icloud-drive",
                 "do": _t("apple_live.steps.1.do"),
                 "why": _t("apple_live.steps.1.why")},
                {"who": "agent", "minutes": 1,
                 "do": _t("apple_live.steps.2.do"),
                 "check": "python3 -m mealth sync apple_live"},
            ],
            "pitfalls": [
                _t("apple_live.pitfalls.0"),
                _t("apple_live.pitfalls.1"),
                _t("apple_live.pitfalls.2"),
                _t("apple_live.pitfalls.3"),
                _t("apple_live.pitfalls.4"),
                _t("apple_live.pitfalls.5"),
                _t("apple_live.pitfalls.6"),
            ],
        },
        "oura": {
            "name": "Oura",
            "devices": _t("oura.devices"),
            "adds": _t("oura.adds"),
            "needs": _t("oura.needs"),
            "steps": [
                {"who": "person", "minutes": 2, "url": "https://developer.ouraring.com/",
                 "do": _t("oura.steps.0.do"),
                 "why": _t("oura.steps.0.why")},
                {"who": "person", "minutes": 3,
                 "do": _t("oura.steps.1.do"),
                 "copy": [("Display Name", "MEALTH"), ("Description", "Personal dashboard on my own Mac"),
                          ("Website", v["home"]), ("Privacy Policy", v["privacy"]), ("Terms of Service", v["privacy"]),
                          ("Redirect URI", v["redirect"]), ("Scopes", "daily heartrate spo2 workout")],
                 "why": _t("oura.steps.1.why")},
                {"who": "person", "minutes": 2,
                 "do": _t("oura.steps.2.do"),
                 "copy": [("Terminal", cd + "python3 -m mealth connect oura")],
                 "why": _t("oura.steps.2.why")},
                {"who": "agent", "minutes": 1, "do": _t("oura.steps.3.do"),
                 "check": "python3 -m mealth status"},
            ],
            "pitfalls": [
                _t("oura.pitfalls.0"),
                _t("oura.pitfalls.1"),
                _t("oura.pitfalls.2"),
                _t("oura.pitfalls.3"),
                _t("oura.pitfalls.4"),
                _t("oura.pitfalls.5"),
                _t("oura.pitfalls.6"),
            ],
        },
        "garmin": {
            "name": "Garmin",
            "devices": _t("garmin.devices"),
            "adds": _t("garmin.adds"),
            "needs": _t("garmin.needs"),
            "steps": [
                {"who": "person", "minutes": 2, "url": "https://connect.garmin.com/app/settings/personalApiToken",
                 "do": _t("garmin.steps.0.do"),
                 "why": _t("garmin.steps.0.why")},
                {"who": "person", "minutes": 1, "do": _t("garmin.steps.1.do"),
                 "copy": [("Terminal", cd + "python3 -m mealth connect garmin")]},
                {"who": "agent", "minutes": 5, "do": _t("garmin.steps.2.do"),
                 "check": "python3 -m mealth garmin inspect daily-summaries"},
            ],
            "pitfalls": [
                _t("garmin.pitfalls.0"),
                _t("garmin.pitfalls.1"),
                _t("garmin.pitfalls.2"),
                _t("garmin.pitfalls.3"),
            ],
        },
        "withings": {
            "name": "Withings",
            "devices": _t("withings.devices"),
            "adds": _t("withings.adds"),
            "needs": _t("withings.needs"),
            "steps": [
                {"who": "person", "minutes": 1, "url": "https://developer.withings.com/dashboard/",
                 "do": _t("withings.steps.0.do")},
                {"who": "person", "minutes": 3,
                 "do": _t("withings.steps.1.do"),
                 "copy": [("Application name", "MEALTH"), ("Description", "Personal dashboard on my own Mac"),
                          ("Callback URL", v["redirect"])]},
                {"who": "person", "minutes": 2,
                 "do": _t("withings.steps.2.do"),
                 "copy": [("Terminal", cd + "python3 -m mealth connect withings")]},
                {"who": "agent", "minutes": 1, "do": _t("withings.steps.3.do"),
                 "check": "python3 -m mealth status"},
            ],
            "pitfalls": [
                _t("withings.pitfalls.0"),
                _t("withings.pitfalls.1"),
                _t("withings.pitfalls.2"),
                _t("withings.pitfalls.3"),
            ],
        },
        "whoop": {
            "name": "WHOOP",
            "devices": _t("whoop.devices"),
            "adds": _t("whoop.adds"),
            "needs": _t("whoop.needs"),
            "steps": [
                {"who": "person", "minutes": 2, "url": "https://developer-dashboard.whoop.com/",
                 "do": _t("whoop.steps.0.do")},
                {"who": "person", "minutes": 3, "url": "https://developer-dashboard.whoop.com/apps/create",
                 "do": _t("whoop.steps.1.do"),
                 "copy": [("Name", "MEALTH"), ("Privacy Policy", v["privacy"]), ("Redirect URL", v["redirect"]),
                          ("Scopes", "read:recovery read:sleep read:cycles read:workout read:body_measurement offline")]},
                {"who": "person", "minutes": 2,
                 "do": _t("whoop.steps.2.do"),
                 "copy": [("Terminal", cd + "python3 -m mealth connect whoop")]},
                {"who": "agent", "minutes": 1, "do": _t("whoop.steps.3.do"),
                 "check": "python3 -m mealth status"},
            ],
            "pitfalls": [
                _t("whoop.pitfalls.0"),
                _t("whoop.pitfalls.1"),
                _t("whoop.pitfalls.2"),
                _t("whoop.pitfalls.3"),
            ],
        },
        "pulse": {
            "name": _t("pulse.name"),
            "devices": _t("pulse.devices"),
            "adds": _t("pulse.adds"),
            "needs": _t("pulse.needs"),
            "steps": [
                {"who": "person", "minutes": 1, "do": _t("pulse.steps.0.do")},
                {"who": "agent", "minutes": 2, "do": _t("pulse.steps.1.do"),
                 "check": "scripts/pulse/install_pulse_receiver.sh <project> [name]"},
                {"who": "person", "minutes": 1, "do": _t("pulse.steps.2.do")},
            ],
            "pitfalls": [
                _t("pulse.pitfalls.0"),
                _t("pulse.pitfalls.1"),
                _t("pulse.pitfalls.2"),
                _t("pulse.pitfalls.3"),
                _t("pulse.pitfalls.4"),
            ],
        },
        "food": {
            "name": _t("food.name"),
            "devices": _t("food.devices"),
            "adds": _t("food.adds"),
            "needs": _t("food.needs"),
            "steps": [
                {"who": "person", "minutes": 1, "do": _t("food.steps.0.do")},
                {"who": "agent", "minutes": 1, "do": _t("food.steps.1.do"),
                 "check": "python3 -m mealth food add --day <YYYY-MM-DD> --kcal <N> --source \"<diary>\""},
            ],
            "pitfalls": [
                _t("food.pitfalls.0"),
                _t("food.pitfalls.1"),
            ],
        },
    }
    for source in result.values():  # the person's time is the sum of their own steps, never a separate guess
        source["person_minutes"] = sum(step["minutes"] for step in source["steps"] if step["who"] == "person")
        source["wait_minutes"] = sum(step.get("wait_minutes", 0) for step in source["steps"])
    return result


MAC_PITFALLS = [
    _t("mac.0"),
    _t("mac.1"),
    _t("mac.2"),
    _t("mac.3"),
    _t("mac.4"),
]


def text(item, language: str) -> str:
    return i18n.say(language, item["key"], **item.get("params", {})) if isinstance(item, dict) else str(item)


def person_time(source: dict, language: str) -> str:
    """'Person's time: ~6 min of actions + ~5 min waiting': the two are never added into one promise."""
    key = "guide.ui.personTimeWait" if source.get("wait_minutes") else "guide.ui.personTime"
    return i18n.say(language, key, m=source["person_minutes"], w=source.get("wait_minutes", 0))


def describe(config, name: str | None = None, language: str | None = None) -> str:
    """Plain text for the agent: steps with 'Step i of n · ~m min', the values to paste and the pitfalls."""
    language = language or config.language
    say = lambda key, **params: i18n.say(language, "guide.ui." + key, **params)  # noqa: E731
    every = sources(config)
    names = [name] if name else list(ORDER)
    lines = []
    for key in names:
        source = every[key]
        steps = source["steps"]
        lines += [f"## {text(source['name'], language)} ({key})", say("adds", text=text(source["adds"], language)),
                  say("needs", text=text(source["needs"], language)), person_time(source, language), ""]
        for index, step in enumerate(steps, 1):
            lines.append(say("step", i=index, n=len(steps), m=step["minutes"], who=say(step["who"]), text=text(step["do"], language)))
            if step.get("why"):
                lines.append("   " + say("why", text=text(step["why"], language)))
            if step.get("wait"):
                lines.append("   " + say("wait", text=text(step["wait"], language)))
            if step.get("url"):
                lines.append("   " + step["url"])
            for label, value in step.get("copy", []):
                lines.append(f"   {label}: {value}")
            if step.get("check"):
                lines.append("   $ " + step["check"])
        lines.append(say("pitfalls"))
        lines += ["- " + text(item, language) for item in source["pitfalls"]]
        lines.append("")
    if not name:
        lines.append(say("mac"))
        lines += ["- " + text(item, language) for item in MAC_PITFALLS]
    return "\n".join(lines)


def for_page(config, language: str) -> dict:
    """The same guide, in the chosen language, for the Agent page."""
    page = {}
    for key, source in sources(config).items():
        page[key] = {
            "name": text(source["name"], language), "devices": text(source["devices"], language),
            "adds": text(source["adds"], language), "needs": text(source["needs"], language),
            "person_minutes": source["person_minutes"], "wait_minutes": source["wait_minutes"],
            "steps": [{"who": step["who"], "minutes": step["minutes"], "do": text(step["do"], language),
                       "why": text(step.get("why", ""), language), "wait": text(step.get("wait", ""), language),
                       "url": step.get("url"), "copy": [{"label": label, "value": value} for label, value in step.get("copy", [])]}
                      for step in source["steps"]],
            "pitfalls": [text(item, language) for item in source["pitfalls"]],
        }
    return page
