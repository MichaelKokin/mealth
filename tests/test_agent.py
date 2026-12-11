"""Step 6: the model adapters, the Keychain, the encrypted backup, the daily run, the chat inbox, the MCP tools, setup.
Nothing here calls a model, the network or the real Keychain: every call goes through a fake."""
import io
import json
import os
import shlex
import subprocess
import tarfile
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import _path  # noqa: F401

from mealth import backup, daily, inbox, journal, keychain, mcp, models, setup
from mealth.config import Config
from mealth.store import Store

TODAY = date(2026, 3, 10)
FAKE_KEY = "sk-ant-" + "x" * 40  # made up, the right shape only


class FakeKeychain:
    """Stands in for /usr/bin/security: keeps items in a dict and records every command line."""

    def __init__(self):
        self.items, self.calls = {}, []

    def __call__(self, command, input=None, capture_output=True, timeout=None, **_):
        self.calls.append((list(command), input))
        if command[1] == "-i":  # add-generic-password -U -s "service" -a "account" -X hex
            words = shlex.split(input.decode())
            service, account = words[words.index("-s") + 1], words[words.index("-a") + 1]
            self.items[(service, account)] = bytes.fromhex(words[words.index("-X") + 1]).decode()
            return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")
        service, account = command[command.index("-s") + 1], command[command.index("-a") + 1]
        found = self.items.get((service, account))
        if command[1] == "delete-generic-password":
            self.items.pop((service, account), None)
            return SimpleNamespace(returncode=0 if found else 44, stdout=b"", stderr=b"")
        if found is None:
            return SimpleNamespace(returncode=44, stdout=b"", stderr=b"")
        return SimpleNamespace(returncode=0, stdout=found.encode() if "-w" in command else b"", stderr=b"")


def done(stdout=b"", code=0):
    return SimpleNamespace(returncode=code, stdout=stdout, stderr=b"")


