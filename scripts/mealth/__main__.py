"""MEALTH command line. Run from the project folder (or set MEALTH_HOME):

    python3 -m mealth init [--timezone Europe/Berlin] [--language en|ru|es|…] [--name "…"] [--born YYYY[-MM-DD]]
    python3 -m mealth status [--demo]
    python3 -m mealth connect oura|whoop|withings|garmin [--paste] [--no-sync]  (own Terminal; loads the first days)
    python3 -m mealth sync [oura whoop withings garmin apple_live] [--days 30]
                                                 (apple_live: Health Auto Export files in iCloud, read when present)
    python3 -m mealth import-apple path/to/export.zip [--if-changed]
    python3 -m mealth import-apple --find        (exports in Downloads and the top of iCloud Drive)
    python3 -m mealth import-apple --auto        (imports the newest of those if it is new; what the service runs)
    python3 -m mealth guide [source]             (steps, values to paste, minutes, known pitfalls)
    python3 -m mealth food add --day YYYY-MM-DD --kcal N [--protein G ...] --source "..." [--final]
    python3 -m mealth body add --day YYYY-MM-DD [--height CM] [--chest CM] [--waist CM] ... --source "tape measure"
    python3 -m mealth garmin inspect daily-summaries [--days 3]
    python3 -m mealth energy
    python3 -m mealth labs scan|status|queue [--demo]  (lab PDFs and photos in records/labs, read on this Mac)
    python3 -m mealth labs propose ID --name "…" --value N --unit U [--low N] [--high N] --date YYYY-MM-DD
    python3 -m mealth labs add FILE --page N --name "…" --value N --unit U [--low N] [--high N] --date YYYY-MM-DD
                                                 (the agent's reading; it waits on «Labs» until the person confirms)
    python3 -m mealth demo                       (fills data/demo.sqlite3 and data/demo-journal.json with labelled sample data)
    python3 -m mealth serve [--demo]             (http://127.0.0.1:8780/)
    python3 -m mealth services print|install --yes|uninstall
    python3 -m mealth app build --yes [--dest ~/Applications] [--url http://127.0.0.1:PORT/] | start | remove
                                                 (MEALTH.app, the page in its own window)
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from . import body, energy, food_log, guide, i18n, labs, metrics, oauth, records, services, state
from . import config as config_module
from .http import ApiError
from .store import ProvenanceError, Store

SOURCES = ("oura", "whoop", "withings", "garmin")
LOCAL = ("apple_live",)  # read from files on this Mac, no account and no key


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
    profile = dict(cfg.data.get("profile") or {})
    if args.name is not None:
        profile["name"] = args.name.strip() or None
    if args.born is not None:
        if args.born and not config_module.BORN.match(args.born):
            raise ValueError("--born expects YYYY or YYYY-MM-DD")
        profile["born"] = args.born or None
    cfg.data["profile"] = {key: value for key, value in profile.items() if value}
    cfg.tz  # raises for an unknown zone name
    cfg.save()
    # data/ and records/ hold health data: never in git, also in a project made before records/ existed.
    gitignore = cfg.root / ".gitignore"
    lines = gitignore.read_text().splitlines() if gitignore.exists() else ["__pycache__/", "*.pyc"]
    missing = [line for line in ("data/", "records/") if line not in lines]
    if missing or not gitignore.exists():
        gitignore.write_text("\n".join(missing + lines) + "\n")
    records.create(cfg)
    Store(cfg.store_path)
    print(json.dumps({"project": str(cfg.root), "timezone": cfg.timezone_name, "language": cfg.language,
                      "profile": cfg.profile, "store": str(cfg.store_path), "records": str(cfg.records_dir)},
                     ensure_ascii=False, indent=1))


def cmd_status(args, cfg):
    store = Store(cfg.data_dir / "demo.sqlite3" if args.demo else cfg.store_path)
    from . import keychain
    saved = {}
    for name in [name for name in SOURCES if name in cfg.enabled_sources()]:
        account = "personal-api" if name == "garmin" else oauth.ACCOUNT
        label = {"oura": "Oura", "whoop": "WHOOP", "withings": "Withings", "garmin": "Garmin"}[name]
        try:
            saved[name] = keychain.exists(keychain.service_name(label), account)  # never reads the secret
        except Exception:  # noqa: BLE001  status must never fail on the Keychain
            saved[name] = "unknown"
    print(json.dumps({"project": str(cfg.root), "timezone": cfg.timezone_name, "enabled": cfg.enabled_sources(),
                      "keychain": saved, "sources": store.sources()}, ensure_ascii=False, indent=1))


def cmd_connect(args, cfg):
    if args.source == "garmin":
        _adapter("garmin").connect()
        cfg.data.setdefault("sources", {}).setdefault("garmin", {})["enabled"] = True
        cfg.save()
        state.record(cfg, "garmin", extra={"connected_at": state.iso(state.utc_now())})
        return
    provider = _adapter(args.source).PROVIDER
    oauth.connect(provider, args.port or cfg.data.get("callback_port", 8781), paste=args.paste, redirect=args.redirect)
    cfg.data.setdefault("sources", {}).setdefault(args.source, {})["enabled"] = True
    cfg.save()
    state.record(cfg, args.source, extra={"connected_at": state.iso(state.utc_now())})
    if args.no_sync:
        return 0
    # The first load runs here, in the person's own Terminal, so it does not wait for the agent.
    days = FIRST_SYNC_DAYS.get(args.source, 90)
    print(f"Loading the last {days} days from {provider['label']}…")
    if cmd_sync(argparse.Namespace(sources=[args.source], days=days), cfg):
        print(f"Connected, but the first load did not finish. Tell the agent; it runs: python3 -m mealth sync {args.source}")
    return 0


FIRST_SYNC_DAYS = {"oura": 90, "whoop": 90, "withings": 365}


def cmd_sync(args, cfg):
    store = Store(cfg.store_path, skip=cfg.skipped())
    from .sources.garmin import NeedsKey
    unknown = [name for name in args.sources if name not in SOURCES + LOCAL]
    if unknown:
        raise ValueError("unknown source: " + ", ".join(unknown))
    names = args.sources or [name for name in cfg.enabled_sources() if name in SOURCES] + \
        (["apple_live"] if _apple_live_wanted(cfg) else [])
    if not names:
        print("No API sources enabled in mealth.json. Apple Health is imported with import-apple.")
        return 0
    status = 0
    for name in names:
        if name == "apple_live":
            status = max(status, _sync_apple_live(store, cfg))
            continue
        def token_for(provider):
            return oauth.access_token(provider, cfg.data_dir)
        try:
            count = _adapter(name).sync(store, cfg, token_for, days=args.days)
            print(f"{name}: {count} observations")
            state.record(cfg, name, rows=count)
        except oauth.RefreshDeferred:
            print(f"{name}: the Mac is in a dark wake, will try later")
            state.record(cfg, name, error="deferred")
        except (oauth.NeedsAuthorization, NeedsKey):
            print(f"{name}: needs authorization. In Terminal: python3 -m mealth connect {name}")
            state.record(cfg, name, error="needs_key" if name == "garmin" else "needs_authorization")
            status = 2
        except ApiError as error:
            hint = {403: "missing permission or expired membership", 429: "rate limited, try later"}.get(error.status, "")
            print(f"{name}: {error} {hint}".strip())
            kind = {403: "scope", 429: "rate_limit", 0: "network"}.get(error.status, "other")
            state.record(cfg, name, error=kind, detail=str(error))
            status = 1
        except ProvenanceError as error:
            print(f"{name}: refused a row without provenance: {error}")
            state.record(cfg, name, error="other", detail=str(error))
            status = 1
        except SystemExit as error:  # Garmin without a field mapping
            print(f"{name}: {error}")
            state.record(cfg, name, error="no_map" if name == "garmin" else "other")
            status = 1
    return status


def _apple_live_wanted(cfg) -> bool:
    """Health Auto Export is read when the person planned it, turned it on, or its iCloud folder is on this Mac."""
    from .sources import health_auto_export as live
    entry = cfg.source("apple_live")
    if entry.get("enabled") is False:
        return False
    return bool(entry.get("enabled") or "apple_live" in (cfg.data.get("plan") or []) or live.folders(cfg))


def _sync_apple_live(store, cfg) -> int:
    from .sources import health_auto_export as live
    places = live.folders(cfg)
    if not places:
        print("apple_live: no Health Auto Export folder in iCloud on this Mac yet")
        state.record(cfg, "apple_live", error="no_files")
        return 1
    result = live.sync(store, cfg, places)
    waiting = f", {result['waiting']} still downloading from iCloud" if result["waiting"] else ""
    print(f"apple_live: {result['files']} new files, {result['rows']} observations{waiting}")
    for line in result.get("errors", []):
        print(f"  skipped {line}")
    extra = {"last_file": result["last_file"], "waiting": result["waiting"]}
    if result["files"]:
        state.record(cfg, "apple_live", rows=result["rows"], extra={**extra, "last_day": result["last_day"]})
    elif result["last_file"] is None and not result["waiting"]:
        state.record(cfg, "apple_live", error="no_files", extra=extra)
        return 1
    elif result["bad"]:
        state.record(cfg, "apple_live", error="other", detail="; ".join(result.get("errors", [])), extra=extra)
    else:
        state.record(cfg, "apple_live", extra=extra)  # nothing new: the last good read stays, an old error goes
    return 1 if result["bad"] and not result["files"] else 0


def cmd_import_apple(args, cfg):
    from .sources import apple_health
    places = apple_health.places(cfg)
    if args.auto:
        found = [item for item in apple_health.find_exports(places) if not item["in_icloud_only"]] or \
            apple_health.find_exports(places)
        if not found:
            return 0  # the service runs on every change in Downloads: nothing new is the usual answer
        args.path, args.if_changed = found[0]["path"], True
    elif args.find or not args.path:
        found = apple_health.find_exports(places)
        print(json.dumps({"looked_in": places, "found": found}, ensure_ascii=False, indent=1))
        return 0 if found else 3
    path = Path(args.path).expanduser()
    if not path.is_file():
        state.record(cfg, "apple_health", error="not_an_export", detail="file not found")
        print(f"No file at {path}", file=sys.stderr)
        return 1
    if apple_health.in_icloud_only(path):
        print("The file is still in iCloud. Downloading it to this Mac…", file=sys.stderr, flush=True)
        if not apple_health.download_from_icloud(path):
            state.record(cfg, "apple_health", error="icloud")
            print("Still not downloaded. In Finder, open iCloud Drive and click the cloud icon next to the file.",
                  file=sys.stderr)
            return 1
    stamp_file = cfg.data_dir / "apple-import.json"
    info = path.stat()
    signature = {"name": path.name, "size": info.st_size, "mtime_ns": info.st_mtime_ns}
    if args.if_changed and stamp_file.is_file() and json.loads(stamp_file.read_text()).get("size") == info.st_size \
            and json.loads(stamp_file.read_text()).get("mtime_ns") == info.st_mtime_ns:
        return 0
    print(f"Reading {info.st_size / 1e6:.0f} MB; a big export takes a few minutes…", file=sys.stderr, flush=True)
    started = time.monotonic()
    try:
        result = apple_health.import_export(Store(cfg.store_path, skip=cfg.skipped()), cfg, path,
                                            progress=lambda n: print(f"  {n:,} records…", file=sys.stderr, flush=True))
    except (ValueError, OSError) as error:
        state.record(cfg, "apple_health", error="not_an_export", detail=str(error))
        raise
    result["seconds"] = round(time.monotonic() - started)
    stamp_file.write_text(json.dumps({**signature, "exported_at": result["exported_at"]}))
    os.chmod(stamp_file, 0o600)
    state.record(cfg, "apple_health", rows=result["rows"],
                 extra={"exported_at": result["exported_at"], "sources": result.get("sources", [])})
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0


def cmd_food(args, cfg):
    values = {key: getattr(args, key) for key in food_log.LIMITS}
    rows = food_log.entries(args.day, values, args.source, cfg.tz, reported_at=args.reported_at, final=args.final)
    Store(cfg.store_path, skip=cfg.skipped()).add(rows)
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


def cmd_guide(args, cfg):
    if args.source and args.source not in guide.ORDER:
        raise ValueError("unknown source: " + args.source + " (" + ", ".join(guide.ORDER) + ")")
    if args.json:
        print(json.dumps(guide.for_page(cfg, args.lang or cfg.language).get(args.source) if args.source
                         else guide.for_page(cfg, args.lang or cfg.language), ensure_ascii=False, indent=1))
    else:
        print(guide.describe(cfg, args.source, args.lang))
    return 0


def cmd_body(args, cfg):
    values = {key: getattr(args, key) for key in metrics.MEASUREMENTS if getattr(args, key) is not None}
    rows = body.entries(args.day, values, args.source, cfg.tz)
    rows = [row for row in rows if row["metric"] not in cfg.skipped()]
    count = Store(cfg.store_path).add(rows)
    print(json.dumps({"saved": count, "day": args.day, "values": {row["metric"]: row["value"] for row in rows},
                      "source": args.source}, ensure_ascii=False))


def cmd_energy(args, cfg):
    print(json.dumps(energy.summary(Store(cfg.store_path), cfg), ensure_ascii=False, indent=1))


def cmd_demo(args, cfg):
    from . import demo
    store = Store(cfg.data_dir / "demo.sqlite3")
    plan = cfg.data.get("plan") or []
    rows = demo.rows(cfg.tz, language=cfg.language, food=not plan or "food" in plan)
    print(f"Demo store: {store.add(rows)} labelled sample rows in {store.path}.")
    from datetime import datetime

    from . import journal
    path = journal.path_for(cfg, demo=True)
    journal.save(path, {"days": demo.journal(rows, datetime.now(cfg.tz).date())})
    print(f"Demo journal: {path}.")
    print(f"Demo labs: {demo_labs_fill(cfg)} made-up reports in {labs.folder(cfg, demo=True)}. Run: python3 -m mealth serve --demo")


def demo_labs_fill(cfg) -> int:
    """The demo person's three made-up lab reports: real PDF files, read by the same parser, one queued row proposed."""
    import shutil
    from datetime import datetime

    from . import demo_labs
    today = datetime.now(cfg.tz).date()
    base = labs.folder(cfg, demo=True)
    shutil.rmtree(base, ignore_errors=True)
    labs.path_for(cfg, demo=True).unlink(missing_ok=True)
    base.mkdir(mode=0o700, parents=True)
    texts = {}
    for name, data, pages in demo_labs.reports(today):
        (base / name).write_bytes(data)
        texts[str(base / name)] = pages
    # The text is the one the reader gives for these files (a test checks it when swiftc is here), so the demo needs no build.
    labs.scan(cfg, demo=True, read=lambda paths: [{"file": str(path), "pages": [{"text": text, "how": "text"} for text in texts[str(path)]],
                                                   "error": None} for path in paths], today=today)
    queued = labs.load(cfg, demo=True)["queue"]
    item = next(row for row in queued if row["line"].startswith(demo_labs.PROPOSAL["line_starts"]))
    labs.propose(cfg, item["id"], {**demo_labs.PROPOSAL, "date": item["parsed"]["date"]}, demo=True, today=today)
    return len(texts)


