"""What happened last with each source, for the Connect page and `status`: data/state.json, no secrets in it.

    {"oura": {"ok": "2026-12-06T08:00:03+00:00", "rows": 412},
     "withings": {"error": "needs_authorization", "at": "…"}}
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .timeutil import iso, utc_now

ERRORS = ("needs_authorization", "needs_key", "scope", "membership", "rate_limit", "network", "deferred",
          "icloud", "not_an_export", "no_map", "no_files", "other")


def path(config) -> Path:
    return config.data_dir / "state.json"


def load(config) -> dict:
    try:
        data = json.loads(path(config).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def record(config, source: str, *, rows: int | None = None, error: str | None = None, detail: str | None = None,
           extra: dict | None = None) -> None:
    """error: what went wrong last; rows: a successful sync or import; extra: facts to keep (connected_at…)."""
    data = load(config)
    entry = dict(data.get(source) or {})
    now = iso(utc_now())
    if error:
        entry.update(error=error if error in ERRORS else "other", at=now)
        entry.pop("detail", None)
        if detail:
            entry["detail"] = detail[:200]
    else:
        for key in ("error", "at", "detail"):
            entry.pop(key, None)
    if rows is not None and not error:
        entry.update(ok=now, rows=rows)
    if extra:
        entry.update(extra)
    data[source] = entry
    target = path(config)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.chmod(temporary, 0o600)
    os.replace(temporary, target)
