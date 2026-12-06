"""Project settings in mealth.json, written by the agent after the interview with the person.

The project folder holds the code (mealth/), the settings (mealth.json) and the data (data/, never in git).
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULTS = {
    "language": "ru",
    "timezone": None,
    "port": 8780,
    "callback_port": 8781,
    "sources": {},
    "prefer": {},
    "hide": [],
    "skip": [],
}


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


def project_root() -> Path:
    return Path(os.environ.get("MEALTH_HOME") or Path.cwd()).resolve()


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
        return "en" if self.data.get("language") == "en" else "ru"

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
