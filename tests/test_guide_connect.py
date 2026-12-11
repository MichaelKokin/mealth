"""The setup guide, the Connect page's status, and the helpers that save the person time (export finder, iCloud)."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timezone
from http.client import HTTPConnection
from pathlib import Path
from zipfile import ZipFile

import _path

from mealth import connect, guide, keychain, server, state
from mealth.config import Config
from mealth.sources import apple_health
from mealth.store import Store

RECORD = ('<Record type="HKQuantityTypeIdentifierBodyMass" sourceName="Renpho" unit="kg" value="80.1" '
          'startDate="2026-12-01 07:30:00 +0100" endDate="2026-12-01 07:30:00 +0100"/>')


def write_export(path: Path, xml_name="apple_health_export/export.xml"):
    with ZipFile(path, "w") as archive:
        archive.writestr("apple_health_export/export_cda.xml", "<ClinicalDocument>" + "x" * 20000 + "</ClinicalDocument>")
        archive.writestr(xml_name, f'<HealthData locale="ru_RU"><ExportDate value="2026-12-02 09:00:00 +0100"/>{RECORD}</HealthData>')


class AppleHelpersTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def test_localized_xml_is_found_by_content_not_name(self):
        path = self.root / "экспорт.zip"
        write_export(path, "apple_health_export/экспорт.xml")
        with ZipFile(path) as archive:
            self.assertEqual(apple_health.health_xml(archive), "apple_health_export/экспорт.xml")
        config = Config(self.root)
        config.data.update(timezone="Europe/Berlin")
        result = apple_health.import_export(Store(config.store_path), config, path)
        self.assertEqual(result["rows"], 1)
        self.assertEqual(result["sources"], ["Renpho"])

    def test_a_zip_without_health_data_is_refused(self):
        path = self.root / "photos.zip"
        with ZipFile(path, "w") as archive:
            archive.writestr("a.xml", "<Other/>")
        with ZipFile(path) as archive, self.assertRaises(ValueError):
            apple_health.health_xml(archive)

    def test_find_exports_looks_only_in_the_given_folders_and_recent_files(self):
        downloads, deeper = self.root / "Downloads", self.root / "Downloads" / "old"
        deeper.mkdir(parents=True)
        write_export(downloads / "export.zip")
        write_export(downloads / "old-export.zip")
        os.utime(downloads / "old-export.zip", (time.time() - 40 * 86400,) * 2)
        write_export(deeper / "export.zip")
        with ZipFile(downloads / "photos.zip", "w") as archive:
            archive.writestr("x.jpg", "x")
        found = apple_health.find_exports([downloads, self.root / "missing"])
        self.assertEqual([Path(item["path"]).name for item in found], ["export.zip"])
        self.assertFalse(found[0]["in_icloud_only"])

    def test_icloud_placeholder_is_downloaded_then_waited_for(self):
        calls, naps = [], []
        ok = apple_health.download_from_icloud(Path("/x/export.zip"), run=lambda args, **kw: calls.append(args),
                                               sleep=naps.append, check=lambda p: len(naps) < 3)
        self.assertTrue(ok)
        self.assertEqual(len(naps), 3)
        self.assertEqual(calls, [["/usr/bin/brctl", "download", "/x/export.zip"]])
        never = apple_health.download_from_icloud(Path("/x/e.zip"), wait=4, run=lambda *a, **k: None,
                                                  sleep=lambda s: None, check=lambda p: True)
        self.assertFalse(never)


class StateAndKeychainTests(unittest.TestCase):
    def test_state_keeps_the_last_result_and_clears_a_fixed_error(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Config(folder)
            state.record(config, "oura", error="scope", detail="403")
            self.assertEqual(state.load(config)["oura"]["error"], "scope")
            state.record(config, "oura", rows=12)
            entry = state.load(config)["oura"]
            self.assertNotIn("error", entry)
            self.assertEqual(entry["rows"], 12)
            state.record(config, "oura", error="something new")
            self.assertEqual(state.load(config)["oura"]["error"], "other")
            self.assertEqual(state.path(config).stat().st_mode & 0o777, 0o600)

    def test_exists_never_asks_for_the_secret(self):
        seen = []

        def fake(args, **kwargs):
            seen.append(args)
            return subprocess.CompletedProcess(args, 44 if "missing" in args[-1] else 0, b"", b"")
        self.assertTrue(keychain.exists("MEALTH Oura", "oauth", run=fake))
        self.assertFalse(keychain.exists("MEALTH Oura", "missing", run=fake))
        self.assertTrue(all("-w" not in args for args in seen))
        with self.assertRaises(keychain.KeychainError):
            keychain.exists("MEALTH Oura", "oauth")  # the real Keychain is switched off in tests


class GuideTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.config = Config(self.folder.name)
        self.config.data.update(port=9123, callback_port=9124)

    def tearDown(self):
        self.folder.cleanup()

    def test_every_source_has_timed_steps_and_official_links(self):
        sources = guide.sources(self.config)
        self.assertEqual(tuple(sources), guide.ORDER)
        for name, source in sources.items():
            self.assertTrue(source["steps"], name)
            person = sum(step["minutes"] for step in source["steps"] if step["who"] == "person")
            self.assertEqual(source["person_minutes"], person, name)
            self.assertTrue(source["pitfalls"], name)
            for step in source["steps"]:
                self.assertIn(step["who"], ("person", "agent"))
                self.assertGreater(step["minutes"], 0)
                if step.get("url"):
                    self.assertTrue(step["url"].startswith("https://"), step["url"])

    def test_fast_path_comes_first_and_fits_the_time_budget(self):
        sources = guide.sources(self.config)
        self.assertEqual(guide.ORDER[0], "apple_health")
        self.assertLessEqual(sources["apple_health"]["person_minutes"], 15)
        self.assertLessEqual(sum(source["person_minutes"] for source in sources.values()), 60)

    def test_copy_values_follow_the_configured_ports(self):
        values = {item["label"]: item["value"] for step in guide.for_page(self.config, "en")["oura"]["steps"]
                  for item in step["copy"]}
        self.assertEqual(values["Redirect URI"], "http://localhost:9124/callback")
        self.assertEqual(values["Privacy Policy"], "http://localhost:9123/privacy")
        self.assertEqual(values["Scopes"], "daily heartrate spo2 workout")

    def test_every_language_is_complete(self):
        for language in ("ru", "en", "es"):
            page = guide.for_page(self.config, language)
            for name, source in page.items():
                self.assertTrue(source["adds"] and source["name"], (language, name))
                for step in source["steps"]:
                    self.assertTrue(step["do"], (language, name))
                self.assertTrue(all(source["pitfalls"]))
        text = guide.describe(self.config, "oura", "ru")
        self.assertIn("Шаг 1/", text)
        self.assertIn("мин", text)

    def test_waiting_is_shown_apart_from_the_persons_actions(self):
        apple = guide.sources(self.config)["apple_health"]
        self.assertEqual(apple["wait_minutes"], 5)
        self.assertIn("+ ~5 мин ожидания", guide.describe(self.config, "apple_health", "ru"))
        self.assertIn("+ ~5 min waiting", guide.describe(self.config, "apple_health", "en"))
        self.assertNotIn("waiting", guide.person_time(guide.sources(self.config)["oura"], "en"))

    def test_oura_form_asks_for_every_scope_mealth_requests(self):
        from mealth.sources import oura
        form = guide.for_page(self.config, "en")["oura"]["steps"][1]["do"]
        for scope in oura.PROVIDER["scopes"].split():
            self.assertIn(scope, form)
        self.assertNotIn("optional", form)


class ConfigRefreshTests(unittest.TestCase):
    def test_the_running_page_picks_up_an_edited_config_and_keeps_the_last_good_one(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Config(folder)
            config.data["hide"] = []
            config.save()
            self.assertFalse(config.refresh())
            path = Path(folder) / "mealth.json"
            path.write_text(json.dumps({"hide": ["steps"]}), encoding="utf-8")
            os.utime(path, ns=(time.time_ns() + 10**9, time.time_ns() + 10**9))
            self.assertTrue(config.refresh())
            self.assertEqual(config.hidden(), {"steps"})
            path.write_text("{broken", encoding="utf-8")
            os.utime(path, ns=(time.time_ns() + 2 * 10**9, time.time_ns() + 2 * 10**9))
            self.assertFalse(config.refresh())
            self.assertEqual(config.hidden(), {"steps"})


class ConnectLoadsRightAwayTests(unittest.TestCase):
    def test_connect_runs_the_first_load_in_the_persons_terminal(self):
        import argparse
        import contextlib
        import io
        from unittest import mock
        import mealth.__main__ as cli

        class Fake:
            PROVIDER = {"label": "Oura"}
            seen = []

            @staticmethod
            def sync(store, config, token_for, days=30):
                Fake.seen.append(days)
                return 7

        with tempfile.TemporaryDirectory() as folder:
            config = Config(folder)
            args = argparse.Namespace(source="oura", port=None, paste=False, redirect=None, no_sync=False)
            out = io.StringIO()
            with mock.patch.object(cli.oauth, "connect"), mock.patch.object(cli, "_adapter", return_value=Fake), \
                    contextlib.redirect_stdout(out):
                self.assertEqual(cli.cmd_connect(args, config), 0)
                args.no_sync = True
                cli.cmd_connect(args, config)
            self.assertEqual(Fake.seen, [90])
            self.assertIn("Loading the last 90 days", out.getvalue())
            entry = state.load(config)["oura"]
            self.assertTrue(entry.get("ok"))
            self.assertTrue(config.source("oura").get("enabled"))


class ConnectStatusTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.config = Config(self.folder.name)
        self.config.data.update(language="en", plan=["apple_health", "oura", "garmin"])
        self.store = Store(self.config.store_path)

    def tearDown(self):
        self.folder.cleanup()

    def status(self, has=lambda name: False):
        return connect.status(self.config, self.store, now=datetime(2026, 12, 6, tzinfo=timezone.utc), has=has)

    def test_a_fresh_plan_waits_for_the_person(self):
        result = self.status()
        self.assertEqual(result["plan"], ["apple_health", "oura", "garmin"])
        self.assertEqual({name: result["sources"][name]["status"] for name in result["plan"]},
                         {"apple_health": "waiting", "oura": "waiting", "garmin": "waiting"})
        self.assertEqual(result["sources"]["whoop"]["status"], "off")
        sources = guide.sources(self.config)
        self.assertEqual(result["person_minutes_left"], sum(sources[name]["person_minutes"] for name in result["plan"]))
        self.assertEqual((result["done"], result["total"]), (0, 3))

    def test_import_saved_key_and_error_each_show(self):
        state.record(self.config, "apple_health", rows=500, extra={"exported_at": "2026-12-05T10:00:00+01:00",
                                                                    "sources": ["Renpho", "iPhone"]})
        state.record(self.config, "garmin", error="needs_key")
        result = self.status(has=lambda name: name == "oura")
        apple, oura, garmin = (result["sources"][name] for name in ("apple_health", "oura", "garmin"))
        self.assertEqual(apple["status"], "connected")
        self.assertEqual(apple["found_sources"], ["Renpho", "iPhone"])
        self.assertEqual(oura["status"], "agent")  # the key is saved: the first sync is the agent's step
        self.assertEqual(garmin["status"], "error")
        self.assertIn("Garmin key", garmin["fix"])
        self.assertIn("python3 -m mealth connect garmin", garmin["fix_command"])
        self.assertEqual(result["done"], 1)

    def test_without_a_plan_it_shows_what_is_set_up(self):
        self.config.data.pop("plan")
        self.assertEqual(self.status()["plan"], ["apple_health"])
        self.config.data["sources"] = {"withings": {"enabled": True}}
        self.assertEqual(self.status()["plan"], ["withings"])


    def test_demo_counter_matches_the_demo_sources_and_never_asks_the_keychain(self):
        from mealth import demo
        state.record(self.config, "garmin", error="needs_key")  # a real state must not leak into the demo
        self.store.add(demo.rows(self.config.tz, days=10))

        def keychain_asked(name):
            raise AssertionError("the demo asked the Keychain about " + name)

        result = connect.status(self.config, self.store, now=datetime(2026, 12, 6, tzinfo=timezone.utc),
                                has=keychain_asked, demo=True)
        self.assertEqual(result["plan"], list(connect.DEMO_PLAN))
        self.assertEqual((result["done"], result["total"]), (len(connect.DEMO_PLAN), len(connect.DEMO_PLAN)))
        self.assertTrue(all(result["sources"][name]["status"] == "connected" for name in result["plan"]))
        self.assertEqual(result["sources"]["garmin"]["status"], "off")
        self.assertEqual(result["person_minutes_left"], 0)
        self.assertGreater(result["sources"]["oura"]["rows"], 0)


class ConnectEndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.config = Config(cls.folder.name)
        cls.config.data.update(language="ru", plan=["apple_health", "oura"])
        cls.store = Store(cls.config.store_path)
        cls.httpd = server.serve(cls.store, cls.config, 0)
        cls.port = cls.httpd.server_address[1]
        cls.httpd.RequestHandlerClass = server.make_handler(cls.store, cls.config, cls.port)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.folder.cleanup()

    def get(self, path, host=None):
        connection = HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("GET", path, headers={"Host": host or f"localhost:{self.port}"})
        response = connection.getresponse()
        body = response.read()
        connection.close()
        return response, body

    def test_connect_endpoint(self):
        response, body = self.get("/api/connect")
        data = json.loads(body)
        self.assertEqual(response.status, 200)
        self.assertEqual(data["plan"], ["apple_health", "oura"])
        self.assertEqual(data["sources"]["oura"]["status"], "waiting")  # Keychain off in tests: unknown, not saved
        self.assertTrue(data["values"]["redirect"].endswith("/callback"))
        self.assertNotIn("project", data["values"])

    def test_privacy_page_for_vendor_forms(self):
        response, body = self.get("/privacy")
        self.assertEqual(response.status, 200)
        self.assertIn("text/html", response.getheader("Content-Type"))
        self.assertIn("127.0.0.1", body.decode())
        self.assertIn("default-src 'none'", response.getheader("Content-Security-Policy"))
        response, _ = self.get("/privacy", host="evil.example:80")
        self.assertEqual(response.status, 403)

    def test_static_files(self):
        for path in ("/", "/base.js", "/charts.js", "/figure.js", "/pages.js", "/app.js", "/style.css", "/heart.svg", "/lang/en.json"):
            response, body = self.get(path)
            self.assertEqual(response.status, 200, path)
            self.assertTrue(body)

    def test_demo_pulse_says_demo(self):
        data = server.demo_pulse()
        self.assertTrue(data["live"])
        self.assertIn("demo", data["source"])
        self.assertIn("demo", data["via"])


class CollectAndDemoTests(unittest.TestCase):
    def test_skipped_metrics_are_never_written(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Config(folder)
            config.data.update(timezone="Europe/Berlin", skip=["body_fat"])
            store = Store(config.store_path, skip=config.skipped())
            row = {"day": "2026-12-01", "source": "Renpho", "via": "Apple Health export", "unit": "%"}
            self.assertEqual(store.add([{**row, "metric": "body_fat", "value": 24.0},
                                        {**row, "metric": "weight", "value": 61.0, "unit": "kg"}]), 1)
            self.assertEqual([r["metric"] for r in store.rows()], ["weight"])

    def test_demo_leaves_out_the_diary_when_the_plan_has_none(self):
        from mealth import demo
        tz = Config(tempfile.gettempdir()).tz
        without = {row["metric"] for row in demo.rows(tz, food=False)}
        self.assertNotIn("eaten_kcal", without)
        self.assertIn("eaten_kcal", {row["metric"] for row in demo.rows(tz)})


class FindCommandTests(unittest.TestCase):
    def test_import_apple_find_uses_downloads_only(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            project = home / "MEALTH"
            project.mkdir()
            env = {**os.environ, "HOME": str(home), "MEALTH_HOME": str(project), "PYTHONPATH": str(_path.SCRIPTS)}

            def run(*args):
                return subprocess.run([sys.executable, "-m", "mealth", *args], capture_output=True, text=True, env=env,
                                      cwd=project, timeout=60)
            self.assertEqual(run("import-apple", "--find").returncode, 3)
            (home / "Downloads").mkdir()
            write_export(home / "Downloads" / "Export.zip")
            result = run("import-apple", "--find")
            self.assertEqual(result.returncode, 0, result.stderr)
            found = json.loads(result.stdout)["found"]
            self.assertEqual([Path(item["path"]).name for item in found], ["Export.zip"])
            imported = run("import-apple", found[0]["path"])
            self.assertEqual(json.loads(imported.stdout)["rows"], 1, imported.stderr)
            self.assertEqual(json.loads((project / "data" / "state.json").read_text())["apple_health"]["rows"], 1)


if __name__ == "__main__":
    unittest.main()