class Base(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.config = Config(self.folder.name)
        self.config.data.update(timezone="Europe/Berlin", language="en")
        self.config.save()
        self.store = Store(self.config.store_path)
        self.keys = FakeKeychain()

    def tearDown(self):
        self.folder.cleanup()


class Models(Base):
    def setUp(self):
        super().setUp()
        found = mock.patch("mealth.models.shutil.which", side_effect=lambda name: "/fake/bin/" + name)
        found.start()
        self.addCleanup(found.stop)
    def test_no_model_is_said_plainly(self):
        with self.assertRaises(models.ModelError) as caught:
            models.ask(self.config, "hi")
        self.assertEqual(caught.exception.reason, "missing")

    def test_claude_code_reads_its_json_and_cost(self):
        models.choose(self.config, "claude_code")
        seen = {}

        def run(command, input=None, **_):
            seen["command"], seen["input"] = command, input
            return done(json.dumps({"result": '{"sections": []}', "usage": {"input_tokens": 12, "output_tokens": 3},
                                    "total_cost_usd": 0.0012}).encode())
        reply = models.ask(self.config, {"steps": ["do"], "facts": {"a": 1}}, run=run)
        self.assertEqual(seen["command"][:3], ["/fake/bin/claude", "-p", "--output-format"])
        self.assertIn(b"do", seen["input"])  # the task goes in on stdin, never on the command line
        self.assertEqual(reply["data"], {"sections": []})
        self.assertEqual(reply["cost_usd"], 0.0012)

    def test_codex_reads_the_last_message_file(self):
        models.choose(self.config, "codex")

        def run(command, input=None, cwd=None, **_):
            Path(command[command.index("--output-last-message") + 1]).write_text('{"ok": 1}')
            return done()
        reply = models.ask(self.config, "task", run=run)
        self.assertEqual(reply["data"], {"ok": 1})

    def test_missing_command_and_timeout(self):
        models.choose(self.config, "claude_code")
        with mock.patch("mealth.models.shutil.which", return_value=None), self.assertRaises(models.ModelError) as caught:
            models.ask(self.config, "x", run=lambda *a, **k: self.fail("ran"))
        self.assertEqual(caught.exception.reason, "not_installed")

        def missing(*_, **__):
            raise FileNotFoundError
        with self.assertRaises(models.ModelError) as caught:
            models.ask(self.config, "x", run=missing)
        self.assertEqual(caught.exception.reason, "not_installed")

        def slow(*_, **__):
            raise subprocess.TimeoutExpired("claude", 1)
        with self.assertRaises(models.ModelError) as caught:
            models.ask(self.config, "x", run=slow)
        self.assertEqual(caught.exception.reason, "timeout")

    def test_api_key_goes_to_the_keychain_only(self):
        models.save_key("anthropic", FAKE_KEY, run=self.keys)
        models.choose(self.config, "api", "anthropic", "a-model")
        sent = {}

        def http(url, body, headers, timeout, method="POST"):
            sent.update(url=url, headers=headers)
            return {"content": [{"type": "text", "text": "hello"}], "usage": {"input_tokens": 4, "output_tokens": 1}}
        outcome = models.hello(self.config, run=self.keys, http=http)
        self.assertTrue(outcome["ok"])
        self.assertEqual(sent["headers"]["x-api-key"], FAKE_KEY)
        written = (self.config.data_dir / "model.json").read_text() + self.config.path.read_text()
        self.assertNotIn(FAKE_KEY, written)  # never in a file
        self.assertTrue(models.status(self.config, run=self.keys)["key_saved"])
        self.assertNotIn(FAKE_KEY, json.dumps(models.status(self.config, run=self.keys)))

    def test_a_bad_key_shape_is_refused(self):
        with self.assertRaises(ValueError):
            models.save_key("anthropic", "not a key", run=self.keys)
        self.assertEqual(self.keys.items, {})

    def test_no_key_and_openai(self):
        models.choose(self.config, "api", "openai", "m")
        with self.assertRaises(models.ModelError) as caught:
            models.ask(self.config, "x", run=self.keys, http=lambda *a, **k: {})
        self.assertEqual(caught.exception.reason, "no_key")
        models.save_key("openai", "sk-" + "y" * 40, run=self.keys)
        reply = models.ask(self.config, "x", run=self.keys, want_json=False,
                           http=lambda *a, **k: {"choices": [{"message": {"content": "hello"}}], "usage": {"prompt_tokens": 2, "completion_tokens": 1}})
        self.assertEqual(reply["text"], "hello")

    def test_ollama(self):
        models.choose(self.config, "ollama", name="small")
        reply = models.ask(self.config, "x", http=lambda url, body, *a, **k: {"response": '{"a": 2}', "prompt_eval_count": 5, "eval_count": 2})
        self.assertEqual(reply["data"], {"a": 2})
        self.assertEqual(reply["cost_usd"], 0)
        self.assertEqual(models.ollama_models(http=lambda *a, **k: {"models": [{"name": "small"}]}), ["small"])

    def test_demo_model_is_never_called(self):
        self.config.data["model"] = {"kind": "claude_code", "demo": True}
        with self.assertRaises(models.ModelError) as caught:
            models.ask(self.config, "x", run=lambda *a, **k: self.fail("called"))
        self.assertEqual(caught.exception.reason, "refused")

    def test_the_real_keychain_is_off_in_tests(self):
        self.assertEqual(os.environ.get("MEALTH_NO_KEYCHAIN"), "1")
        with self.assertRaises(keychain.KeychainError):
            keychain.load(models.KEY_SERVICE, "anthropic")


class Backups(Base):
    KEY = "ABCDEF-GHJKMN-PQRSTU-VWXYZ2-345678-9ABCDE-FGHJKM-NPQRST"

    def setUp(self):
        super().setUp()
        self.cloud = Path(self.folder.name) / "cloud"
        self.config.data["backup"] = {"on": True, "folder": str(self.cloud)}
        self.config.save()
        (self.config.root / "records" / "labs").mkdir(parents=True)
        (self.config.root / "records" / "labs" / "made-up.txt").write_text("glucose 5.1 made up")

    def test_round_trip_keeps_nothing_plain_in_the_cloud(self):
        made = backup.run_backup(self.config, key=self.KEY)
        blob = (self.cloud / made["file"]).read_bytes()
        self.assertTrue(blob.startswith(backup.MAGIC))
        self.assertNotIn(b"glucose", blob)
        self.assertNotIn(b"mealth.json", blob)
        target = Path(self.folder.name) / "restored"
        backup.restore(self.config, target=target, key=self.KEY)
        self.assertEqual((target / "records" / "labs" / "made-up.txt").read_text(), "glucose 5.1 made up")

    def test_wrong_key_and_tampering(self):
        made = backup.run_backup(self.config, key=self.KEY)
        with self.assertRaises(backup.BackupError) as caught:
            backup.restore(self.config, target=Path(self.folder.name) / "r1", key=self.KEY.replace("A", "B", 1))
        self.assertEqual(caught.exception.reason, "wrong_key")
        path = self.cloud / made["file"]
        data = bytearray(path.read_bytes())
        data[-5] ^= 1
        path.write_bytes(bytes(data))
        with self.assertRaises(backup.BackupError):
            backup.restore(self.config, target=Path(self.folder.name) / "r2", key=self.KEY)

    def test_restore_never_overwrites(self):
        backup.run_backup(self.config, key=self.KEY)
        busy = Path(self.folder.name) / "busy"
        busy.mkdir()
        (busy / "x").write_text("keep")
        with self.assertRaises(backup.BackupError):
            backup.restore(self.config, target=busy, key=self.KEY)
        self.assertEqual((busy / "x").read_text(), "keep")

    def test_unsafe_archive_is_refused(self):
        archive = Path(self.folder.name) / "bad.tar"
        with tarfile.open(archive, "w:gz") as tar:
            info = tarfile.TarInfo("../outside.txt")
            info.size = 1
            tar.addfile(info, io.BytesIO(b"x"))
        with self.assertRaises(backup.BackupError) as caught:
            backup._unpack(archive, Path(self.folder.name) / "out")
        self.assertEqual(caught.exception.reason, "unsafe")
        self.assertFalse((Path(self.folder.name) / "outside.txt").exists())

    def test_key_lives_in_the_keychain(self):
        backup.store_key(self.KEY, run=self.keys)
        self.assertEqual(backup.load_key(run=self.keys), self.KEY)
        self.assertNotIn(self.KEY, self.config.path.read_text())

    def test_remove_everything_needs_the_word(self):
        with self.assertRaises(ValueError):
            backup.remove_everything(self.config, "yes", run=self.keys)
        backup.store_key(self.KEY, run=self.keys)
        gone = backup.remove_everything(self.config, "REMOVE", run=self.keys)
        self.assertIn("records/", gone["removed"])
        self.assertFalse(self.config.path.exists())
        self.assertEqual(self.keys.items, {})


class Inbox(Base):
    def test_weight_and_food_lines_are_read_others_stay(self):
        path = inbox.path_for(self.config)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("weight 81.4 kg\nsomething else entirely\n")
        found = inbox.process(self.store, self.config, now=datetime(2026, 3, 10, 9, tzinfo=timezone.utc))
        self.assertEqual(found["read"], 1)
        self.assertEqual(found["left"], 1)
        self.assertIn("something else", path.read_text())
        self.assertEqual(self.store.rows("weight")[-1]["value"], 81.4)


class Daily(Base):
    def new_device_day(self):
        self.store.add([{"metric": "steps", "day": TODAY.isoformat(), "value": 8000, "unit": "steps", "source": "oura",
                         "kind": "measured", "via": "made up"}])
    def run_all(self, **swaps):
        return daily.run_all(self.store, self.config, today=TODAY, sync=lambda c: {"state": "skipped", "reason": "nothing_connected"}, **swaps)

    def test_quiet_day_does_not_call_the_model(self):
        models.choose(self.config, "claude_code")
        self.run_all(ask=lambda *a, **k: {"data": {"sections": []}})  # the first run sees everything as new
        entry = self.run_all(ask=lambda *a, **k: self.fail("model called on a quiet day"))
        tasks = {t["task"]: t for t in entry["tasks"]}
        self.assertEqual(list(tasks), list(daily.TASKS))
        self.assertEqual(tasks["overview"]["reason"], "quiet")
        self.assertEqual(tasks["backup"]["reason"], "backup_off")
        self.assertEqual(entry["state"], "ok")

    def test_changed_day_writes_the_overview(self):
        models.choose(self.config, "claude_code")
        self.run_all(ask=lambda *a, **k: {"data": {"sections": []}})
        self.new_device_day()
        asked = []
        entry = self.run_all(ask=lambda config, task: asked.append(task) or {"data": {"sections": {}, "language": "en"}, "model": "fake"})
        tasks = {t["task"]: t for t in entry["tasks"]}
        self.assertEqual((tasks["labs"]["reason"], tasks["overview"]["reason"]), ("no_new_files", "written"))
        self.assertEqual(len(asked), 1)
        broken = self.run_all(ask=lambda *a, **k: {"data": {"sections": []}})  # the written overview made the next run quiet
        self.assertEqual([t["reason"] for t in broken["tasks"] if t["task"] == "overview"], ["quiet"])

    def test_an_error_is_logged_and_the_run_goes_on(self):
        def broken(config):
            raise RuntimeError("made up")
        entry = daily.run_all(self.store, self.config, today=TODAY, sync=broken)
        self.assertEqual(entry["tasks"][0], {"task": "sync", "state": "error", "reason": "failed", "detail": {"kind": "RuntimeError"}})
        self.assertEqual(len(entry["tasks"]), len(daily.TASKS))
        self.assertEqual(entry["state"], "error")
        board = daily.board(self.config, today=TODAY)
        self.assertEqual(board["today"]["state"], "error")
        self.assertEqual(len(board["days"]), 14)
        self.assertIsNone(board["next"])  # nothing installed, so no next run

    def test_model_failure_is_named(self):
        models.choose(self.config, "claude_code")

        def refuse(*a, **k):
            raise models.ModelError("timeout")
        self.new_device_day()
        entry = self.run_all(ask=refuse)
        overview = [t for t in entry["tasks"] if t["task"] == "overview"][0]
        self.assertEqual(overview["reason"], "model_timeout")


class Connector(Base):
    def call(self, name, args):
        reply = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}, self.store, self.config)
        return reply["result"]

    def test_handshake_and_list(self):
        hello = mcp.handle({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}}, self.store, self.config)
        self.assertEqual(hello["result"]["serverInfo"]["name"], "mealth")
        names = [t["name"] for t in mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, self.store, self.config)["result"]["tools"]]
        self.assertEqual(names, ["log_food", "log_weight", "log_measurement", "add_journal_mark", "get_today_summary"])
        self.assertIsNone(mcp.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}, self.store, self.config))

    def test_tools_write_the_same_records_as_the_page(self):
        today = datetime.now(self.config.tz).date().isoformat()
        self.assertFalse(self.call("log_weight", {"kg": 80.2})["isError"])
        self.assertEqual(self.store.rows("weight")[-1]["value"], 80.2)
        self.assertEqual(self.store.rows("weight")[-1]["source"], "chat")
        self.assertFalse(self.call("log_food", {"kcal": 2100, "protein": 120})["isError"])
        self.assertTrue(self.store.rows("eaten_kcal"))
        self.assertFalse(self.call("log_measurement", {"values": {"waist": 84}})["isError"])
        self.assertEqual(self.store.rows("waist")[-1]["value"], 84)
        self.assertFalse(self.call("add_journal_mark", {"habit": "sauna"})["isError"])
        self.assertIn("sauna", journal.journal(journal.path_for(self.config))[today]["marks"])
        summary = json.loads(self.call("get_today_summary", {})["content"][0]["text"])
        self.assertIn("weight", summary["numbers"])
        self.assertIn("sauna", summary["journal"])

    def test_bad_input_is_an_error_not_a_record(self):
        self.assertTrue(self.call("log_weight", {"kg": 900})["isError"])
        self.assertTrue(self.call("log_measurement", {"values": {"nose": 3}})["isError"])
        self.assertTrue(self.call("nothing", {})["isError"])
        self.assertEqual(self.store.rows("weight"), [])

    def test_stdio_loop(self):
        lines = io.StringIO('{"jsonrpc":"2.0","id":7,"method":"ping"}\nnot json\n')
        out = io.StringIO()
        mcp.serve(self.config, stdin=lines, stdout=out)
        replies = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(replies[0], {"jsonrpc": "2.0", "id": 7, "result": {}})
        self.assertEqual(replies[1]["error"]["code"], -32700)


