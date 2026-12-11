"""MEALTH.app: telling MEALTH from another program on the port, attaching or starting the page, and the build."""
import json
import os
import plistlib
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import _path

from mealth import mac_app, server
from mealth.config import Config
from mealth.store import Store

ROOT = _path.ROOT


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Other(BaseHTTPRequestHandler):
    """Some other program on the port: answers everything with its own page."""
    status = 200

    def do_GET(self):
        body = b"<html>not mealth</html>"
        self.send_response(self.status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


class Missing(Other):
    status = 404


def running(httpd):
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


class AttachOrStartTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.config = Config(self.folder.name)
        self.config.data.update(timezone="Europe/Berlin", language="ru")
        self.servers = []

    def tearDown(self):
        for httpd in self.servers:
            httpd.shutdown()
            httpd.server_close()
        self.folder.cleanup()

    def mealth_page(self):
        store = Store(self.config.store_path)
        httpd = server.serve(store, self.config, 0)
        port = httpd.server_address[1]
        httpd.RequestHandlerClass = server.make_handler(store, self.config, port)
        self.servers.append(running(httpd))
        return port

    def other_program(self, handler=Other):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.servers.append(running(httpd))
        return httpd.server_address[1]

    def test_probe_tells_mealth_from_another_program_and_from_nothing(self):
        self.assertEqual(mac_app.probe(self.mealth_page()), "mealth")
        self.assertEqual(mac_app.probe(self.other_program()), "other")
        self.assertEqual(mac_app.probe(self.other_program(Missing)), "other")
        self.assertEqual(mac_app.probe(free_port()), "free")

    def test_a_running_page_is_used_as_it_is_and_never_stopped_by_the_app(self):
        port = self.mealth_page()
        self.config.data["port"] = port
        popen = mock.Mock(side_effect=AssertionError("must not start a second server"))
        reply = mac_app.start(self.config, popen=popen)
        self.assertEqual(reply, {"url": f"http://127.0.0.1:{port}/", "pid": None, "attached": True})

    def test_another_program_on_the_port_is_left_alone_and_named_in_the_persons_language(self):
        port = self.other_program()
        self.config.data["port"] = port
        popen = mock.Mock(side_effect=AssertionError("must not start a server on a taken port"))
        reply = mac_app.launch_reply(self.config, popen=popen)
        self.assertIsNone(reply["url"])
        self.assertIsNone(reply["pid"])
        self.assertIn(str(port), reply["error"])
        self.assertIn("Порт", reply["error"])
        self.assertEqual(reply["labels"]["quit"], "Завершить MEALTH")
        self.assertEqual(set(reply["labels"]), set(mac_app.LABELS))

    def test_a_free_port_gets_a_page_the_app_can_stop(self):
        port = free_port()
        self.config.data["port"] = port
        self.config.save()
        with mock.patch.dict(os.environ, {"PYTHONPATH": str(ROOT / "scripts")}):
            reply = mac_app.start(self.config)
        try:
            self.assertFalse(reply["attached"])
            self.assertIsInstance(reply["pid"], int)
            self.assertEqual(mac_app.probe(port), "mealth")
        finally:
            os.kill(reply["pid"], 15)
        deadline = time.monotonic() + 10
        while mac_app.probe(port, timeout=0.3) != "free" and time.monotonic() < deadline:
            time.sleep(0.1)
        self.assertEqual(mac_app.probe(port), "free")
        self.assertTrue((self.config.data_dir / "logs" / "app.log").exists())

    def test_a_page_that_dies_at_start_is_reported_with_its_log(self):
        self.config.data["port"] = free_port()
        dead = mock.Mock()
        dead.return_value.poll.return_value = 1
        reply = mac_app.launch_reply(self.config, popen=dead)
        self.assertIsNone(reply["url"])
        self.assertIn("app.log", reply["error"])


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.config = Config(Path(self.folder.name) / "project")
        self.config.root.mkdir()
        self.dest = Path(self.folder.name) / "Applications"
        self.calls = []

    def tearDown(self):
        self.folder.cleanup()

    def run_fake(self, command, **_):
        self.calls.append([str(part) for part in command])
        if command[0] == "swiftc":
            Path(command[-1]).write_bytes(b"binary")
        return subprocess.CompletedProcess(command, 0, b"", b"")

    def test_the_build_makes_a_bundle_that_knows_its_project_and_python(self):
        app = mac_app.build(self.config, self.dest, python="/usr/bin/python3", run=self.run_fake, compiler=["swiftc"])
        self.assertEqual(app, self.dest / "MEALTH.app")
        with open(app / "Contents" / "Info.plist", "rb") as handle:
            info = plistlib.load(handle)
        self.assertEqual(info["CFBundleIdentifier"], mac_app.BUNDLE_ID)
        self.assertEqual(info["CFBundleExecutable"], "MEALTH")
        self.assertTrue(info["NSAppTransportSecurity"]["NSAllowsLocalNetworking"])
        settings = json.loads((app / "Contents" / "Resources" / "mealth-app.json").read_text())
        self.assertEqual(settings["project"], str(self.config.root))
        self.assertEqual(settings["python"], "/usr/bin/python3")
        self.assertEqual(set(settings["labels"]), set(mac_app.LABELS))
        self.assertNotIn("url", settings)  # by default the app finds or starts this project's page
        self.assertTrue((app / "Contents" / "MacOS" / "MEALTH").exists())
        compile_call = self.calls[0]
        self.assertEqual(compile_call[:2], ["swiftc", "-O"])
        self.assertIn(str(mac_app.SOURCE), compile_call)
        self.assertIn("--selftest", self.calls[1])
        self.assertEqual(self.calls[-1][:3], ["codesign", "--force", "--sign"])
        self.assertEqual(self.calls[-1][3], "-")  # ad hoc: built here, never distributed

    def test_a_fixed_address_must_be_a_local_page(self):
        app = mac_app.build(self.config, self.dest, run=self.run_fake, compiler=["swiftc"], url="http://127.0.0.1:9000")
        settings = json.loads((app / "Contents" / "Resources" / "mealth-app.json").read_text())
        self.assertEqual(settings["url"], "http://127.0.0.1:9000/")
        for bad in ("https://example.com/", "http://example.com:80/", "file:///etc/hosts", "http://127.0.0.1/"):
            with self.assertRaises(ValueError):
                mac_app.build(self.config, self.dest, run=self.run_fake, compiler=["swiftc"], url=bad)

    def test_a_rebuild_replaces_its_own_app_but_never_someone_elses(self):
        mac_app.build(self.config, self.dest, run=self.run_fake, compiler=["swiftc"])
        mac_app.build(self.config, self.dest, run=self.run_fake, compiler=["swiftc"])
        foreign = Path(self.folder.name) / "Other" / "MEALTH.app"
        (foreign / "Contents").mkdir(parents=True)
        (foreign / "Contents" / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": "com.example.other"}))
        with self.assertRaises(mac_app.NotOurs):
            mac_app.build(self.config, foreign.parent, run=self.run_fake, compiler=["swiftc"])
        with self.assertRaises(mac_app.NotOurs):
            mac_app.remove(foreign.parent)
        self.assertEqual(plistlib.loads((foreign / "Contents" / "Info.plist").read_bytes())["CFBundleIdentifier"],
                         "com.example.other")
        self.assertEqual(mac_app.remove(self.dest), self.dest / "MEALTH.app")
        self.assertFalse((self.dest / "MEALTH.app").exists())
        self.assertIsNone(mac_app.remove(self.dest))

    def test_without_the_command_line_tools_the_build_says_how_to_get_them(self):
        def missing(command, **_):
            return subprocess.CompletedProcess(command, 2, "", "")
        with self.assertRaises(mac_app.NeedsTools) as caught:
            mac_app.swift_compiler(run=missing)
        self.assertIn("xcode-select --install", str(caught.exception))
        self.assertIn("browser", str(caught.exception))

    def test_the_command_needs_a_yes(self):
        env = {**os.environ, "MEALTH_HOME": str(self.config.root), "PYTHONPATH": str(ROOT / "scripts"),
               "HOME": str(Path(self.folder.name) / "home")}
        result = subprocess.run([sys.executable, "-m", "mealth", "app", "build", "--dest", str(self.dest)],
                                capture_output=True, text=True, env=env, cwd=self.config.root, timeout=60)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--yes", result.stderr)
        self.assertFalse(self.dest.exists())

    @unittest.skipUnless(shutil.which("xcrun") and subprocess.run(["xcode-select", "-p"], capture_output=True).returncode == 0,
                         "no Command Line Tools")
    def test_the_swift_source_compiles_and_keeps_vendor_pages_out_of_the_window(self):
        with tempfile.TemporaryDirectory() as folder:
            binary = Path(folder) / "MEALTH"
            build = subprocess.run(["xcrun", "swiftc", "-framework", "AppKit", "-framework", "WebKit",
                                    str(mac_app.SOURCE), "-o", str(binary)], capture_output=True, text=True, timeout=300)
            self.assertEqual(build.returncode, 0, build.stderr)
            result = subprocess.run([str(binary), "--selftest"], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("selftest ok", result.stdout)


if __name__ == "__main__":
    unittest.main()
