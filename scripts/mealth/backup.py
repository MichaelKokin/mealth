"""Where MEALTH keeps its data, and an optional encrypted backup to iCloud Drive.

Storage: the project folder (mealth.json, data/, records/). A new setup puts it in ~/Library/Application Support/MEALTH;
a project made before keeps working where it is (MEALTH_HOME, or the folder it is run from).

Backup (off until the person turns it on): the data, the records and the settings are packed into one archive in a
private temporary folder on this Mac, encrypted there, and only the encrypted file is written to iCloud Drive:

    iCloud Drive/MEALTH Backup/mealth-YYYYMMDD-HHMMSS.mealthbak

The file: a header, a 16-byte salt, an HMAC-SHA256 tag, then the archive encrypted with AES-256-CBC by the `openssl`
that ships with macOS (key from the passphrase with PBKDF2, 200,000 rounds). The tag (encrypt-then-MAC, its own key
from the passphrase and the salt) is checked before anything is decrypted, so a damaged or altered file is refused.
The passphrase is random, kept in the Keychain («MEALTH Backup»), and shown once in Terminal as the recovery key:
without it a backup cannot be opened, by anyone. Health data is never written unencrypted to iCloud.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import shutil
import subprocess
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from . import keychain
from .config import APP_SUPPORT as DEFAULT_HOME

OPENSSL = "/usr/bin/openssl"
MAGIC = b"MEALTHBK1\n"
SUFFIX = ".mealthbak"
ROUNDS = 200_000
KEEP = 14  # the newest backups kept in iCloud; older ones are removed after a good new one
KEY_SERVICE = keychain.service_name("Backup")
ICLOUD = Path.home() / "Library" / "Mobile Documents" / "com~apple~CloudDocs"
SKIP = {"demo.sqlite3", "logs", "__pycache__"}  # made-up or throwaway: never backed up


class BackupError(RuntimeError):
    """`reason`: no_key, no_folder, openssl, damaged, wrong_key, unsafe."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def folder(config) -> Path:
    custom = (config.data.get("backup") or {}).get("folder")
    return Path(custom).expanduser() if custom else ICLOUD / "MEALTH Backup"


def settings(config) -> dict:
    value = config.data.get("backup")
    return value if isinstance(value, dict) else {}


# ——— The passphrase, in the Keychain only ———

