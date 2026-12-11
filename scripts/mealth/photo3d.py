"""An optional 3D model from photos, made on this Mac with Apple's Object Capture. Nothing is uploaded.

    python3 -m mealth figure photos ~/Pictures/body-scan    → checks the Mac and the folder, builds the small tool
                                                              (capture.swift) once, and starts it in the background
    python3 -m mealth figure status                         → where it is: running, done, failed or unsupported
    python3 -m mealth figure show photos|measurements       → which figure «About me» draws

The result is data/figure/model.usdz and model.obj; the page draws the OBJ in place of the figure from
measurements, and the person can switch back at any time. Without Apple silicon and macOS 12 or later the Mac cannot
do it: the figure from measurements stays, and the page says why.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
from pathlib import Path

from . import labs

SWIFT = Path(__file__).resolve().parent / "capture.swift"
PHOTOS = (".jpg", ".jpeg", ".heic", ".heif", ".png")
MIN_PHOTOS, MAX_PHOTOS = 20, 300
MAX_FACES = 30000  # the page draws at most this many triangles; a bigger model is thinned evenly


def folder(config) -> Path:
    return config.data_dir / "figure"


def support(system=platform.system, machine=platform.machine, mac_ver=platform.mac_ver) -> dict:
    """Whether this Mac can run Object Capture: macOS 12 or later on Apple silicon."""
    if system() != "Darwin":
        return {"ok": False, "reason": "not_mac"}
    if machine() != "arm64":
        return {"ok": False, "reason": "intel"}
    version = mac_ver()[0] or "0"
    if int(version.split(".")[0]) < 12:
        return {"ok": False, "reason": "old_macos", "version": version}
    return {"ok": True, "reason": None, "version": version}


def photos_in(path: Path) -> list:
    return sorted(p for p in Path(path).expanduser().iterdir() if p.is_file() and p.suffix.lower() in PHOTOS) \
        if Path(path).expanduser().is_dir() else []


def check_folder(path) -> dict:
    found = photos_in(Path(path))
    if not Path(path).expanduser().is_dir():
        return {"ok": False, "reason": "no_folder", "count": 0}
    if len(found) < MIN_PHOTOS:
        return {"ok": False, "reason": "too_few", "count": len(found), "need": MIN_PHOTOS}
    if len(found) > MAX_PHOTOS:
        return {"ok": False, "reason": "too_many", "count": len(found), "max": MAX_PHOTOS}
    return {"ok": True, "reason": None, "count": len(found)}


def tool(config, compiler=None, run=subprocess.run) -> Path:
    """capture.swift compiled once into data/.tools (a new build when the source changes)."""
    source = SWIFT.read_bytes()
    target = config.data_dir / ".tools" / f"mealth-capture-{hashlib.sha256(source).hexdigest()[:12]}"
    if target.is_file():
        return target
    if compiler is None:
        from .mac_app import NeedsTools as AppNeedsTools, swift_compiler
        try:
            compiler = swift_compiler(run)
        except AppNeedsTools as error:
            raise labs.NeedsTools(str(error)) from None
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = target.with_suffix(".building")
    done = run([*compiler, "-O", "-o", str(temporary), str(SWIFT)], capture_output=True, text=True, timeout=900)
    if done.returncode != 0 or not temporary.is_file():
        raise labs.NeedsTools("The capture tool did not compile: " + (done.stderr or "").strip()[-400:])
    os.replace(temporary, target)
    return target


def status_path(config) -> Path:
    return folder(config) / "status.json"


def write_status(config, values: dict) -> dict:
    folder(config).mkdir(mode=0o700, parents=True, exist_ok=True)
    labs.write_private(status_path(config), values)
    return values


def status(config) -> dict:
    try:
        data = json.loads(status_path(config).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {"state": "none"}
    model = folder(config) / "model.obj"
    data["model"] = model.is_file()
    data["support"] = support()
    data["show"] = (config.data.get("figure") or {}).get("show", "measurements")
    return data


def command(tool_path: Path, config, photos: Path) -> list:
    out = folder(config)
    return [str(tool_path), str(Path(photos).expanduser()), str(out / "model.usdz"), str(out / "model.obj")]


def start(config, photos, tool_path=None, popen=subprocess.Popen, checked=None) -> dict:
    """Checks, then starts the tool in the background; its JSON lines go to data/figure/capture.log."""
    can = checked or support()
    if not can["ok"]:
        return write_status(config, {"state": "unsupported", "reason": can["reason"]})
    found = check_folder(photos)
    if not found["ok"]:
        return {"state": "refused", **found}
    tool_path = tool_path or tool(config)
    out = folder(config)
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(out / "capture.log", "w", encoding="utf-8") as log:  # the child keeps its own copy of the handle
        process = popen(command(tool_path, config, photos), stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    return write_status(config, {"state": "running", "pid": process.pid, "photos": found["count"], "fraction": 0})


def follow(config) -> dict:
    """Reads the tool's log and turns its last lines into the state the page shows."""
    current = status(config)
    if current.get("state") != "running":
        return current
    try:
        lines = (folder(config) / "capture.log").read_text(encoding="utf-8").splitlines()
    except OSError:
        return current
    update = {}
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get("event")
        if kind == "progress":
            update["fraction"] = round(float(event.get("fraction") or 0), 3)
        elif kind == "done":
            update["state"] = "done" if (folder(config) / "model.obj").is_file() else "failed"
        elif kind in ("error", "unsupported"):
            update.update(state="failed" if kind == "error" else "unsupported", message=str(event.get("message") or "")[:300])
    if update:
        keep = {k: v for k, v in current.items() if k not in ("model", "support", "show")}
        write_status(config, {**keep, **update})
        if update.get("state") == "done":
            choose(config, "photos")
    return status(config)


