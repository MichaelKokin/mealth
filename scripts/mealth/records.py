"""The person's own medical records and lab results, put into records/ for the agent to read.

    records/medical — doctor letters, discharge summaries, imaging and test reports, vaccinations (PDF, photos, text)
    records/labs    — lab results as the lab sent them (PDF or photos)

The page lists what is there, so the person sees the files were found; turning them into «Medical record», «Labs»
and «Overview» is the agent's work. The files never leave the Mac, and records/ is in .gitignore.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

KINDS = ("medical", "labs")
LIMIT = 200  # the page shows a list, not an archive browser


def listing(config, demo: bool = False) -> dict:
    """The files in each folder; the demo's made-up files live in data/demo-records."""
    result = {}
    for kind in KINDS:
        folder = (config.data_dir / "demo-records" / kind) if demo else (config.records_dir / kind)
        files = []
        if folder.is_dir():
            for root, dirs, names in os.walk(folder):
                dirs[:] = sorted(name for name in dirs if not name.startswith("."))
                for name in sorted(names):
                    path = os.path.join(root, name)
                    if name.startswith(".") or os.path.islink(path) or not os.path.isfile(path):
                        continue
                    stat = os.stat(path)
                    files.append({"name": os.path.relpath(path, folder), "size": stat.st_size,
                                  "modified": datetime.fromtimestamp(stat.st_mtime, timezone.utc).date().isoformat()})
                if len(files) >= LIMIT:
                    break
        result[kind] = {"folder": str(folder), "exists": folder.is_dir(), "files": files[:LIMIT],
                        "more": len(files) > LIMIT}
    return result


def create(config) -> None:
    for kind in KINDS:
        (config.records_dir / kind).mkdir(mode=0o700, parents=True, exist_ok=True)