def cmd_labs(args, cfg):
    demo = getattr(args, "demo", False)
    if args.action == "scan":
        outcome = labs.scan(cfg, demo)
        if outcome.get("problem") == "needs_tools":
            print(outcome["note"] + "\nUntil then the agent can read the files itself: python3 -m mealth labs add …", file=sys.stderr)
            return 1
        print(json.dumps(outcome, ensure_ascii=False))
    elif args.action == "status":
        data = labs.summary(cfg, demo)
        print(json.dumps({"folder": data["folder"], "files": data["files"], "results": len(data["results"]),
                          "queue": len(data["queue"])}, ensure_ascii=False, indent=1))
    elif args.action == "queue":
        data = labs.summary(cfg, demo)
        print(json.dumps([{key: item.get(key) for key in ("id", "file", "page", "line", "reasons", "parsed", "proposal")}
                          for item in data["queue"]], ensure_ascii=False, indent=1))
    else:
        values = {key: getattr(args, key) for key in ("name", "value", "unit", "low", "high", "date", "analyte")}
        try:
            if args.action == "propose":
                item = labs.propose(cfg, args.target, values, demo)
            else:
                item = labs.add(cfg, args.target, args.page, values, demo)
        except KeyError:
            raise ValueError(f"no queued row {args.target}; see python3 -m mealth labs queue") from None
        except FileNotFoundError:
            raise ValueError(f"{args.target} is not a file in {labs.folder(cfg, demo)}") from None
        print(f"Waiting on «Labs» for the person to confirm: {item['id']}")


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


