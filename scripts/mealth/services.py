"""Background services with launchd (only after the person agrees): the page, a regular sync, Apple import.

    local.mealth.dashboard — keeps the page running on 127.0.0.1
    local.mealth.sync      — runs `python3 -m mealth sync` every 15 minutes
    local.mealth.daily     — the daily run at the person's time (only when they agreed in `mealth setup`)
    local.mealth.apple     — imports a new export.zip as soon as it lands in Downloads or at the top of iCloud Drive
                             (or, when a path is configured, whenever that file changes)

The sync also reads Health Auto Export files from iCloud when that app writes them, so Apple Health stays fresh.

`python3 -m mealth services print` shows the plists without installing anything.
"""
from __future__ import annotations

import os
import plistlib
import subprocess
import sys
from pathlib import Path

AGENTS = Path.home() / "Library" / "LaunchAgents"
PREFIX = "local.mealth."


def plists(config, python: str = sys.executable) -> dict:
    root = str(config.root)
    logs = config.data_dir / "logs"
    env = {"MEALTH_HOME": root, "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
           "PYTHONPATH": str(Path(__file__).resolve().parent.parent)}  # the code may live apart from the data

    def job(name, arguments, **extra):
        return {"Label": PREFIX + name, "ProgramArguments": [python, "-m", "mealth", *arguments],
                "WorkingDirectory": root, "EnvironmentVariables": env,
                "StandardOutPath": str(logs / f"{name}.log"), "StandardErrorPath": str(logs / f"{name}.log"),
                "ProcessType": "Background", "Umask": 0o077, **extra}

    result = {
        "dashboard": job("dashboard", ["serve"], RunAtLoad=True, KeepAlive=True, ProcessType="Interactive"),
        "sync": job("sync", ["sync"], RunAtLoad=True, StartInterval=900),
    }
    chosen = config.data.get("daily") if isinstance(config.data.get("daily"), dict) else {}
    if chosen.get("agreed"):  # the daily run only when the person said yes in setup
        hour, minute = (int(part) for part in str(chosen.get("time") or "07:30").split(":"))
        result["daily"] = job("daily", ["daily"], StartCalendarInterval={"Hour": hour, "Minute": minute})
    export = config.source("apple_health").get("export_path")
    if export:
        result["apple"] = job("apple", ["import-apple", export, "--if-changed"], WatchPaths=[export])
    else:
        from .sources import apple_health
        watched = [str(Path(place).expanduser()) for place in apple_health.places(config)]
        result["apple"] = job("apple", ["import-apple", "--auto"], WatchPaths=watched)
    return result


def install(config, run=subprocess.run) -> list:
    (config.data_dir / "logs").mkdir(mode=0o700, exist_ok=True)
    AGENTS.mkdir(parents=True, exist_ok=True)
    domain = f"gui/{os.getuid()}"
    done = []
    for name, plist in plists(config).items():
        path = AGENTS / f"{plist['Label']}.plist"
        run(["launchctl", "bootout", f"{domain}/{plist['Label']}"], capture_output=True)
        path.write_bytes(plistlib.dumps(plist))
        run(["plutil", "-lint", str(path)], check=True, capture_output=True)
        run(["launchctl", "bootstrap", domain, str(path)], check=True, capture_output=True)
        done.append(plist["Label"])
    if "daily" in plists(config):
        config.data["daily"] = {**config.data.get("daily", {}), "installed": True}
        config.save()
    return done


def uninstall(run=subprocess.run) -> list:
    domain = f"gui/{os.getuid()}"
    removed = []
    for path in sorted(AGENTS.glob(PREFIX + "*.plist")):
        label = path.stem
        if label == PREFIX + "pulse":
            continue  # the pulse receiver has its own installer
        run(["launchctl", "bootout", f"{domain}/{label}"], capture_output=True)
        path.unlink()
        removed.append(label)
    return removed
