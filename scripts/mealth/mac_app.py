"""MEALTH as a Mac app (only after the person agrees): the same local page in its own window, with the heart in the Dock.

    python3 -m mealth app build --yes [--dest ~/Applications] [--url http://127.0.0.1:PORT/]
                                                                builds MEALTH.app from mac_app.swift on this Mac
    python3 -m mealth app start                                 what the app runs: attach to the page or start it
    python3 -m mealth app remove                                removes the app this command built

The app is compiled here with swiftc from the Command Line Tools: no Xcode project, no download, no prebuilt binary.
It is signed ad hoc and never leaves this Mac, so Gatekeeper does not stop it. The browser keeps working as before.

`start` looks at the page's port. A MEALTH server already there (the background service, `serve` in a Terminal) is
used as it is. A free port gets a new server, and the app stops that one, and only that one, when it quits. Another
program on the port is left alone and named in the window. The background sync and Apple import are launchd jobs of
their own (`services`) and keep running whether the app is open or not.

`--url` fixes the address instead: the app then opens that local page as it is and starts nothing (for a page this
project does not serve, such as another local dashboard). Only http on 127.0.0.1 or localhost is accepted.
"""
from __future__ import annotations

import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from . import i18n

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "mac_app.swift"
ICON = HERE / "web" / "icon.svg"
BUNDLE_ID = "local.mealth.app"
NAME = "MEALTH.app"
DEFAULT_DEST = Path.home() / "Applications"
LABELS = ("about", "aboutText", "hide", "hideOthers", "showAll", "quit", "edit", "undo", "redo", "cut", "copy", "paste",
          "selectAll", "view", "reload", "openInBrowser", "window", "minimize", "zoom", "close", "errorTitle")


class NeedsTools(RuntimeError):
    """swiftc is missing: the Command Line Tools are not installed."""


class NotOurs(RuntimeError):
    """Something else already has that name: the build never replaces it."""


class PortTaken(RuntimeError):
    pass


# ---------- the page: attach or start ----------

def probe(port: int, timeout: float = 1.5) -> str:
    """"mealth" when a MEALTH page answers on 127.0.0.1:port, "free" when nothing listens, "other" otherwise."""
    def get(path):
        request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers={"Host": f"127.0.0.1:{port}"})
        with urllib.request.urlopen(request, timeout=timeout) as reply:
            return json.loads(reply.read(65536) or b"null")
    try:
        reply = get("/api/ping")
        return "mealth" if isinstance(reply, dict) and reply.get("app") == "mealth" else "other"
    except urllib.error.HTTPError as error:
        error.close()
        if error.code != 404:
            return "other"
    except urllib.error.URLError as error:
        refused = isinstance(error.reason, ConnectionRefusedError) or getattr(error.reason, "errno", None) in (61, 111)
        return "free" if refused else "other"
    except (OSError, ValueError):
        return "other"
    try:  # a MEALTH page from before /api/ping still serves its English dictionary
        reply = get("/lang/en.json")
        return "mealth" if isinstance(reply, dict) and "_meta" in reply and "agent" in reply else "other"
    except (OSError, ValueError):
        return "other"


def labels(language: str) -> dict:
    return {key: i18n.say(language, "macApp." + key) for key in LABELS}


