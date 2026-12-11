"""The dashboard: a small web server on 127.0.0.1, for this Mac only.

It answers only to localhost addresses (a guard against DNS rebinding), sends no data anywhere, and shows a
number only together with its source and date: rows without them never got into the store.

It reads, with a few small exceptions the page itself writes: a tap in the day journal (POST /api/journal), the
day's food total typed or pasted into the food field (POST /api/food, the same rows as `food add`), the language
chosen in the header (POST /api/language, kept in mealth.json), the person's decision on a lab row in the review queue
(POST /api/labs/review) and «Read new files» on «Labs» (POST /api/labs/scan), and the same two for a document on «Medical
record» (POST /api/medical/review, /api/medical/scan) with the questionnaire's answers (POST /api/medical/profile) and a topic's status the person chose (POST /api/medical/topic), the figure's base and which figure to show (POST
/api/figure/settings) and a measurement added on «Body» (POST /api/body/add). All
accept only JSON from the page's own origin, and only a little of it. GET /api/labs/file and /api/medical/file show a file
from records/labs or records/medical, and nothing outside them. The words of the page and of this module come from the language dictionaries (web/lang).
"""
from __future__ import annotations

import json
import mimetypes
import re
import threading
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import (about, backup, body, connect, daily, demo, energy, figure3d, food_log, i18n, insights, journal, labs, medical,
               metrics, models, overview, photo3d, pulse, records, setup, story, workouts)
from .store import Store
from .timeutil import iso, parse_time, utc_now

WEB = Path(__file__).resolve().parent / "web"
SCRIPTS = ("base.js", "charts.js", "figure.js", "body3d.js", "pages.js", "app.js")  # in this order: each may use the ones before
STATIC = {"/": "index.html", "/style.css": "style.css", "/icon.svg": "icon.svg", "/heart.svg": "heart.svg",
          "/decor/grain.svg": "decor/grain.svg", **{f"/{name}": name for name in SCRIPTS},
          **{f"/decor/{name}.webp": f"decor/{name}.webp" for name in ("pulse", "ribbon", "pearls", "heart", "capsule", "drop")}}
SPARK_DAYS = 30
WRITES = {"/api/journal": 1024, "/api/food": 8192, "/api/language": 256,  # the page's only writes, largest body in bytes
          "/api/labs/review": 2048, "/api/labs/scan": 64, "/api/medical/review": 16384, "/api/medical/scan": 64,
          "/api/medical/profile": 32768, "/api/medical/topic": 256, "/api/figure/settings": 2048, "/api/body/add": 1024,
          "/api/setup": 1024, "/api/model/test": 64, "/api/daily/run": 64, "/api/backup/run": 64, "/api/remove": 128}
FILE_TYPES = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".heic": "image/heic",
              ".heif": "image/heif", ".tif": "image/tiff", ".tiff": "image/tiff", ".webp": "image/webp"}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def summary(store: Store, config) -> dict:
    language = config.language
    today = datetime.now(config.tz).date()  # the person's day, not the Mac's
    since = (today - timedelta(days=SPARK_DAYS)).isoformat()
    cards = []
    hidden = config.hidden()
    for row in store.latest(config.prefer, config.highest):
        if row["metric"] in hidden:
            continue
        info = metrics.describe(row["metric"], language)
        if config.highest(row["metric"]):  # each day its largest count, whichever device it came from
            spark = [{"day": item["day"], "value": item["value"]}
                     for item in store.daily(row["metric"], since, highest=True)]
        else:
            spark = [{"day": item["day"], "value": item["value"]}
                     for item in store.daily(row["metric"], since, prefer=[row["route"]])
                     if (item["source"], item["route"]) == (row["source"], row["route"])]
        cards.append({**info, **row, "spark": spark, "today": row["day"] == today.isoformat()})
    order = {key: index for index, key in enumerate(metrics.GROUPS)}
    catalog = list(metrics.CATALOG)
    cards.sort(key=lambda card: (order.get(card["group"], 99),
                                 catalog.index(card["metric"]) if card["metric"] in catalog else 999))
    plan = config.data.get("plan") or []
    demo_mode = getattr(config, "demo", False)
    apple = {}
    if not demo_mode:  # how fresh Apple Health is: the last export and the last daily file
        from . import state
        routes = store.last_days()
        exported = (state.load(config).get("apple_health") or {}).get("exported_at")
        try:
            apple = {"export": parse_time(exported).astimezone(config.tz).date().isoformat() if exported else None,
                     "live": routes.get("Health Auto Export")}
        except ValueError:
            apple = {"export": None, "live": routes.get("Health Auto Export")}
        if not apple["export"] and routes.get("Apple Health export"):
            apple["export"] = routes["Apple Health export"]
    return {"language": language, "languages": i18n.available(), "timezone": config.timezone_name,
            "generated_at": iso(utc_now()), "today": today.isoformat(),
            "groups": [{"key": key, "label": i18n.say(language, "groups." + key)} for key in metrics.GROUPS],
            "cards": cards, "sources": store.sources(), "demo": demo_mode, "apple": apple,
            "profile": demo.PROFILE if demo_mode else config.profile,
            "food_field": (not plan or "food" in plan) and "eaten_kcal" not in config.skipped() | hidden}