def cmd_app(args, cfg):
    from . import mac_app
    if args.action == "start":  # what MEALTH.app runs: one JSON line, read by the app
        print(json.dumps(mac_app.launch_reply(cfg), ensure_ascii=False), flush=True)
        return 0
    try:
        if args.action == "build":
            if not args.yes:
                raise SystemExit("Building MEALTH.app adds an app to your Mac. Add --yes after the person has agreed.")
            print(f"Built {mac_app.build(cfg, args.dest, url=args.url)}. Open it from Finder, Launchpad or Spotlight.")
        else:
            removed = mac_app.remove(args.dest)
            print(f"Removed {removed}" if removed else "No MEALTH.app built by this skill there.")
    except (mac_app.NeedsTools, mac_app.NotOurs) as error:
        print(error, file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as error:
        detail = (error.stderr or b"").decode(errors="replace").strip()[-2000:]
        print(f"The build stopped at: {' '.join(map(str, error.cmd[:2]))}\n{detail}", file=sys.stderr)
        return 1
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mealth", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("init")
    p.add_argument("--timezone")
    p.add_argument("--language", choices=[item["code"] for item in i18n.available()])
    p.add_argument("--name", help="the name «About me» shows; empty to remove")
    p.add_argument("--born", help="birth date YYYY-MM-DD or year YYYY, for the age; empty to remove")
    p = sub.add_parser("status")
    p.add_argument("--demo", action="store_true", help="the demo store instead of the real one")
    p = sub.add_parser("connect")
    p.add_argument("source", choices=SOURCES)
    p.add_argument("--paste", action="store_true", help="paste the redirected address instead of a local listener")
    p.add_argument("--redirect", help="with --paste: the exact redirect address registered with the vendor")
    p.add_argument("--port", type=int)
    p.add_argument("--no-sync", action="store_true", help="connect only, without the first load")
    p = sub.add_parser("sync")
    p.add_argument("sources", nargs="*", metavar="source", help="oura, whoop, withings, garmin, apple_live")
    p.add_argument("--days", type=int, default=30)
    p = sub.add_parser("import-apple")
    p.add_argument("path", nargs="?")
    p.add_argument("--if-changed", action="store_true")
    p.add_argument("--find", action="store_true", help="list exports in Downloads and the top of iCloud Drive")
    p.add_argument("--auto", action="store_true", help="import the newest export there if it is new (the service)")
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
    p = sub.add_parser("body")
    b = p.add_subparsers(dest="action", required=True).add_parser("add")
    b.add_argument("--day", required=True)
    for key in metrics.MEASUREMENTS:
        b.add_argument("--" + key.replace("_", "-"), dest=key, type=float, metavar="CM")
    b.add_argument("--source", required=True, help='who measured, e.g. "tape measure" or "clinic"')
    p = sub.add_parser("garmin")
    g = p.add_subparsers(dest="action", required=True).add_parser("inspect")
    g.add_argument("endpoint")
    g.add_argument("--days", type=int, default=2)
    p = sub.add_parser("guide")
    p.add_argument("source", nargs="?")
    p.add_argument("--lang", choices=[item["code"] for item in i18n.available()])
    p.add_argument("--json", action="store_true")
    sub.add_parser("energy")
    sub.add_parser("demo")
    p = sub.add_parser("labs")
    p.add_argument("action", choices=("scan", "status", "queue", "propose", "add"))
    p.add_argument("target", nargs="?", help="propose: the queued row's id; add: the file in records/labs")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--page", type=int, default=1)
    for key in ("name", "unit", "date", "analyte"):
        p.add_argument("--" + key)
    for key in ("value", "low", "high"):
        p.add_argument("--" + key, type=float)
    p = sub.add_parser("serve")
    p.add_argument("--port", type=int)
    p.add_argument("--demo", action="store_true")
    p = sub.add_parser("services")
    p.add_argument("action", choices=("print", "install", "uninstall"))
    p.add_argument("--yes", action="store_true")
    p = sub.add_parser("app")
    p.add_argument("action", choices=("build", "start", "remove"))
    p.add_argument("--dest", help="the folder for MEALTH.app (default ~/Applications)")
    p.add_argument("--url", help="with build: always open this local page and start nothing")
    p.add_argument("--yes", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "labs" and args.action in ("propose", "add") and not (args.target and args.name and args.value is not None
                                                                             and args.date):
        parser.error("labs propose|add need the target, --name, --value and --date")
    if getattr(args, "days", 1) is not None and getattr(args, "days", 1) < 1:
        parser.error("--days must be positive")
    cfg = config_module.Config()
    handler = {"init": cmd_init, "status": cmd_status, "connect": cmd_connect, "sync": cmd_sync,
               "import-apple": cmd_import_apple, "food": cmd_food, "body": cmd_body, "garmin": cmd_garmin, "energy": cmd_energy, "guide": cmd_guide,
               "demo": cmd_demo, "labs": cmd_labs, "serve": cmd_serve, "services": cmd_services, "app": cmd_app}[args.command]
    try:
        return handler(args, cfg) or 0
    except (ValueError, ProvenanceError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
