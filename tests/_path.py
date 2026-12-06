"""Put scripts/ on the import path, so tests import the same `mealth` package a project uses."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
# Tests never touch the real Keychain: an accidental call fails instead of reading it.
os.environ["MEALTH_NO_KEYCHAIN"] = "1"
