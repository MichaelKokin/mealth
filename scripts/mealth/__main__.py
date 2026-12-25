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
    python3 -m mealth medical scan|status|queue [--demo]   (documents in records/medical, read on this Mac)
    python3 -m mealth medical text FILE          (the file's text, for the agent to read)
    python3 -m mealth medical propose FILE --page N --json PATH|-   (one entry; it waits on «Medical record»)
    python3 -m mealth medical profile [--set PATH|-]   (the questionnaire: print it, or replace it with JSON)
    python3 -m mealth overview facts|show|save [PATH|-] [--model NAME]   (the agent's overview, checked before it is kept)
    python3 -m mealth daily [--demo] [--agent "COMMAND"]   (quiet day: exit 0, no model; something new: exit 10 and a task)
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


def cmd_figure(args, cfg):
    """The 3D figure: its base and the optional model from photos (Object Capture on this Mac). The page exports GLB."""
    from . import figure3d, photo3d
    if args.action == "base":
        if args.value not in figure3d.BASES:
            print("base is one of: " + ", ".join(figure3d.BASES), file=sys.stderr)
            return 2
        print(json.dumps(figure3d.change(cfg, {"base": args.value})))
    elif args.action == "photos":
        print(json.dumps(photo3d.start(cfg, args.value), ensure_ascii=False))
    elif args.action == "status":
        print(json.dumps(photo3d.follow(cfg), ensure_ascii=False))
    elif args.action == "show":
        print(json.dumps(photo3d.choose(cfg, args.value), ensure_ascii=False))
    return 0


def cmd_energy(args, cfg):
    print(json.dumps(energy.summary(Store(cfg.store_path), cfg), ensure_ascii=False, indent=1))


def cmd_demo(args, cfg):
    from . import demo
    store = Store(cfg.data_dir / "demo.sqlite3")
    plan = cfg.data.get("plan") or []
    from . import demo_history
    rows = demo.rows(cfg.tz, language=cfg.language, food=not plan or "food" in plan) + demo_history.rows(cfg.tz, language=cfg.language)
    print(f"Demo store: {store.add(rows)} labelled sample rows in {store.path}.")
    from datetime import datetime

    from . import journal
    path = journal.path_for(cfg, demo=True)
    journal.save(path, {"days": demo.journal(rows, datetime.now(cfg.tz).date())})
    print(f"Demo journal: {path}.")
    print(f"Demo labs: {demo_labs_fill(cfg)} made-up reports in {labs.folder(cfg, demo=True)}.")
    print(f"Demo medical record: {demo_medical_fill(cfg, store)} made-up documents and an overview. Run: python3 -m mealth serve --demo")


MONTHS = {"en": "January February March April May June July August September October November December",
          "ru": "января февраля марта апреля мая июня июля августа сентября октября ноября декабря",
          "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre"}


def demo_medical_fill(cfg, store, today=None) -> int:
    """The demo person's questionnaire and documents, proposed as the agent proposes, three confirmed, one waiting;
    then the overview an agent would write, checked like any other."""
    import shutil
    from datetime import date as day_type, datetime

    from . import daily, demo_medical, medical, overview
    today = today or datetime.now(cfg.tz).date()
    base = medical.folder(cfg, demo=True)
    shutil.rmtree(base, ignore_errors=True)
    shutil.rmtree(cfg.data_dir / "demo-overview-history", ignore_errors=True)
    for path in (medical.path_for(cfg, True), overview.path_for(cfg, True), daily.state_path(cfg, True), daily.task_path(cfg, True)):
        path.unlink(missing_ok=True)
    base.mkdir(mode=0o700, parents=True)
    medical.set_profile(cfg, demo_medical.PROFILE, demo=True)
    docs = demo_medical.documents(today)
    texts = {}
    for name, data, pages, _entry, _confirmed in docs:
        (base / name).write_bytes(data)
        texts[str(base / name)] = pages
    medical.scan(cfg, demo=True, read=lambda paths: [{"file": str(path), "pages": [{"text": text, "how": "text"} for text in texts[str(path)]],
                                                      "error": None} for path in paths])
    ids = []
    for name, _data, _pages, entry, confirmed in docs:
        item = medical.propose(cfg, name, 1, entry, demo=True, today=today)
        ids.append(item["id"])
        if confirmed:
            medical.review(cfg, item["id"], "confirm", demo=True, today=today)
    lab = labs.summary(cfg, demo=True)
    newest = lab["days"][0]["date"] if lab["days"] else None
    language = cfg.language if cfg.language in demo_medical.OVERVIEW else "en"
    when = day_type.fromisoformat(newest) if newest else today
    label = f"{when.day} {MONTHS[language].split()[when.month - 1]} {when.year}"

    def ref(key):
        if key == "labday":
            return f"labday:{newest}"
        kind, _, rest = key.partition(":")
        if kind == "entry":
            return f"entry:{ids[int(rest)]}"
        if kind == "lab":
            return "lab:" + next(row["id"] for row in lab["results"] if row.get("series") == rest and row.get("date") == newest)
        return key

    sections = {section: [{"text": text.replace("{labday_text}", label), "refs": [ref(key) for key in keys]} for text, keys in items]
                for section, items in demo_medical.OVERVIEW[language].items()}
    overview.save(store, cfg, {"sections": sections, "language": language}, demo=True, model="demo script, not a model")
    daily.run(store, cfg, demo=True, today=today)  # nothing new since the overview: a quiet day
    return len(docs)


def demo_labs_fill(cfg, today=None) -> int:
    """The demo person's made-up lab reports: real PDF files, read by the same parser, one queued row proposed."""
    import shutil
    from datetime import datetime

    from . import demo_labs
    today = today or datetime.now(cfg.tz).date()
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


def _json_input(source: str):
    text = sys.stdin.read() if source in (None, "-") else Path(source).read_text(encoding="utf-8")
    return json.loads(text)


def cmd_medical(args, cfg):
    from . import medical
    demo = getattr(args, "demo", False)
    if args.action == "scan":
        outcome = medical.scan(cfg, demo)
        print(json.dumps(outcome, ensure_ascii=False))
        return 1 if outcome.get("problem") == "needs_tools" else 0
    if args.action in ("status", "queue"):
        data = medical.summary(cfg, demo)
        if args.action == "status":
            print(json.dumps({"folder": data["folder"], "files": data["files"], "entries": len(data["entries"]),
                              "queue": len(data["queue"])}, ensure_ascii=False, indent=1))
        else:
            print(json.dumps([{key: item.get(key) for key in ("id", "file", "page", "reasons", "unquoted", "proposal")}
                              for item in data["queue"]], ensure_ascii=False, indent=1))
    elif args.action == "text":
        try:
            pages = medical.text_of(cfg, args.target or "", demo)
        except KeyError:
            raise ValueError(f"no text for {args.target}: run python3 -m mealth medical scan, or read the file itself") from None
        for number, text in enumerate(pages, 1):
            print(f"--- page {number} ---\n{text}")
    elif args.action == "profile":
        if args.set:
            medical.set_profile(cfg, _json_input(args.set), demo)
        print(json.dumps(medical.load(cfg, demo)["profile"], ensure_ascii=False, indent=1))
    else:
        if not args.target:
            raise ValueError("medical propose needs the file in records/medical")
        try:
            item = medical.propose(cfg, args.target, args.page, _json_input(args.json), demo)
        except FileNotFoundError:
            raise ValueError(f"{args.target} is not a file in {medical.folder(cfg, demo)}") from None
        note = f" Not in the file's text: {item['unquoted']}" if item["unquoted"] else ""
        print(f"Waiting on «Medical record» for the person to confirm: {item['id']}.{note}")


def _store(cfg, demo):
    return Store(cfg.data_dir / "demo.sqlite3" if demo else cfg.store_path)


def cmd_overview(args, cfg):
    from . import overview
    demo = getattr(args, "demo", False)
    store = _store(cfg, demo)
    if args.action == "facts":
        print(json.dumps(overview.facts(store, cfg, demo), ensure_ascii=False, indent=1))
    elif args.action == "show":
        print(json.dumps(overview.build(store, cfg, demo)["agent"], ensure_ascii=False, indent=1))
    else:
        kept = overview.save(store, cfg, _json_input(args.target), demo, model=args.model)
        print(f"Overview kept, written {kept['written']}; the daily task is done.")


def cmd_daily(args, cfg):
    import shlex

    from . import daily
    demo = getattr(args, "demo", False)
    if not args.check and not args.agent:  # the whole daily run, each task logged (data/runs.json)
        entry = daily.run_all(_store(cfg, demo), cfg, demo)
        for task in entry["tasks"]:
            print(f"{task['task']:<10} {task['state']:<8} {task['reason']}")
        return 1 if entry["state"] == "error" else 0
    outcome = daily.run(_store(cfg, demo), cfg, demo)
    if outcome["quiet"]:
        print("quiet day, model not called")
        return daily.EXIT_QUIET
    print(f"Something is new: {json.dumps(outcome['changes'], ensure_ascii=False)}\nTask for the agent: {outcome['task']}")
    if args.agent:
        return subprocess.call(shlex.split(args.agent) + [outcome["task"]], cwd=str(cfg.root))
    return daily.EXIT_CHANGED


def cmd_setup(args, cfg):
    from . import setup
    if not cfg.path.is_file() and not os.environ.get("MEALTH_HOME"):  # a new person: the data goes to Application Support
        cfg = config_module.Config(config_module.APP_SUPPORT)
        cfg.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        cfg.data["timezone"] = cfg.data.get("timezone") or config_module.system_timezone()
        cfg.save()
        records.create(cfg)
        Store(cfg.store_path)
    setup.wizard(cfg, only=args.step)
    return 0


def cmd_backup(args, cfg):
    from . import backup
    if args.action == "now":
        print(json.dumps(backup.run_backup(cfg), ensure_ascii=False))
    elif args.action == "list":
        print("\n".join(backup.backups(cfg)) or "no backups yet")
    elif args.action == "restore":
        print(json.dumps(backup.restore(cfg, args.name, Path(args.to).expanduser() if args.to else None), ensure_ascii=False))
    elif args.action == "key":  # the recovery key, shown here in Terminal only, never on the page
        print(backup.load_key())
    else:
        print(json.dumps(backup.status(cfg), ensure_ascii=False))
    return 0


def cmd_model(args, cfg):
    from . import models
    if args.action == "test":
        outcome = models.hello(cfg)
        print(json.dumps(outcome, ensure_ascii=False))
        return 0 if outcome["ok"] else 1
    if args.action == "available":
        print(json.dumps(models.available(), ensure_ascii=False))
        return 0
    print(json.dumps(models.status(cfg), ensure_ascii=False))
    return 0


def cmd_mcp(args, cfg):
    from . import mcp
    if args.snippet:
        print(json.dumps(mcp.snippet(cfg), indent=2))
        return 0
    mcp.serve(cfg)
    return 0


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
    p = sub.add_parser("figure", help="the 3D figure: base, model from photos")
    p.add_argument("action", choices=("base", "photos", "status", "show"))
    p.add_argument("value", nargs="?", help="base: neutral|male|female; photos: a folder; show: photos|measurements")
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
    p = sub.add_parser("medical")
    p.add_argument("action", choices=("scan", "status", "queue", "text", "propose", "profile"))
    p.add_argument("target", nargs="?", help="text, propose: the file in records/medical")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--page", type=int, default=1)
    p.add_argument("--json", default="-", help="propose: the entry as JSON, a file or - for stdin")
    p.add_argument("--set", help="profile: the questionnaire as JSON, a file or - for stdin")
    p = sub.add_parser("overview")
    p.add_argument("action", choices=("facts", "show", "save"))
    p.add_argument("target", nargs="?", help="save: the overview as JSON, a file or - for stdin")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--model", help="save: the model that wrote it")
    p = sub.add_parser("daily", help="the daily run: sync, chat inbox, labs, medical, follow-ups, overview, backup")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--check", action="store_true", help="only the cheap check for what is new (no sync, no model)")
    p.add_argument("--agent", help="with --check: a command run with the task file's path when something is new")
    p = sub.add_parser("setup", help="onboarding, one step at a time; every step can be skipped")
    p.add_argument("--step", choices=("language", "devices", "profile", "storage", "model", "schedule", "app", "summary"))
    p = sub.add_parser("backup", help="the encrypted backup to iCloud Drive")
    p.add_argument("action", choices=("status", "now", "list", "restore", "key"))
    p.add_argument("name", nargs="?", help="restore: a backup file name (default the newest)")
    p.add_argument("--to", help="restore: a new, empty folder")
    p = sub.add_parser("model", help="the chosen model: status, test, available")
    p.add_argument("action", choices=("status", "test", "available"))
    p = sub.add_parser("mcp", help="the local MCP server for Claude Desktop / Claude Code (stdio)")
    p.add_argument("--snippet", action="store_true", help="print the config block to paste")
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
               "import-apple": cmd_import_apple, "food": cmd_food, "body": cmd_body, "figure": cmd_figure, "garmin": cmd_garmin, "energy": cmd_energy, "guide": cmd_guide,
               "demo": cmd_demo, "labs": cmd_labs, "medical": cmd_medical, "overview": cmd_overview, "daily": cmd_daily, "setup": cmd_setup, "backup": cmd_backup, "model": cmd_model, "mcp": cmd_mcp, "serve": cmd_serve, "services": cmd_services, "app": cmd_app}[args.command]
    try:
        return handler(args, cfg) or 0
    except (ValueError, ProvenanceError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
