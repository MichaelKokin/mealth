"""The dashboard: a small read-only web server on 127.0.0.1, for this Mac only.

It answers only to localhost addresses (a guard against DNS rebinding), sends no data anywhere, and shows a
number only together with its source and date: rows without them never got into the store.
"""
from __future__ import annotations

import json
import mimetypes
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import connect, energy, insights, metrics, pulse
from .store import Store
from .timeutil import iso, utc_now

WEB = Path(__file__).resolve().parent / "web"
STATIC = {"/": "index.html", "/app.js": "app.js", "/style.css": "style.css", "/icon.svg": "icon.svg",
          "/heart.svg": "heart.svg", "/decor/grain.svg": "decor/grain.svg",
          **{f"/decor/{name}.webp": f"decor/{name}.webp" for name in ("pulse", "ribbon", "pearls")}}
SPARK_DAYS = 30
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def summary(store: Store, config) -> dict:
    language = config.language
    today = datetime.now(config.tz).date()  # the person's day, not the Mac's
    since = (today - timedelta(days=SPARK_DAYS)).isoformat()
    cards = []
    hidden = config.hidden()
    for row in store.latest(config.prefer):
        if row["metric"] in hidden:
            continue
        info = metrics.describe(row["metric"], language)
        spark = [{"day": item["day"], "value": item["value"]}
                 for item in store.daily(row["metric"], since, prefer=[row["route"]])
                 if (item["source"], item["route"]) == (row["source"], row["route"])]
        cards.append({**info, **row, "spark": spark, "today": row["day"] == today.isoformat()})
    order = {key: index for index, (key, _) in enumerate(metrics.GROUPS)}
    catalog = list(metrics.CATALOG)
    cards.sort(key=lambda card: (order.get(card["group"], 99),
                                 catalog.index(card["metric"]) if card["metric"] in catalog else 999))
    return {"language": language, "timezone": config.timezone_name, "generated_at": iso(utc_now()), "today": today.isoformat(),
            "groups": [{"key": key, "label": labels[language]} for key, labels in metrics.GROUPS],
            "cards": cards, "sources": store.sources(), "demo": getattr(config, "demo", False)}


def series(store: Store, config, metric: str, days: int) -> dict:
    if metric in config.hidden():
        return {**metrics.describe(metric, config.language), "rows": [], "hidden": True}
    since = (datetime.now(config.tz).date() - timedelta(days=max(1, min(days, 3650)))).isoformat()
    return {**metrics.describe(metric, config.language), "rows": store.daily(metric, since, prefer=config.prefer(metric))}


def demo_pulse() -> dict:
    """A pulse that is clearly fake, so the demo page can show the beating heart."""
    import math
    import time
    now = time.time()
    return {"live": True, "bpm": round(64 + 4 * math.sin(now / 9)), "time": iso(utc_now()), "age_seconds": 0,
            "source": "Polar H10 (demo)", "via": "MEALTH demo data, not a measurement", "demo": True}


PRIVACY = {
    "ru": ("MEALTH — конфиденциальность", "Что MEALTH делает с данными",
           ["MEALTH — личная страница здоровья, которая работает только на этом Маке, по адресу 127.0.0.1.",
            "Данные, полученные от производителей устройств, хранятся в папке data/ на этом Маке и никуда не отправляются.",
            "Ключи доступа хранятся в Связке ключей macOS. Их не видят ни страница, ни ИИ-агент.",
            "У MEALTH нет сервера, аналитики, рекламы и третьих лиц. Пользователь — единственный, кто видит данные.",
            "Чтобы всё удалить: отключи приложение в аккаунте производителя, удали записи «MEALTH …» из Связки ключей и папку MEALTH."]),
    "en": ("MEALTH — privacy", "What MEALTH does with data",
           ["MEALTH is a personal health page that runs only on this Mac, at 127.0.0.1.",
            "Data received from device makers is stored in the data/ folder on this Mac and is not sent anywhere.",
            "Access keys are kept in the macOS Keychain. Neither the page nor the AI agent sees them.",
            "MEALTH has no server, no analytics, no ads and no third parties. The user is the only one who sees the data.",
            "To remove everything: disconnect the app in the vendor account, delete the “MEALTH …” Keychain items and the MEALTH folder."]),
}


def privacy_page(language: str) -> str:
    """The page vendor forms ask for as a privacy policy and terms: plain words about local-only data."""
    import html
    title, heading, lines = PRIVACY["en" if language == "en" else "ru"]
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
                elif route.path == "/api/summary":
                    self.send_json(summary(store, config))
                elif route.path == "/api/series":
                    days = int(query.get("days", ["90"])[0])
                    self.send_json(series(store, config, query.get("metric", [""])[0], days))
                elif route.path == "/api/energy":
                    self.send_json(energy.summary(store, config))
                elif route.path == "/api/insights":
                    today = datetime.now(config.tz).date().isoformat()
                    self.send_json(insights.summary(store, config, today, energy.summary(store, config).get("days")))
                elif route.path == "/api/pulse":
                    demo_live = getattr(config, "demo", False) and (not config.data.get("plan") or "pulse" in config.data["plan"])
                    self.send_json(demo_pulse() if demo_live else pulse.latest(config.pulse_path))
                elif route.path == "/api/connect":
                    self.send_json(connect.status(config, store if not getattr(config, "demo", False) else Store(config.store_path),
                                                  pulse_path=config.pulse_path))
                elif route.path == "/privacy":
                    self.send_bytes(privacy_page(config.language).encode(), "text/html; charset=utf-8")
                else:
                    self.send_json({"error": "not found"}, 404)
            except ValueError:
                self.send_json({"error": "bad request"}, 400)

        def send_json(self, payload, status=200):
            body = json.dumps(payload, ensure_ascii=False).encode()
            self.send_bytes(body, "application/json; charset=utf-8", status)

        def send_file(self, path: Path):
            kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            if kind.startswith("text/") or kind.endswith("javascript"):
                kind += "; charset=utf-8"
            self.send_bytes(path.read_bytes(), kind)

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
