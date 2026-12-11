"""Project settings in mealth.json, written by the agent after the interview with the person.

The project folder holds the code (mealth/), the settings (mealth.json), the data (data/) and the person's own medical
records and lab results (records/); data/ and records/ are never in git.
"""
from __future__ import annotations

import copy
import json
import os
import re
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULTS = {
    "language": "en",
    "profile": {},
    "timezone": None,
    "port": 8780,
    "callback_port": 8781,
    "sources": {},
    "prefer": {},
    "highest": ["steps"],
    "hide": [],
    "skip": [],
}

BORN = re.compile(r"^(19|20)[0-9]{2}(-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01]))?$")


def system_timezone() -> str:
    """The Mac's own zone name from /etc/localtime, or UTC when it can't be read."""
    try:
        target = os.path.realpath("/etc/localtime")
        marker = "/zoneinfo/"
        if marker in target:
            name = target.split(marker, 1)[1]
            ZoneInfo(name)
            return name
    except (OSError, ZoneInfoNotFoundError, ValueError):
        pass
    return "UTC"


APP_SUPPORT = Path.home() / "Library" / "Application Support" / "MEALTH"


def project_root() -> Path:
    """MEALTH_HOME when set; else the folder it is run from when that is a project (projects made before keep working
    where they are); else ~/Library/Application Support/MEALTH once `setup` made it there; else the current folder."""
    if os.environ.get("MEALTH_HOME"):
        return Path(os.environ["MEALTH_HOME"]).expanduser().resolve()
    here = Path.cwd()
    if (here / "mealth.json").is_file() or not (APP_SUPPORT / "mealth.json").is_file():
        return here.resolve()
    return APP_SUPPORT


class Config:
    def __init__(self, root: Path | str | None = None):
        self.root = Path(root) if root else project_root()
        self.path = self.root / "mealth.json"
        self._stamp = self._mtime()
        self.data = {**copy.deepcopy(DEFAULTS), **self._read()}

    def _mtime(self):
        try:
            return self.path.stat().st_mtime_ns
        except OSError:
            return None

    def _read(self) -> dict:
        if not self.path.is_file():
            return {}
        stored = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(stored, dict):
            raise ValueError("mealth.json must hold an object")
        return stored

    def refresh(self) -> bool:
        """Re-read mealth.json if it changed on disk (the page keeps running while the agent edits it).
        A half-written or broken file keeps the last good settings. Ports apply only after a restart."""
        stamp = self._mtime()
        if stamp == self._stamp:
            return False
        try:
            stored = self._read()
        except (OSError, ValueError):
            return False
        self._stamp = stamp
        self.data = {**copy.deepcopy(DEFAULTS), **stored}
        return True

    @property
    def timezone_name(self) -> str:
        return self.data.get("timezone") or system_timezone()

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone_name)

    @property
    def language(self) -> str:
        """Any language with a dictionary in web/lang; English otherwise."""
        from . import i18n
        code = self.data.get("language")
        return code if i18n.known(code) else i18n.DEFAULT

    @property
    def profile(self) -> dict:
        """What «About me» shows besides the measurements: a name and the birth date (or year), both optional."""
        value = self.data.get("profile")
        value = value if isinstance(value, dict) else {}
        name, born = value.get("name"), value.get("born")
        return {"name": name.strip()[:80] if isinstance(name, str) and name.strip() else None,
                "born": born if isinstance(born, str) and BORN.match(born) else None}

    @property
    def records_dir(self) -> Path:
        """Medical records and lab results the person puts here for the agent: never in git, never sent anywhere."""
        return self.root / "records"

    @property
    def data_dir(self) -> Path:
        path = self.root / "data"
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        return path

    @property
    def store_path(self) -> Path:
        return self.data_dir / "mealth.sqlite3"

    @property
    def pulse_path(self) -> Path:
        return self.data_dir / "pulse.sqlite3"

    def source(self, name: str) -> dict:
        value = self.data.get("sources", {}).get(name)
        return value if isinstance(value, dict) else {}

    def enabled_sources(self) -> list:
        return [name for name, value in self.data.get("sources", {}).items()
                if isinstance(value, dict) and value.get("enabled")]

    def prefer(self, metric: str) -> list:
        value = self.data.get("prefer", {}).get(metric) or self.data.get("prefer", {}).get("*") or []
        return [item for item in value if isinstance(item, str)]

    def highest(self, metric: str) -> bool:
        """Show the day's largest reading for this metric, unless prefer names a source for it."""
        listed = self.data.get("highest")
        listed = DEFAULTS["highest"] if listed is None else listed
        return isinstance(listed, list) and metric in listed and not self.data.get("prefer", {}).get(metric)

    def hidden(self) -> set:
        """Metrics the person asked not to show. They stay in the store; the page leaves them out."""
        value = self.data.get("hide") or []
        return {item for item in value if isinstance(item, str)} if isinstance(value, list) else set()

    def skipped(self) -> set:
        """Metrics the person asked not to collect at all: importers and syncs drop them before the store."""
        value = self.data.get("skip") or []
        return {item for item in value if isinstance(item, str)} if isinstance(value, list) else set()

    def save(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        text = json.dumps(self.data, ensure_ascii=False, indent=2) + "\n"
        temporary = self.path.with_suffix(".json.tmp")
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, self.path)
        self._stamp = self._mtime()