def start(config, python: str = sys.executable, wait: float = 20.0, popen=subprocess.Popen) -> dict:
    """Attach to the running page or start one. Returns {"url", "pid" (only when started here), "attached"}."""
    port = int(config.data.get("port", 8780))
    url = f"http://127.0.0.1:{port}/"
    found = probe(port)
    if found == "mealth":
        return {"url": url, "pid": None, "attached": True}
    if found == "other":
        raise PortTaken(i18n.say(config.language, "macApp.portTaken", port=port))
    logs = config.data_dir / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "MEALTH_HOME": str(config.root), "PYTHONDONTWRITEBYTECODE": "1"}
    with open(logs / "app.log", "ab") as log:
        process = popen([python, "-m", "mealth", "serve", "--port", str(port)], cwd=str(config.root), env=env,
                        stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(i18n.say(config.language, "macApp.serverFailed", log=str(logs / "app.log")))
        if probe(port, timeout=0.5) == "mealth":
            return {"url": url, "pid": process.pid, "attached": False}
        time.sleep(0.2)
    process.terminate()
    raise RuntimeError(i18n.say(config.language, "macApp.serverFailed", log=str(logs / "app.log")))


def launch_reply(config, **options) -> dict:
    """The one JSON line the app reads; an error is a message for the window, never a traceback."""
    words = labels(config.language)
    try:
        return {**start(config, **options), "labels": words}
    except (PortTaken, RuntimeError, OSError) as error:
        return {"url": None, "pid": None, "labels": words, "error": str(error)}


# ---------- the build ----------

def swift_compiler(run=subprocess.run) -> list:
    """swiftc through xcrun, which also finds the macOS SDK. `xcode-select -p` goes first: unlike the /usr/bin shims it
    never opens the install dialog when the tools are missing."""
    try:
        if run(["xcode-select", "-p"], capture_output=True, timeout=20).returncode == 0:
            found = run(["xcrun", "--find", "swiftc"], capture_output=True, text=True, timeout=60)
            if found.returncode == 0 and found.stdout.strip():
                return ["xcrun", "swiftc"]
    except (OSError, subprocess.SubprocessError):
        pass
    raise NeedsTools("swiftc is missing. Install the Command Line Tools: xcode-select --install "
                     "(about 5–15 minutes). Until then the page works in the browser.")


def info_plist(version: str = "1.0") -> dict:
    return {"CFBundleIdentifier": BUNDLE_ID, "CFBundleName": "MEALTH", "CFBundleDisplayName": "MEALTH",
            "CFBundleExecutable": "MEALTH", "CFBundleIconFile": "MEALTH", "CFBundlePackageType": "APPL",
            "CFBundleShortVersionString": version, "CFBundleVersion": version, "LSMinimumSystemVersion": "12.0",
            "NSHighResolutionCapable": True, "NSPrincipalClass": "NSApplication",
            "LSApplicationCategoryType": "public.app-category.healthcare-fitness",
            "NSHumanReadableCopyright": "Built on this Mac from the MEALTH skill. Data stays on this Mac.",
            # The page is plain http on 127.0.0.1; nothing else is loaded in the window.
            "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True}}


def ours(bundle: Path) -> bool:
    try:
        with open(bundle / "Contents" / "Info.plist", "rb") as handle:
            return plistlib.load(handle).get("CFBundleIdentifier") == BUNDLE_ID
    except (OSError, plistlib.InvalidFileException, ValueError):
        return False


def local_url(url: str) -> str:
    """A fixed address must be a plain http page on this Mac; anything else would leave the window's local rules."""
    parts = urlsplit(url or "")
    if parts.scheme != "http" or parts.hostname not in ("127.0.0.1", "localhost") or not parts.port:
        raise ValueError(f"--url takes a page on this Mac, like http://127.0.0.1:8780/ (got {url!r})")
    return url if parts.path else url + "/"


def build(config, dest: Path | None = None, python: str = sys.executable, run=subprocess.run,
          compiler: list | None = None, url: str | None = None) -> Path:
    """Compiles the app into a temporary folder, checks it, then puts it at dest/MEALTH.app. Replaces only an
    earlier build of this command (same bundle id); anything else with that name stays and the build stops."""
    dest = Path(dest or DEFAULT_DEST).expanduser()
    target = dest / NAME
    settings = {"project": str(config.root), "python": python, "labels": labels(config.language)}
    if url:
        settings["url"] = local_url(url)
    if target.exists() and not ours(target):
        raise NotOurs(f"{target} exists and is not a MEALTH app built by this skill; it stays as it is. "
                      f"Pass --dest to build somewhere else.")
    compiler = compiler or swift_compiler()
    with tempfile.TemporaryDirectory(prefix="mealth-app-") as temp:
        work = Path(temp)
        bundle = work / NAME
        (bundle / "Contents" / "MacOS").mkdir(parents=True)
        resources = bundle / "Contents" / "Resources"
        resources.mkdir()
        binary = bundle / "Contents" / "MacOS" / "MEALTH"
        run([*compiler, "-O", "-framework", "AppKit", "-framework", "WebKit", str(SOURCE), "-o", str(binary)],
            check=True, capture_output=True)
        run([str(binary), "--selftest"], check=True, capture_output=True)
        (bundle / "Contents" / "Info.plist").write_bytes(plistlib.dumps(info_plist()))
        (resources / "mealth-app.json").write_text(json.dumps(settings, ensure_ascii=False))
        _icon(binary, resources / "MEALTH.icns", work, run)
        run(["codesign", "--force", "--sign", "-", str(bundle)], check=True, capture_output=True)  # ad hoc, local
        dest.mkdir(parents=True, exist_ok=True)
        if target.exists():
            shutil.rmtree(target)
        shutil.move(str(bundle), str(target))
    return target


def _icon(binary: Path, icns: Path, work: Path, run) -> None:
    """icon.svg → PNG with Quick Look, the white square cut away by the app's own --iconset, then iconutil.
    A failure leaves the app with the generic icon rather than stopping the build."""
    try:
        run(["qlmanage", "-t", "-s", "1024", "-o", str(work), str(ICON)], check=True, capture_output=True, timeout=60)
        rendered = work / (ICON.name + ".png")
        iconset = work / "MEALTH.iconset"
        run([str(binary), "--iconset", str(rendered), str(iconset)], check=True, capture_output=True, timeout=120)
        run(["iconutil", "-c", "icns", str(iconset), "-o", str(icns)], check=True, capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        pass


def remove(dest: Path | None = None) -> Path | None:
    target = Path(dest or DEFAULT_DEST).expanduser() / NAME
    if not target.exists():
        return None
    if not ours(target):
        raise NotOurs(f"{target} is not a MEALTH app built by this skill; it stays as it is.")
    shutil.rmtree(target)
    return target