def figure_payload(store: Store, config) -> dict:
    """The figure for «About me»: the measured numbers and the person's settings (the page builds the body), and the
    model from photos when the person chose it."""
    demo_mode = getattr(config, "demo", False)
    out = figure3d.figure(store, config, demo_mode)
    state = {"state": "none", "model": False, "show": "measurements", "support": photo3d.support()} if demo_mode else photo3d.follow(config)
    out["photos"] = {key: state.get(key) for key in ("state", "model", "show", "support", "fraction", "reason", "message")}
    out["photo_mesh"] = photo3d.model(config) if not demo_mode and state.get("show") == "photos" and state.get("model") else None
    return out


def figure_settings(config, values: dict) -> dict:
    """The base, the build and numbers set by hand (a figure preference, never a measurement), and which figure to show."""
    if "show" in values and not getattr(config, "demo", False):
        photo3d.choose(config, str(values["show"]))
    shaped = {key: values[key] for key in ("base", "build", "overrides") if key in values}
    return {"figure": figure3d.change(config, shaped) if shaped else figure3d.settings(config, getattr(config, "demo", False))}


_busy = threading.Lock()


def _background(work) -> bool:
    """One long task at a time (the daily run, a backup), off the request thread; the page asks again for the result."""
    if not _busy.acquire(blocking=False):
        return False

    def go():
        try:
            work()
        except Exception:  # noqa: BLE001 (logged by the task itself; the page reads the outcome from /api/agent)
            pass
        finally:
            _busy.release()
    threading.Thread(target=go, daemon=True).start()
    return True


def agent_write(store: Store, config, path: str, values: dict) -> dict:
    """The Agent tab's writes. The demo shows them but keeps nothing and calls nothing."""
    demo_mode = getattr(config, "demo", False)
    if path == "/api/setup":
        step = str(values.get("step") or "")
        if step not in setup.STEPS:
            raise ValueError("step")
        fields = values.get("values") if isinstance(values.get("values"), dict) else {}
        return setup.apply(config, step, fields, demo=demo_mode)
    if demo_mode:
        return {"demo": True}
    if path == "/api/model/test":
        return models.hello(config)
    if path == "/api/daily/run":
        return {"started": _background(lambda: daily.run_all(store, config))}
    if path == "/api/backup/run":
        return {"started": _background(lambda: backup.run_backup(config))}
    return backup.remove_everything(config, str(values.get("confirm") or ""))


def journal_path(config):
    return journal.path_for(config, getattr(config, "demo", False))


