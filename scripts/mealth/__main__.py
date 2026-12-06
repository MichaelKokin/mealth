"""MEALTH command line. Run from the project folder (or set MEALTH_HOME):

    python3 -m mealth init [--timezone Europe/Berlin] [--language ru|en]
    python3 -m mealth status
    python3 -m mealth connect oura|whoop|withings|garmin [--paste]     (in your own Terminal)
    python3 -m mealth sync [oura whoop withings garmin] [--days 30]
    python3 -m mealth import-apple path/to/export.zip [--if-changed]
    python3 -m mealth food add --day YYYY-MM-DD --kcal N [--protein G ...] --source "..." [--final]
    python3 -m mealth garmin inspect daily-summaries [--days 3]
    python3 -m mealth energy
    python3 -m mealth demo                       (fills data/demo.sqlite3 with labelled sample data)
    python3 -m mealth serve [--demo]             (http://127.0.0.1:8780/)
    python3 -m mealth services print|install --yes|uninstall
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import config as config_module
from . import energy, food_log, oauth, services
from .http import ApiError
from .store import ProvenanceError, Store

SOURCES = ("oura", "whoop", "withings", "garmin")


def _adapter(name):
    from .sources import garmin, oura, whoop, withings
    return {"oura": oura, "whoop": whoop, "withings": withings, "garmin": garmin}[name]


def cmd_init(args, cfg):
    if args.timezone:
        cfg.data["timezone"] = args.timezone
    elif not cfg.data.get("timezone"):
        cfg.data["timezone"] = config_module.system_timezone()
    if args.language:
        cfg.data["language"] = args.language
    cfg.tz  # raises for an unknown zone name
    cfg.save()
    gitignore = cfg.root / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text("data/\n__pycache__/\n*.pyc\n")
    Store(cfg.store_path)
    print(json.dumps({"project": str(cfg.root), "timezone": cfg.timezone_name, "language": cfg.language,
                      "store": str(cfg.store_path)}, ensure_ascii=False, indent=1))


def cmd_status(args, cfg):
    store = Store(cfg.store_path)
    from . import keychain
    saved = {}
    for name in [name for name in SOURCES if name in cfg.enabled_sources()]:
        account = "personal-api" if name == "garmin" else oauth.ACCOUNT
        label = {"oura": "Oura", "whoop": "WHOOP", "withings": "Withings", "garmin": "Garmin"}[name]
        try:
            saved[name] = keychain.load(keychain.service_name(label), account) is not None
        except Exception:  # noqa: BLE001  status must never fail on the Keychain
            saved[name] = "unknown"
    print(json.dumps({"project": str(cfg.root), "timezone": cfg.timezone_name, "enabled": cfg.enabled_sources(),
                      "keychain": saved, "sources": store.sources()}, ensure_ascii=False, indent=1))


def cmd_connect(args, cfg):
    if args.source == "garmin":
        _adapter("garmin").connect()
        return
    provider = _adapter(args.source).PROVIDER
    oauth.connect(provider, args.port or cfg.data.get("callback_port", 8781), paste=args.paste, redirect=args.redirect)
    cfg.data.setdefault("sources", {}).setdefault(args.source, {})["enabled"] = True
    cfg.save()


def cmd_sync(args, cfg):
    store = Store(cfg.store_path)
    from .sources.garmin import NeedsKey
    unknown = [name for name in args.sources if name not in SOURCES]
    if unknown:
        raise ValueError("unknown source: " + ", ".join(unknown))
    names = args.sources or [name for name in cfg.enabled_sources() if name in SOURCES]
    if not names:
        print("No API sources enabled in mealth.json. Apple Health is imported with import-apple.")
        return 0
    status = 0
    for name in names:
        def token_for(provider):
            return oauth.access_token(provider, cfg.data_dir)
        try:
            count = _adapter(name).sync(store, cfg, token_for, days=args.days)
            print(f"{name}: {count} observations")
        except oauth.RefreshDeferred:
            print(f"{name}: the Mac is in a dark wake, will try later")
        except (oauth.NeedsAuthorization, NeedsKey):
            print(f"{name}: needs authorization. In Terminal: python3 -m mealth connect {name}")
            status = 2
        except ApiError as error:
            hint = {403: "missing permission or expired membership", 429: "rate limited, try later"}.get(error.status, "")
            print(f"{name}: {error} {hint}".strip())
            status = 1
        except ProvenanceError as error:
            print(f"{name}: refused a row without provenance: {error}")
            status = 1
    return status


def cmd_import_apple(args, cfg):
    from .sources import apple_health
    path = Path(args.path).expanduser()
    stamp_file = cfg.data_dir / "apple-import.json"
    info = path.stat()
    signature = {"name": path.name, "size": info.st_size, "mtime_ns": info.st_mtime_ns}
    if args.if_changed and stamp_file.is_file() and json.loads(stamp_file.read_text()) == signature:
        return 0
    result = apple_health.import_export(Store(cfg.store_path), cfg, path)
    stamp_file.write_text(json.dumps(signature))
    os.chmod(stamp_file, 0o600)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0


def cmd_food(args, cfg):
    values = {key: getattr(args, key) for key in food_log.LIMITS}
    rows = food_log.entries(args.day, values, args.source, cfg.tz, reported_at=args.reported_at, final=args.final)
    Store(cfg.store_path).add(rows)
    print(f"Saved {len(rows)} values for {args.day} from «{args.source}»" + (" (final)" if rows[0]["note"] == "final" else ""))


def cmd_garmin(args, cfg):
    from datetime import date, timedelta

    from . import jsonmap
    from .sources import garmin
    token = garmin.access_token()
    end = date.today()
    replies = garmin.fetch(args.endpoint, token, end - timedelta(days=args.days), end)
    path = garmin.save_raw(cfg.data_dir / "raw", args.endpoint, replies)
    print(f"Saved the raw reply to {path} (stays on this Mac). Fields of the first reply:")
    for line in jsonmap.outline(replies[0] if replies else {}):
        print("  " + line)


def cmd_energy(args, cfg):
    print(json.dumps(energy.summary(Store(cfg.store_path), cfg), ensure_ascii=False, indent=1))


def cmd_demo(args, cfg):
    from . import demo
    store = Store(cfg.data_dir / "demo.sqlite3")
    print(f"Demo store: {store.add(demo.rows(cfg.tz, language=cfg.language))} labelled sample rows. Run: python3 -m mealth serve --demo")


def cmd_serve(args, cfg):
    from . import server
    port = args.port or cfg.data.get("port", 8780)
    path = cfg.data_dir / "demo.sqlite3" if args.demo else cfg.store_path
    cfg.demo = args.demo
    try:
        httpd = server.serve(Store(path), cfg, port)
    except server.PortBusy as error:
        print(error, file=sys.stderr)
        return 1
    print(f"MEALTH: http://127.0.0.1:{port}/" + (" (demo data)" if args.demo else ""), flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


def cmd_services(args, cfg):
    if args.action == "print":
        import plistlib
        for plist in services.plists(cfg).values():
            print(plistlib.dumps(plist).decode())
    elif args.action == "install":
        if not args.yes:
            raise SystemExit("Installing background services changes your Mac's login items. Add --yes after the "
                             "person has agreed.")
        print("Installed: " + ", ".join(services.install(cfg)))
    else:
        print("Removed: " + ", ".join(services.uninstall()) or "nothing")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mealth", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("init")
    p.add_argument("--timezone")
    p.add_argument("--language", choices=("ru", "en"))
    sub.add_parser("status")
    p = sub.add_parser("connect")
    p.add_argument("source", choices=SOURCES)
    p.add_argument("--paste", action="store_true", help="paste the redirected address instead of a local listener")
    p.add_argument("--redirect", help="with --paste: the exact redirect address registered with the vendor")
    p.add_argument("--port", type=int)
    p = sub.add_parser("sync")
    p.add_argument("sources", nargs="*", metavar="source", help="oura, whoop, withings, garmin")
    p.add_argument("--days", type=int, default=30)
    p = sub.add_parser("import-apple")
    p.add_argument("path")
    p.add_argument("--if-changed", action="store_true")
    p = sub.add_parser("food")
    food_sub = p.add_subparsers(dest="action", required=True)
    f = food_sub.add_parser("add")
    f.add_argument("--day", required=True)
    f.add_argument("--kcal", type=float, required=True)
    for key in ("protein", "fat", "fiber", "target"):
        f.add_argument("--" + key, type=float)
    f.add_argument("--source", required=True, help='where the total comes from, e.g. "ChatGPT · food diary"')
    f.add_argument("--reported-at", help="ISO time the total was stated (default: now)")
    f.add_argument("--final", action="store_true", help="the day is complete")
    p = sub.add_parser("garmin")
    g = p.add_subparsers(dest="action", required=True).add_parser("inspect")
    g.add_argument("endpoint")
    g.add_argument("--days", type=int, default=2)
    sub.add_parser("energy")
    sub.add_parser("demo")
    p = sub.add_parser("serve")
    p.add_argument("--port", type=int)
    p.add_argument("--demo", action="store_true")
    p = sub.add_parser("services")
    p.add_argument("action", choices=("print", "install", "uninstall"))
    p.add_argument("--yes", action="store_true")
    args = parser.parse_args(argv)
    if getattr(args, "days", 1) is not None and getattr(args, "days", 1) < 1:
        parser.error("--days must be positive")
    cfg = config_module.Config()
    handler = {"init": cmd_init, "status": cmd_status, "connect": cmd_connect, "sync": cmd_sync,
               "import-apple": cmd_import_apple, "food": cmd_food, "garmin": cmd_garmin, "energy": cmd_energy,
               "demo": cmd_demo, "serve": cmd_serve, "services": cmd_services}[args.command]
    try:
        return handler(args, cfg) or 0
    except (ValueError, ProvenanceError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
