"""End to end through the command line in an empty folder, the Swift parser, and a scan for personal strings."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

import _path

ROOT = _path.ROOT


def run(args, home, check=True):
    # A home of its own next to the project: the commands look in ~/Downloads, iCloud Drive and the Health Auto Export
    # folder, and a test must never read the real ones.
    fake_home = Path(home).parent / "home"
    fake_home.mkdir(exist_ok=True)
    env = {**os.environ, "MEALTH_HOME": str(home), "PYTHONPATH": str(ROOT / "scripts"), "HOME": str(fake_home)}
    result = subprocess.run([sys.executable, "-m", "mealth", *args], capture_output=True, text=True, env=env,
                            cwd=home, timeout=60)
    if check and result.returncode:
        raise AssertionError(result.stdout + result.stderr)
    return result


class CliTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.home = Path(self.folder.name) / "MEALTH"
        self.home.mkdir()

    def tearDown(self):
        self.folder.cleanup()

    def test_init_food_apple_and_status_in_an_empty_folder(self):
        info = json.loads(run(["init", "--timezone", "Europe/Berlin", "--language", "en"], self.home).stdout)
        self.assertEqual(info["timezone"], "Europe/Berlin")
        self.assertEqual((self.home / ".gitignore").read_text().splitlines()[0], "data/")
        self.assertEqual((self.home / "data").stat().st_mode & 0o777, 0o700)
        out = run(["food", "add", "--day", "2026-12-01", "--kcal", "2050", "--protein", "120",
                   "--source", "Notebook", "--final"], self.home).stdout
        self.assertIn("(final)", out)
        export = self.home / "export.zip"
        with ZipFile(export, "w") as archive:
            archive.writestr("apple_health_export/export.xml",
                             '<HealthData><ExportDate value="2026-12-02 09:00:00 +0100"/>'
                             '<Record type="HKQuantityTypeIdentifierBodyMass" sourceName="Renpho" unit="kg" value="80.1" '
                             'startDate="2026-12-01 07:30:00 +0100" endDate="2026-12-01 07:30:00 +0100"/></HealthData>')
        first = json.loads(run(["import-apple", str(export)], self.home).stdout)
        self.assertEqual(first["rows"], 1)
        self.assertEqual(run(["import-apple", str(export), "--if-changed"], self.home).stdout, "")
        status = json.loads(run(["status"], self.home).stdout)
        self.assertEqual({s["source"] for s in status["sources"]}, {"Notebook", "Renpho"})
        self.assertEqual(status["keychain"], {})  # nothing enabled, so the Keychain is not even asked

    def test_bad_food_entry_fails_cleanly(self):
        run(["init"], self.home)
        result = run(["food", "add", "--day", "2099-01-01", "--kcal", "100", "--source", "x"], self.home, check=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn("error:", result.stderr)

    def test_sync_without_sources_and_services_need_consent(self):
        run(["init"], self.home)
        self.assertIn("No API sources", run(["sync"], self.home).stdout)
        refused = run(["services", "install"], self.home, check=False)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("--yes", refused.stderr)
        printed = run(["services", "print"], self.home).stdout
        self.assertIn("local.mealth.dashboard", printed)
        self.assertIn("local.mealth.sync", printed)

    def test_connect_refuses_to_run_without_a_terminal(self):
        run(["init"], self.home)
        result = run(["connect", "oura"], self.home, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("own Terminal", result.stdout + result.stderr)

    def test_demo_data_is_labelled(self):
        run(["init"], self.home)
        run(["demo"], self.home)
        import sqlite3
        db = sqlite3.connect(self.home / "data" / "demo.sqlite3")
        sources = {row[0] for row in db.execute("SELECT DISTINCT source FROM observations")}
        vias = {row[0] for row in db.execute("SELECT DISTINCT via FROM observations")}
        db.close()
        self.assertTrue(all(source.endswith("(demo)") for source in sources))
        self.assertEqual(len(vias), 1)
        self.assertIn("demo", vias.pop())
        self.assertFalse((self.home / "data" / "mealth.sqlite3").stat().st_size > 20000)


@unittest.skipUnless(shutil.which("swiftc"), "needs the Xcode command line tools")
class SwiftParserTests(unittest.TestCase):
    def test_heart_rate_parser_selftest(self):
        with tempfile.TemporaryDirectory() as folder:
            binary = Path(folder) / "mealth-pulse"
            build = subprocess.run(["xcrun", "swiftc", "-framework", "CoreBluetooth", "-lsqlite3",
                                    str(ROOT / "scripts" / "pulse" / "heart_rate_receiver.swift"), "-o", str(binary)],
                                   capture_output=True, text=True, timeout=300)
            self.assertEqual(build.returncode, 0, build.stderr)
            result = subprocess.run([str(binary), "--selftest"], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("selftest ok", result.stdout)


class RepositoryHygieneTests(unittest.TestCase):
    """Generic guards for anyone contributing: no home paths, mail addresses, tokens or data files in the repo."""

    ALLOWED_MAIL = {"noreply@anthropic.com"}

    def files(self):
        listed = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
                                capture_output=True, text=True)
        names = listed.stdout.split() if listed.returncode == 0 else []
        paths = [ROOT / name for name in names] or [p for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts]
        return [p for p in paths if p.is_file() and p.suffix not in {".png", ".jpg", ".webp", ".zip"}]

    def test_no_personal_paths_mail_or_secrets(self):
        home = re.compile(r"/Users/(?!<|you\b|name\b|\$)[A-Za-z0-9._-]+")
        mail = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
        token = re.compile(r"\b(?:sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,})")
        problems = []
        for path in self.files():
            text = path.read_text(encoding="utf-8", errors="ignore")
            relative = path.relative_to(ROOT)
            for pattern, what in ((home, "home path"), (token, "token")):
                for match in pattern.finditer(text):
                    problems.append(f"{relative}: {what} {match.group(0)[:20]}")
            for match in mail.finditer(text):
                if match.group(0) not in self.ALLOWED_MAIL and not match.group(0).endswith("@users.noreply.github.com"):
                    problems.append(f"{relative}: mail {match.group(0)}")
        self.assertEqual(problems, [])

    def test_no_data_files_are_tracked(self):
        for path in self.files():
            relative = path.relative_to(ROOT).as_posix()
            self.assertFalse(relative.startswith(("data/", ".private/")), relative)
            self.assertNotIn(path.suffix, {".sqlite3", ".db", ".xml", ".csv", ".fit"}, relative)


class DocumentationTests(unittest.TestCase):
    """The skill is only as good as its pointers: every file it names must exist."""

    def test_skill_has_frontmatter(self):
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        head = text.split("---")[1]
        self.assertIn("name: mealth", head)
        self.assertRegex(head, r"description: .{80,}")

    def test_every_named_reference_exists(self):
        missing = []
        for document in [ROOT / "SKILL.md", ROOT / "README.md", ROOT / "README.ru.md", *sorted((ROOT / "references").glob("*.md"))]:
            text = document.read_text(encoding="utf-8")
            for name in re.findall(r"references/([a-z0-9-]+\.md)", text):
                if not (ROOT / "references" / name).is_file():
                    missing.append(f"{document.name} → references/{name}")
            for target in re.findall(r"\]\(([^)#:]+)\)", text):
                if not (document.parent / target).exists():
                    missing.append(f"{document.name} → {target}")
        self.assertEqual(missing, [])

    def test_example_configuration_loads(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        from mealth.config import Config
        with tempfile.TemporaryDirectory() as folder:
            shutil.copy(ROOT / "examples" / "mealth.example.json", Path(folder) / "mealth.json")
            config = Config(folder)
            self.assertEqual(config.enabled_sources(), ["oura"])
            self.assertEqual(config.prefer("weight"), ["Renpho"])
            self.assertEqual(config.prefer("steps"), ["Oura"])
            # Steps show the day's largest count; "*" does not change that, a source named for steps does.
            self.assertTrue(config.highest("steps"))
            self.assertFalse(config.highest("weight"))
            config.data["prefer"]["steps"] = ["Oura"]
            self.assertFalse(config.highest("steps"))
            config.data["highest"] = []
            config.data["prefer"].pop("steps")
            self.assertFalse(config.highest("steps"))
            self.assertEqual(config.timezone_name, "Europe/Berlin")


if __name__ == "__main__":
    unittest.main()