def choose(config, show: str) -> dict:
    if show not in ("measurements", "photos"):
        raise ValueError("show")
    if show == "photos" and not (folder(config) / "model.obj").is_file():
        raise ValueError("no model")
    config.data.setdefault("figure", {})["show"] = show
    config.save()
    return status(config)


def read_obj(path: Path, limit: int = MAX_FACES) -> dict:
    """Vertices and triangles of an OBJ, in cm with the feet at y = 0 and the middle at x = z = 0. Only numbers are
    read; a polygon becomes a fan of triangles, and a model with more triangles than the limit keeps an even share."""
    vertices, faces = [], []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith("v "):
                parts = line.split()
                vertices.append(tuple(float(v) for v in parts[1:4]))
            elif line.startswith("f "):
                ids = []
                for token in line.split()[1:]:
                    index = int(token.split("/")[0])
                    ids.append(index - 1 if index > 0 else len(vertices) + index)
                for i in range(1, len(ids) - 1):
                    faces.append((ids[0], ids[i], ids[i + 1]))
    if not vertices or not faces:
        raise ValueError("The model has no triangles")
    if len(faces) > limit:
        step = len(faces) / limit
        faces = [faces[int(i * step)] for i in range(limit)]
    xs, ys, zs = zip(*vertices)
    tall = max(ys) - min(ys)
    scale = 100.0 if tall < 5 else 1.0  # Object Capture writes metres
    cx, cz, floor = (max(xs) + min(xs)) / 2, (max(zs) + min(zs)) / 2, min(ys)
    flat = [round(v, 2) for x, y, z in vertices for v in ((x - cx) * scale, (y - floor) * scale, (z - cz) * scale)]
    return {"vertices": flat, "faces": [i for f in faces for i in f], "height": round(tall * scale, 1),
            "parts": [{"name": "photo", "faces": [0, len(faces)]}], "body_faces": len(faces)}


def model(config) -> dict | None:
    path = folder(config) / "model.obj"
    return read_obj(path) if path.is_file() else None