class Setup(Base):
    def test_steps_can_be_done_or_skipped(self):
        self.assertEqual(setup.state(self.config)["next"], "language")
        setup.apply(self.config, "language", {"language": "es", "name": "Alex", "how": "done"}, run=self.keys)
        setup.apply(self.config, "devices", {"devices": ["oura"], "how": "skipped"}, run=self.keys)
        state = setup.state(self.config)
        self.assertEqual((state["done"], state["skipped"], state["next"]), (["language"], ["devices"], "profile"))
        self.assertEqual(self.config.data["language"], "es")

    def test_backup_on_makes_a_key_in_the_keychain(self):
        setup.apply(self.config, "storage", {"backup": True, "how": "done"}, run=self.keys)
        self.assertTrue(backup.settings(self.config)["on"])
        self.assertEqual(len(self.keys.items), 1)
        self.assertNotIn(backup.load_key(run=self.keys), self.config.path.read_text())

    def test_schedule_is_only_agreed_never_installed_here(self):
        setup.apply(self.config, "schedule", {"time": "06:45", "agreed": True}, run=self.keys)
        self.assertEqual(self.config.data["daily"], {"time": "06:45", "agreed": True, "installed": False})
        with self.assertRaises(ValueError):
            setup.apply(self.config, "schedule", {"time": "25:00"}, run=self.keys)

    def test_daily_job_exists_only_after_yes(self):
        from mealth import services
        self.assertNotIn("daily", services.plists(self.config))
        setup.apply(self.config, "schedule", {"time": "06:45", "agreed": True}, run=self.keys)
        job = services.plists(self.config)["daily"]
        self.assertEqual(job["StartCalendarInterval"], {"Hour": 6, "Minute": 45})

    def test_model_key_from_the_page_goes_to_the_keychain(self):
        setup.apply(self.config, "model", {"kind": "api", "vendor": "anthropic", "key": FAKE_KEY, "name": "m"}, run=self.keys)
        self.assertNotIn(FAKE_KEY, self.config.path.read_text())
        self.assertEqual(models.choice(self.config)["kind"], "api")

    def test_demo_keeps_nothing_and_shows_fourteen_days(self):
        setup.apply(self.config, "language", {"language": "ru"}, demo=True)
        self.assertEqual(self.config.data["language"], "en")
        shown = setup.demo_payload(self.config, TODAY)
        states = [d["state"] for d in shown["daily"]["days"]]
        self.assertEqual(len(states), 14)
        self.assertIn("error", states)
        self.assertIn("none", states)
        self.assertTrue(shown["backup"]["on"])
        self.assertTrue(shown["model"]["choice"]["demo"])
        self.assertLessEqual(shown["model"]["test"]["at"], TODAY.isoformat())  # a past check, never tomorrow

    def test_wizard_in_terminal_with_every_step_skipped(self):
        answers = iter(["-"] * 7 + [""])
        said = []
        setup.wizard(self.config, ask=lambda _: next(answers), say=said.append, run=self.keys)
        state = setup.state(self.config)
        self.assertEqual(len(state["skipped"]), 7)
        self.assertEqual(state["done"], ["summary"])


if __name__ == "__main__":
    unittest.main()