def save_food(store: Store, config, values: dict) -> dict:
    """The food field: a bare number for the chosen day, or diary lines that name their own days."""
    demo = getattr(config, "demo", False)
    source = i18n.say(config.language, "food.pageSource") + (" (demo)" if demo else "")
    rows = food_log.from_page(values.get("text"), values.get("day"), config.tz, source,
                              via=i18n.say(config.language, "demo.via") if demo else "food diary")
    rows = [row for row in rows if row["metric"] not in config.skipped()]  # «skip»: never collected, as with food add
    store.add(rows)
    saved = {}
    for row in rows:
        entry = saved.setdefault(row["day"], {"day": row["day"], "final": row["note"] == "final"})
        entry[{"eaten_kcal": "kcal", "target_kcal": "target"}.get(row["metric"], row["metric"])] = row["value"]
    return {"saved": list(saved.values()), "source": source}


def choose_language(config, code) -> dict:
    """The language picked in the header: kept in mealth.json, so the page, the guide and the agent all follow it."""
    if not i18n.known(code):
        raise ValueError("Unknown language")
    if config.data.get("language") != code:
        config.data["language"] = code
        config.save()
    return {"language": code}


def series(store: Store, config, metric: str, days: int) -> dict:
    if metric in config.hidden():
        return {**metrics.describe(metric, config.language), "rows": [], "hidden": True}
    since = (datetime.now(config.tz).date() - timedelta(days=max(1, min(days, 3650)))).isoformat()
    return {**metrics.describe(metric, config.language), "rows": store.daily(metric, since, prefer=config.prefer(metric),
                                                                         highest=config.highest(metric))}


def demo_pulse() -> dict:
    """A pulse that is clearly fake, so the demo page can show the beating heart."""
    import math
    import time
    now = time.time()
    return {"live": True, "bpm": round(64 + 4 * math.sin(now / 9)), "time": iso(utc_now()), "age_seconds": 0,
            "source": "Polar H10 (demo)", "via": "MEALTH demo data, not a measurement", "demo": True}


def privacy_page(language: str) -> str:
    """The page vendor forms ask for as a privacy policy and terms: plain words about local-only data."""
    import html
    say = lambda key: i18n.say(language, "privacy." + key)  # noqa: E731
    title, heading, lines = say("title"), say("heading"), i18n.lookup(i18n.words(language), "privacy.lines") or []
    items = "".join(f"<li>{html.escape(line)}</li>" for line in lines)
    return (f'<!doctype html><html lang="{language}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title>'
            f'<link rel="icon" href="/icon.svg"><link rel="stylesheet" href="/style.css"></head>'
            f'<body class="plain"><main class="wrap prose"><p class="kicker">MEALTH</p><h1>{html.escape(heading)}</h1>'
            f'<ul>{items}</ul><p><a href="/">← MEALTH</a></p></main></body></html>')