def new_key() -> str:
    """A recovery key the person can write down: 8 groups of 6 letters and digits (about 240 bits)."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "-".join("".join(secrets.choice(alphabet) for _ in range(6)) for _ in range(8))


def store_key(key: str, run=subprocess.run) -> None:
    keychain.save(KEY_SERVICE, "key", {"key": key}, run=run)


def load_key(run=subprocess.run) -> str:
    try:
        stored = keychain.load(KEY_SERVICE, "key", run=run)
    except keychain.KeychainError:
        raise BackupError("no_key") from None
    if not stored or not stored.get("key"):
        raise BackupError("no_key")
    return stored["key"]


# ——— Encrypting and decrypting one file ———

def _mac_key(key: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", key.encode(), b"mac" + salt, ROUNDS)


def _openssl(args: list, key: str, run=subprocess.run):
    if not Path(OPENSSL).exists():
        raise BackupError("openssl")
    done = run([OPENSSL, "enc", "-aes-256-cbc", "-pbkdf2", "-iter", str(ROUNDS), *args, "-pass", "stdin"],
               input=(key + "\n").encode(), capture_output=True, timeout=600)
    if done.returncode:
        raise BackupError("wrong_key" if "-d" in args else "openssl")


def encrypt(source: Path, target: Path, key: str, run=subprocess.run) -> None:
    """source (plain, on this Mac) → target (encrypted, may be in iCloud). Written to target.part, then renamed."""
    salt = secrets.token_bytes(16)
    with tempfile.TemporaryDirectory(prefix="mealth-") as work:
        sealed = Path(work) / "sealed"
        _openssl(["-salt", "-in", str(source), "-out", str(sealed)], key, run)
        body = sealed.read_bytes()
    tag = hmac.new(_mac_key(key, salt), body, hashlib.sha256).digest()
    part = target.with_name(target.name + ".part")
    fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(MAGIC + salt + tag + body)
    os.replace(part, target)


def decrypt(source: Path, target: Path, key: str, run=subprocess.run) -> None:
    raw = Path(source).read_bytes()
    if not raw.startswith(MAGIC) or len(raw) < len(MAGIC) + 48:
        raise BackupError("damaged")
    salt, tag, body = raw[len(MAGIC):len(MAGIC) + 16], raw[len(MAGIC) + 16:len(MAGIC) + 48], raw[len(MAGIC) + 48:]
    if not hmac.compare_digest(tag, hmac.new(_mac_key(key, salt), body, hashlib.sha256).digest()):
        raise BackupError("wrong_key")  # a wrong key and an altered file look the same: nothing is decrypted
    with tempfile.TemporaryDirectory(prefix="mealth-") as work:
        sealed = Path(work) / "sealed"
        sealed.write_bytes(body)
        _openssl(["-d", "-in", str(sealed), "-out", str(target)], key, run)


# ——— The archive ———

def _pack(root: Path, out: Path) -> int:
    count = 0
    with tarfile.open(out, "w:gz") as archive:
        for name in ("mealth.json", "data", "records"):
            path = root / name
            if not path.exists():
                continue
            for item in sorted([path] + (list(path.rglob("*")) if path.is_dir() else [])):
                relative = item.relative_to(root)
                if set(relative.parts) & SKIP or item.name.endswith((".tmp", ".part")) or item.name.startswith("demo-"):
                    continue
                archive.add(item, arcname=str(relative), recursive=False)
                count += item.is_file()
    return count


def _unpack(archive_path: Path, target: Path) -> int:
    """Only plain files and folders under mealth.json, data/ and records/; nothing outside the target, no links."""
    count = 0
    target = target.resolve()
    with tarfile.open(archive_path, "r:gz") as archive:
        members = archive.getmembers()
        for member in members:
            parts = Path(member.name).parts
            if (not parts or parts[0] not in ("mealth.json", "data", "records") or ".." in parts or Path(member.name).is_absolute()
                    or not (member.isfile() or member.isdir())):
                raise BackupError("unsafe")
            if os.path.commonpath([str(target), str((target / member.name).resolve())]) != str(target):
                raise BackupError("unsafe")
        for member in members:
            path = target / member.name
            if member.isdir():
                path.mkdir(mode=0o700, parents=True, exist_ok=True)
                continue
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            source = archive.extractfile(member)
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as handle:
                shutil.copyfileobj(source, handle)
            count += 1
    return count


# ——— Backup and restore ———

def run_backup(config, key: str | None = None, run=subprocess.run, now: datetime | None = None) -> dict:
    """One encrypted backup of this project. Returns {file, files, bytes}; old backups beyond KEEP are removed."""
    key = key or load_key(run)
    place = folder(config)
    if not place.parent.exists():
        raise BackupError("no_folder")
    place.mkdir(exist_ok=True)
    now = now or datetime.now(timezone.utc).replace(microsecond=0)
    stamp = now.strftime("%Y%m%d-%H%M%S")
    target = place / f"mealth-{stamp}{SUFFIX}"
    with tempfile.TemporaryDirectory(prefix="mealth-") as work:  # plain data stays on this Mac, in a 0700 folder
        plain = Path(work) / "plain.tar.gz"
        files = _pack(config.root, plain)
        encrypt(plain, target, key, run)
    for old in sorted(place.glob("mealth-*" + SUFFIX))[:-KEEP]:
        old.unlink()
    outcome = {"file": target.name, "files": files, "bytes": target.stat().st_size, "at": now.isoformat()}
    from . import labs
    labs.write_private(config.data_dir / "backup.json", {"last": outcome})
    return outcome


def backups(config) -> list:
    place = folder(config)
    return sorted((p.name for p in place.glob("mealth-*" + SUFFIX)), reverse=True) if place.is_dir() else []


def restore(config, name: str | None = None, target: Path | None = None, key: str | None = None, run=subprocess.run) -> dict:
    """Opens a backup (the newest by default) into `target` (a new, empty folder by default, next to the project), so
    nothing current is overwritten. The person then points MEALTH_HOME at it, or moves it into place."""
    key = key or load_key(run)
    found = backups(config)
    if name is None and not found:
        raise BackupError("no_folder")
    name = name or found[0]
    if "/" in name or not name.endswith(SUFFIX):
        raise BackupError("unsafe")
    target = Path(target) if target else config.root.parent / f"MEALTH restored {name[7:22]}"
    if target.exists() and any(target.iterdir()):
        raise BackupError("unsafe")
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="mealth-") as work:
        plain = Path(work) / "plain.tar.gz"
        decrypt(folder(config) / name, plain, key, run)
        files = _unpack(plain, target)
    return {"restored": str(target), "files": files, "from": name}


def status(config) -> dict:
    import json
    try:
        last = json.loads((config.data_dir / "backup.json").read_text(encoding="utf-8")).get("last")
    except (OSError, ValueError):
        last = None
    chosen = settings(config)
    return {"on": bool(chosen.get("on")), "folder": "iCloud Drive/MEALTH Backup" if not chosen.get("folder") else "custom",
            "last": last, "icloud": ICLOUD.is_dir(), "home": str(config.root) == str(DEFAULT_HOME)}


def remove_everything(config, confirm: str, run=subprocess.run) -> dict:
    """«Remove all MEALTH data»: the project's data/ and records/, mealth.json, and MEALTH's Keychain items (the model
    key, the backup key and the device connections).
    Needs the word REMOVE. Backups in iCloud stay (they are encrypted; the person deletes them in Finder)."""
    if confirm != "REMOVE":
        raise ValueError("confirm")
    removed = []
    for name in ("data", "records"):
        path = config.root / name
        if path.is_dir():
            shutil.rmtree(path)
            removed.append(name + "/")
    if config.path.is_file():
        config.path.unlink()
        removed.append("mealth.json")
    items = 0
    from . import models
    connected = [(keychain.service_name(label), "oauth") for label in ("Oura", "WHOOP", "Withings")] + \
        [(keychain.service_name("Garmin"), "personal-api")]
    for service, account in [(KEY_SERVICE, "key")] + [(models.KEY_SERVICE, vendor) for vendor in models.VENDORS] + connected:
        try:
            items += keychain.delete(service, account, run=run)
        except keychain.KeychainError:
            pass
    return {"removed": removed, "keychain_items": items}

