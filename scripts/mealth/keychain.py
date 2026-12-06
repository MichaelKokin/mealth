"""Secrets live in the macOS Keychain, never in files, logs or chat.

The `security` tool that ships with macOS writes and reads the items. The secret travels on its standard input
as hex (`security -i` reads commands from stdin), so it never shows up in the process list or shell history.
Items are named "MEALTH <Source>", so the person can find and delete them in Keychain Access.
"""
from __future__ import annotations

import json
import os
import re
import subprocess

SECURITY = "/usr/bin/security"
NAME = re.compile(r"[A-Za-z0-9 ._-]{1,64}")


class KeychainError(RuntimeError):
    pass


def service_name(source: str) -> str:
    return "MEALTH " + source


def _real(run):
    """MEALTH_NO_KEYCHAIN=1 (set by the tests) makes sure nothing reaches the person's real Keychain."""
    if run is subprocess.run and os.environ.get("MEALTH_NO_KEYCHAIN"):
        raise KeychainError("Keychain access is turned off (MEALTH_NO_KEYCHAIN)")


def _checked(*names):
    for name in names:
        if not NAME.fullmatch(name):
            raise KeychainError("Unsupported Keychain item name")


def save(service: str, account: str, payload: dict, run=subprocess.run) -> None:
    _checked(service, account)
    _real(run)
    secret = json.dumps(payload, separators=(",", ":")).encode("ascii").hex()
    command = f'add-generic-password -U -s "{service}" -a "{account}" -X {secret}\n'
    result = run([SECURITY, "-i"], input=command.encode("ascii"), capture_output=True, timeout=30)
    if result.returncode or result.stderr.strip():
        raise KeychainError("Could not save to the Keychain (is it unlocked?)")


def load(service: str, account: str, run=subprocess.run) -> dict | None:
    _checked(service, account)
    _real(run)
    result = run([SECURITY, "find-generic-password", "-s", service, "-a", account, "-w"],
                 capture_output=True, timeout=30)
    if result.returncode == 44:  # errSecItemNotFound
        return None
    if result.returncode:
        raise KeychainError("Could not read the Keychain (is it unlocked?)")
    text = result.stdout.decode("utf-8", "replace").strip()
    if text and not text.startswith("{") and re.fullmatch(r"[0-9a-fA-F]+", text):
        text = bytes.fromhex(text).decode("utf-8")
    return json.loads(text) if text else None


def delete(service: str, account: str, run=subprocess.run) -> bool:
    _checked(service, account)
    _real(run)
    result = run([SECURITY, "delete-generic-password", "-s", service, "-a", account],
                 capture_output=True, timeout=30)
    return result.returncode == 0


def exists(service: str, account: str, run=subprocess.run) -> bool:
    """Whether the item is there, without reading the secret (no -w: only the item's attributes come back)."""
    _checked(service, account)
    _real(run)
    result = run([SECURITY, "find-generic-password", "-s", service, "-a", account], capture_output=True, timeout=30)
    if result.returncode == 44:
        return False
    if result.returncode:
        raise KeychainError("Could not read the Keychain (is it unlocked?)")
    return True