def make_handler(store: Store, config, port: int):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            if self.headers.get("Host") not in hosts:
                self.send_json({"error": "open the dashboard at http://127.0.0.1:%d/" % port}, 403)
                return
            route = urlsplit(self.path)
            query = parse_qs(route.query)
            if route.path.startswith("/api/"):
                config.refresh()
            try:
                if route.path in STATIC:
                    self.send_file(WEB / STATIC[route.path])
                elif route.path.startswith("/lang/") and route.path.endswith(".json") and i18n.known(route.path[6:-5]):
                    self.send_file(i18n.LANG_DIR / (route.path[6:-5] + ".json"))
                elif route.path == "/api/ping":  # how the Mac app tells this page from another program on the port
                    self.send_json({"app": "mealth", "demo": bool(getattr(config, "demo", False))})
                elif route.path == "/api/summary":
                    self.send_json(summary(store, config))
                elif route.path == "/api/series":
                    days = int(query.get("days", ["90"])[0])
                    self.send_json(series(store, config, query.get("metric", [""])[0], days))
                elif route.path == "/api/workouts":
                    days = max(1, min(int(query.get("days", ["30"])[0]), 3650))
                    self.send_json(workouts.summary(store, config, days))
                elif route.path == "/api/story":
                    self.send_json(story.summary(store, config))
                elif route.path == "/api/day":
                    day = query.get("day", [""])[0]
                    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
                        raise ValueError("day must be YYYY-MM-DD")
                    date.fromisoformat(day)
                    self.send_json(story.day(store, config, day))
                elif route.path == "/api/energy":
                    self.send_json(energy.summary(store, config))
                elif route.path == "/api/insights":
                    today = datetime.now(config.tz).date().isoformat()
                    self.send_json(insights.summary(store, config, today, energy.summary(store, config).get("days"),
                                                    journal.journal(journal_path(config))))
                elif route.path == "/api/journal":
                    self.send_json(journal.summary(journal_path(config), datetime.now(config.tz).date()))
                elif route.path == "/api/pulse":
                    demo_live = getattr(config, "demo", False) and (not config.data.get("plan") or "pulse" in config.data["plan"])
                    self.send_json(demo_pulse() if demo_live else pulse.latest(config.pulse_path))
                elif route.path == "/api/connect":
                    self.send_json(connect.status(config, store if not getattr(config, "demo", False) else Store(config.store_path),
                                                  pulse_path=config.pulse_path))
                elif route.path == "/api/records":
                    self.send_json(records.listing(config, getattr(config, "demo", False)))
                elif route.path == "/api/labs":
                    self.send_json(labs.summary(config, getattr(config, "demo", False)))
                elif route.path == "/api/labs/file":
                    self.send_lab_file(query.get("name", [""])[0])
                elif route.path == "/api/medical":
                    self.send_json(medical.summary(config, getattr(config, "demo", False)))
                elif route.path == "/api/medical/file":
                    self.send_lab_file(query.get("name", [""])[0], medical.folder(config, getattr(config, "demo", False)))
                elif route.path == "/api/overview":
                    self.send_json(overview.build(store, config, getattr(config, "demo", False)))
                elif route.path == "/api/figure":
                    self.send_json(figure_payload(store, config))
                elif route.path == "/api/figure/model":
                    self.send_figure_file(store)
                elif route.path == "/api/agent":
                    self.send_json(setup.payload(store, config, getattr(config, "demo", False)))
                elif route.path == "/api/about":
                    self.send_json({"numbers": about.numbers(store, config, getattr(config, "demo", False))})
                elif route.path == "/privacy":
                    self.send_bytes(privacy_page(config.language).encode(), "text/html; charset=utf-8")
                else:
                    self.send_json({"error": "not found"}, 404)
            except ValueError:
                self.send_json({"error": "bad request"}, 400)

        def do_POST(self):
            """The page's writes. Same origin only (the Origin header must be this page's own address), JSON only,
            and a small body: a page on another site cannot write here, and nothing large is read."""
            path = urlsplit(self.path).path
            host = self.headers.get("Host")
            if path not in WRITES:
                self.send_json({"error": "not found"}, 404)
                return
            if host not in hosts or self.headers.get("Origin") != "http://" + host:
                self.send_json({"error": "forbidden"}, 403)
                return
            if self.headers.get_content_type() != "application/json":
                self.send_json({"error": "expected JSON"}, 415)
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if not 0 < length <= WRITES[path]:
                self.send_json({"error": "too large" if length > WRITES[path] else "empty"}, 413 if length > 0 else 400)
                return
            try:
                values = json.loads(self.rfile.read(length))
                if not isinstance(values, dict):
                    raise ValueError("Expected an object")
                config.refresh()
                if path == "/api/journal":
                    reply = journal.mark(journal_path(config), config.tz, values.get("day"), values.get("habit"),
                                         values.get("value", True), values.get("none"))
                elif path == "/api/language":
                    reply = choose_language(config, values.get("language"))
                elif path == "/api/labs/review":
                    fields = values.get("values")
                    reply = labs.review(config, str(values.get("id") or ""), str(values.get("action") or ""),
                                        fields if isinstance(fields, dict) else None, getattr(config, "demo", False))
                elif path == "/api/labs/scan":
                    reply = labs.scan_in_background(config, getattr(config, "demo", False))
                elif path == "/api/medical/review":
                    fields = values.get("values")
                    reply = medical.review(config, str(values.get("id") or ""), str(values.get("action") or ""),
                                           fields if isinstance(fields, dict) else None, getattr(config, "demo", False))
                elif path == "/api/medical/scan":
                    reply = medical.scan_in_background(config, getattr(config, "demo", False))
                elif path == "/api/medical/topic":
                    reply = {"topic_status": medical.set_topic_status(config, str(values.get("topic") or ""), values.get("status") or None,
                                                                      getattr(config, "demo", False))}
                elif path == "/api/figure/settings":
                    reply = figure_settings(config, values)
                elif path == "/api/body/add":
                    raw = values.get("values") if isinstance(values.get("values"), dict) else {}
                    numbers = {key: float(raw[key]) for key in metrics.MEASUREMENTS if isinstance(raw.get(key), (int, float))}
                    rows = body.entries(str(values.get("day") or ""), numbers, values.get("source"), config.tz)
                    rows = [row for row in rows if row["metric"] not in config.skipped()]
                    reply = {"saved": store.add(rows), "values": {row["metric"]: row["value"] for row in rows}}
                elif path in ("/api/setup", "/api/model/test", "/api/daily/run", "/api/backup/run", "/api/remove"):
                    reply = agent_write(store, config, path, values)
                elif path == "/api/medical/profile":
                    reply = {"profile": medical.set_profile(config, values.get("profile"), getattr(config, "demo", False))}
                else:
                    reply = save_food(store, config, values)
            except food_log.LineError as error:
                self.send_json({"error": "bad request", "reason": error.reason}, 400)
                return
            except KeyError:
                self.send_json({"error": "not found"}, 404)
                return
            except (ValueError, TypeError) as error:
                self.send_json({"error": "bad request", **({"field": str(error)} if path in ("/api/labs/review", "/api/medical/review", "/api/medical/profile", "/api/medical/topic") else {})}, 400)
                return
            except OSError:
                self.send_json({"error": "not saved"}, 500)
                return
            self.send_json(reply)

        def send_json(self, payload, status=200):
            body = json.dumps(payload, ensure_ascii=False).encode()
            self.send_bytes(body, "application/json; charset=utf-8", status)

        def send_file(self, path: Path):
            kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            if kind.startswith("text/") or kind.endswith("javascript"):
                kind += "; charset=utf-8"
            self.send_bytes(path.read_bytes(), kind)

        def send_figure_file(self, store):
            """The model from photos as USDZ. The figure from measurements is exported by the page itself, as GLB of the
            shape on screen (tuned or not)."""
            usdz = photo3d.folder(config) / "model.usdz"
            if getattr(config, "demo", False) or not usdz.is_file():
                self.send_json({"error": "not found"}, 404)
                return
            body_bytes = usdz.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "model/vnd.usdz+zip")
            self.send_header("Content-Length", str(len(body_bytes)))
            self.send_header("Content-Disposition", 'attachment; filename="mealth-figure.usdz"')
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body_bytes)

        def send_lab_file(self, name: str, folder: Path | None = None):
            """One file of the labs (or medical) folder, shown in the browser. Only a file inside that folder, of a known type."""
            base = (folder or labs.folder(config, getattr(config, "demo", False))).resolve()
            path = (base / name).resolve() if name else base
            kind = FILE_TYPES.get(path.suffix.casefold())
            if not kind or base not in path.parents or not path.is_file():
                self.send_json({"error": "not found"}, 404)
                return
            body = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Disposition", "inline")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(body)

        def send_bytes(self, body, kind, status=200):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(body)

    return Handler


def serve(store: Store, config, port: int) -> ThreadingHTTPServer:
    try:
        return ThreadingHTTPServer(("127.0.0.1", port), make_handler(store, config, port))
    except OSError as error:
        if error.errno in (48, 98):  # EADDRINUSE on macOS / Linux
            raise PortBusy(port) from None
        raise


class PortBusy(RuntimeError):
    def __init__(self, port):
        super().__init__(f"Port {port} is already used by another program. Pick a free one: set \"port\" in "
                         f"mealth.json or pass --port. Do not open the other program's page.")
