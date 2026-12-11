"""The page's API: localhost only, every card with source and date, strict headers."""
import json
import shutil
import sqlite3
import tempfile
import threading
import time
import unittest
from datetime import date, datetime, timedelta
from http.client import HTTPConnection
from pathlib import Path

import _path  # noqa: F401

from mealth import pulse, server
from mealth.config import Config
from mealth.store import Store


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.config = Config(cls.folder.name)
        cls.config.data.update(timezone="Europe/Berlin", language="ru")
        cls.store = Store(cls.config.store_path)
        today = date.today().isoformat()
        cls.store.add([
            {"metric": "weight", "value": 80.2, "unit": "kg", "day": today, "time": today + "T07:30:00+01:00",
             "source": "Withings", "via": "Withings API"},
            {"metric": "steps", "value": 4200, "unit": "steps", "day": today, "source": "Oura", "via": "Oura API v2"},
        ])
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
        connection.request("GET", path, headers={"Host": host or f"127.0.0.1:{self.port}"})
        response = connection.getresponse()
        body = response.read()
        connection.close()
        return response, body

    def test_summary_cards_carry_source_and_date(self):
        response, body = self.get("/api/summary")
        data = json.loads(body)
        self.assertEqual(response.status, 200)
        cards = {card["metric"]: card for card in data["cards"]}
        self.assertEqual((cards["weight"]["source"], cards["weight"]["via"]), ("Withings", "Withings API"))
        self.assertEqual(cards["weight"]["label"], "Вес")
        self.assertTrue(cards["steps"]["today"] and cards["steps"]["summed"])
        for card in data["cards"]:
            self.assertTrue(card["source"] and card["day"])

    def test_hidden_metrics_stay_off_the_page(self):
        self.config.data["hide"] = ["steps"]
        try:
            _, body = self.get("/api/summary")
            self.assertNotIn("steps", {card["metric"] for card in json.loads(body)["cards"]})
            _, body = self.get("/api/series?metric=steps&days=30")
            self.assertEqual(json.loads(body)["rows"], [])
            self.assertEqual(len(self.store.rows("steps")), 1)  # kept in the store
        finally:
            self.config.data["hide"] = []

    def test_a_busy_port_gives_a_clear_message(self):
        with self.assertRaises(server.PortBusy) as caught:
            server.serve(self.store, self.config, self.port)
        self.assertIn(str(self.port), str(caught.exception))

    def test_other_hosts_are_refused(self):
        response, _ = self.get("/api/summary", host="evil.example:80")
        self.assertEqual(response.status, 403)

    def test_static_page_has_a_strict_policy(self):
        response, body = self.get("/")
        self.assertEqual(response.status, 200)
        self.assertIn(b"/app.js", body)
        self.assertIn("default-src 'none'", response.getheader("Content-Security-Policy"))
        self.assertEqual(response.getheader("Cache-Control"), "no-store")

    def test_decorations_are_served_and_carry_no_metadata(self):
        import struct
        response, body = self.get("/decor/grain.svg")
        self.assertEqual((response.status, response.getheader("Content-Type")), (200, "image/svg+xml"))
        for name in ("pulse", "ribbon", "pearls", "heart", "capsule", "drop"):
            response, body = self.get(f"/decor/{name}.webp")
            self.assertEqual((response.status, response.getheader("Content-Type")), (200, "image/webp"))
            chunks, i = [], 12
            while i < len(body):
                size = struct.unpack("<I", body[i + 4:i + 8])[0]
                chunks.append(body[i:i + 4])
                i += 8 + size + (size & 1)
            # Only the picture and its transparency: no colour profile, EXIF or XMP.
            self.assertEqual(set(chunks) - {b"VP8X", b"ALPH", b"VP8 ", b"VP8L"}, set(), name)
            self.assertEqual(body[20] & 0x2C, 0, name)
        response, _ = self.get("/decor/../app.js")
        self.assertEqual(response.status, 404)

    def test_series_energy_and_pulse(self):
        _, body = self.get("/api/series?metric=weight&days=30")
        self.assertEqual(json.loads(body)["rows"][0]["source"], "Withings")
        response, body = self.get("/api/energy")
        self.assertFalse(json.loads(body)["formula"]["ready"])
        _, body = self.get("/api/insights")  # steps and weight only: no morning score, so no readouts
        self.assertEqual((json.loads(body)["available"], json.loads(body)["reason"]), (False, "no_score"))
        _, body = self.get("/api/pulse")
        self.assertFalse(json.loads(body)["live"])
        response, _ = self.get("/api/series?metric=weight&days=x")
        self.assertEqual(response.status, 400)
        response, _ = self.get("/../../etc/passwd")
        self.assertEqual(response.status, 404)

    def test_workouts_story_and_one_day(self):
        _, body = self.get("/api/workouts?days=30")
        self.assertEqual((json.loads(body)["source"], json.loads(body)["sessions"]), (None, []))
        _, body = self.get("/api/story")
        self.assertEqual((json.loads(body)["week"], json.loads(body)["months"]), ([], []))  # one day of data: nothing to compare
        _, body = self.get("/api/day?day=" + date.today().isoformat())
        values = json.loads(body)["values"]
        self.assertLessEqual({("weight", "Withings"), ("steps", "Oura")}, {(v["metric"], v["source"]) for v in values})
        self.assertEqual(values[0]["label"], "Вес")  # body comes first, in the language kept in mealth.json
        for bad in ("2026-13-01", "today", "2026-1-1"):
            response, _ = self.get("/api/day?day=" + bad)
            self.assertEqual(response.status, 400, bad)

    def test_labs_show_only_results_and_the_person_decides_on_the_queue(self):
        from mealth import labs
        base = labs.folder(self.config)
        base.mkdir(parents=True, exist_ok=True)
        self.addCleanup(shutil.rmtree, self.config.records_dir)  # other tests expect no records folder
        self.addCleanup(labs.path_for(self.config).unlink)
        (base / "march.pdf").write_bytes(b"%PDF-1.4 test")
        text = "Collection date: 2026-03-02\nGlucose    104    mg/dL    70 - 99\nOmega-3 Index    11.2    umol/L    5.0 - 15.0"
        labs.scan(self.config, read=lambda paths: [{"file": str(path), "pages": [{"text": text, "how": "text"}], "error": None}
                                                   for path in paths])
        data = json.loads(self.get("/api/labs")[1])
        self.assertEqual(([row["name"] for row in data["results"]], len(data["queue"])), (["Glucose"], 1))
        item = data["queue"][0]["id"]
        self.assertEqual(self.post("/api/labs/review", {"id": item, "action": "confirm"}, origin="http://evil.example")[0], 403)
        self.assertEqual(self.post("/api/labs/review", {"id": "none", "action": "skip"})[0], 404)
        self.assertEqual(self.post("/api/labs/review", {"id": item, "action": "fix", "values": {"date": "1999-99-99"}}),
                         (400, {"error": "bad request", "field": "date"}))
        status, reply = self.post("/api/labs/review", {"id": item, "action": "fix", "values": {"value": "11.4"}})
        self.assertEqual((status, reply["result"]["value"], reply["result"]["fixed"]), (200, 11.4, True))
        data = json.loads(self.get("/api/labs")[1])
        self.assertEqual((sorted(row["name"] for row in data["results"]), data["queue"]), (["Glucose", "Omega-3 Index"], []))
        response, body = self.get("/api/labs/file?name=march.pdf")
        self.assertEqual((response.status, response.getheader("Content-Type"), body), (200, "application/pdf", b"%PDF-1.4 test"))
        for name in ("../mealth.json", "/etc/hosts", "", "march.txt"):
            self.assertEqual(self.get("/api/labs/file?name=" + name)[0].status, 404, name)

    def test_server_listens_on_loopback_only(self):
        self.assertEqual(self.httpd.server_address[0], "127.0.0.1")

    def post(self, path, payload, origin="own", host=None, kind="application/json", raw=None):
        host = host or f"127.0.0.1:{self.port}"
        headers = {"Host": host, "Content-Type": kind}
        if origin:
            headers["Origin"] = "http://" + host if origin == "own" else origin
        connection = HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("POST", path, body=raw if raw is not None else json.dumps(payload).encode(), headers=headers)
        response = connection.getresponse()
        body = response.read()
        connection.close()
        return response.status, json.loads(body or b"null")

    def test_a_measurement_reshapes_the_figure_and_a_tweak_stays_a_figure_preference(self):
        status, reply = self.post("/api/body/add", {"day": self.today(), "source": "tape", "values": {"waist": 91, "inseam": 80, "x": 3}})
        self.assertEqual((status, reply["values"]), (200, {"waist": 91.0, "inseam": 80.0}))
        status, _ = self.post("/api/body/add", {"day": self.today(), "source": "tape", "values": {"waist": 900}})
        self.assertEqual(status, 400)
        response, body = self.get("/api/figure")
        figure = json.loads(body)
        self.assertEqual(response.status, 200)
        self.assertEqual((figure["measured"]["waist"]["value"], figure["measured"]["waist"]["source"]), (91, "tape"))
        self.assertEqual((figure["state"]["waist"], figure["state"]["chest"]), ("measured", "estimated"))
        self.assertIn("shoulder_width", figure["savable"])
        self.assertNotIn("weight", figure["savable"])
        # The figure from measurements is exported by the page; the server has only the model from photos
        self.assertEqual(self.get("/api/figure/model")[0].status, 404)
        numbers = json.loads(self.get("/api/about")[1])["numbers"]
        waist = next(n for n in numbers if n["key"] == "tape.waist")
        self.assertEqual((waist["kind"], waist["share"]), ("reported", False))
        rows_before = len(self.store.rows("waist"))
        for bad in ({"base": "giant"}, {"build": 3}, {"overrides": {"waist": 500}}, {"overrides": {"colour": 1}}, {"overrides": [1]}):
            self.assertEqual(self.post("/api/figure/settings", bad)[0], 400, bad)
        status, reply = self.post("/api/figure/settings", {"base": "female", "build": 0.4, "overrides": {"waist": 80, "weight": 70}})
        self.assertEqual((status, reply["figure"]["base"], reply["figure"]["overrides"]), (200, "female", {"waist": 80.0, "weight": 70.0}))
        figure = json.loads(self.get("/api/figure")[1])
        self.assertEqual((figure["base"], figure["build"], figure["state"]["waist"], figure["state"]["weight"]), ("female", 0.4, "manual", "manual"))
        self.assertEqual(figure["measured"]["waist"]["value"], 91)  # the measurement itself is untouched
        self.assertEqual(len(self.store.rows("waist")), rows_before)  # a tweak never becomes a row

    def test_the_journal_is_written_by_a_tap_and_read_back(self):
        today = self.today()
        status, reply = self.post("/api/journal", {"day": today, "habit": "nap", "value": True})
        self.assertEqual((status, reply), (200, {"day": today, "marks": ["nap"], "none": False}))
        _, body = self.get("/api/journal")
        self.assertEqual(json.loads(body)["days"][today], {"marks": ["nap"], "none": False})
        self.assertEqual((self.config.data_dir / "journal.json").stat().st_mode & 0o777, 0o600)
        status, reply = self.post("/api/journal", {"day": today, "habit": "nap", "value": False})
        self.assertEqual((status, reply["marks"]), (200, []))
        self.assertNotIn(today, json.loads(self.get("/api/journal")[1])["days"])
        self.assertEqual(self.post("/api/journal", {"day": today, "habit": "coffee"})[0], 400)
        self.assertEqual(self.post("/api/journal", ["nap"])[0], 400)

    def test_the_food_field_writes_the_rows_of_food_add(self):
        today = self.today()
        status, reply = self.post("/api/food", {"text": "1 240 ккал", "day": today})
        self.assertEqual(status, 200)
        self.assertEqual(reply["saved"], [{"day": today, "final": False, "kcal": 1240}])
        yesterday = (date.fromisoformat(today) - timedelta(days=1))
        line = f"Итог: ДНЕВНИК {yesterday:%d.%m.%Y}: съедено 1850 ккал, ориентир 1900 ккал, белок 92 г"
        status, reply = self.post("/api/food", {"text": line, "day": today})
        self.assertEqual(reply["saved"], [{"day": yesterday.isoformat(), "final": True, "kcal": 1850, "target": 1900, "protein_g": 92}])
        rows = [row for row in self.store.rows("eaten_kcal") if row["source"] == "Дневник на странице MEALTH"]
        self.assertEqual({(row["day"], row["value"], row["kind"], row["via"]) for row in rows},
                         {(today, 1240, "reported", "food diary"), (yesterday.isoformat(), 1850, "reported", "food diary")})
        status, reply = self.post("/api/food", {"text": "съел много", "day": today})
        self.assertEqual((status, reply["reason"]), (400, "unknown"))
        self.assertTrue(json.loads(self.get("/api/summary")[1])["food_field"])

    def test_writes_come_only_from_the_page_itself_as_small_json(self):
        today = self.today()
        before = self.store.rows("eaten_kcal")
        for kwargs, expected in [({"origin": None}, 403), ({"origin": "http://evil.example"}, 403),
                                 ({"origin": "null"}, 403), ({"host": "evil.example:80"}, 403),
                                 ({"kind": "text/plain"}, 415), ({"kind": "application/x-www-form-urlencoded"}, 415),
                                 ({"raw": b"x" * 9000}, 413), ({"raw": b"{not json"}, 400)]:
            status, _ = self.post("/api/food", {"text": "1900", "day": today}, **kwargs)
            self.assertEqual(status, expected, kwargs)
        self.assertEqual(self.post("/api/journal", {"day": today, "habit": "nap"}, raw=b" " * 2000)[0], 413)
        self.assertEqual(self.post("/api/summary", {})[0], 404)
        self.assertEqual(self.store.rows("eaten_kcal"), before)
        self.assertNotIn(today, json.loads(self.get("/api/journal")[1])["days"])

    def test_the_page_scripts_and_dictionaries_are_served(self):
        _, page = self.get("/")
        for name in server.SCRIPTS:
            self.assertIn(f'src="/{name}"'.encode(), page)
            response, body = self.get(f"/{name}")
            self.assertEqual((response.status, response.getheader("Content-Type").split(";")[0]), (200, "text/javascript"), name)
        response, body = self.get("/lang/es.json")
        self.assertEqual((response.status, json.loads(body)["_meta"]["locale"].split("-")[0]), (200, "es"))
        for path in ("/lang/xx.json", "/lang/../server.py", "/lang/%2e%2e/i18n.json", "/lang/en"):
            self.assertEqual(self.get(path)[0].status, 404, path)
        data = json.loads(self.get("/api/summary")[1])
        self.assertEqual([item["code"] for item in data["languages"]], ["en", "es", "ru"])
        self.assertEqual(data["profile"], {"name": None, "born": None})

    def test_the_language_picked_in_the_header_is_kept(self):
        try:
            self.assertEqual(self.post("/api/language", {"language": "es"}), (200, {"language": "es"}))
            self.assertEqual(json.loads((self.config.root / "mealth.json").read_text())["language"], "es")
            data = json.loads(self.get("/api/summary")[1])
            self.assertEqual((data["language"], {c["metric"]: c["label"] for c in data["cards"]}["weight"]), ("es", "Peso"))
            for bad in ({"language": "xx"}, {"language": "../en"}, {"language": 7}, {}):
                self.assertEqual(self.post("/api/language", bad)[0], 400, bad)
            self.assertEqual(self.post("/api/language", {"language": "en"}, origin="http://evil.example")[0], 403)
            self.assertEqual(self.config.language, "es")
        finally:
            self.config.data["language"] = "ru"
            self.config.save()

    def test_records_are_listed_without_their_contents(self):
        folder = self.config.records_dir / "medical"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "letter.pdf").write_bytes(b"%PDF-1.4 demo letter")
        data = json.loads(self.get("/api/records")[1])
        self.assertEqual([item["name"] for item in data["medical"]["files"]], ["letter.pdf"])
        self.assertNotIn("demo letter", json.dumps(data))
        self.assertFalse(data["labs"]["exists"])

    def today(self):
        return datetime.now(self.config.tz).date().isoformat()


class PulseTests(unittest.TestCase):
    def test_latest_sample_is_live_for_a_minute(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "pulse.sqlite3"
            db = sqlite3.connect(path)
            db.execute("CREATE TABLE pulse (session TEXT, stamp INTEGER, day TEXT, bpm INTEGER, PRIMARY KEY (session, stamp))")
            now = time.time()
            db.executemany("INSERT INTO pulse VALUES (?, ?, ?, ?)", [("Polar H10 1A2B", int((now - 90) * 1000), "d", 70),
                                                                      ("Polar H10 1A2B", int((now - 2) * 1000), "d", 74)])
            db.commit()
            db.close()
            result = pulse.latest(path, now=now)
            self.assertEqual((result["live"], result["bpm"], result["source"]), (True, 74, "Polar H10 1A2B"))
            self.assertFalse(pulse.latest(path, now=now + 120)["live"])
        self.assertEqual(pulse.latest(Path("/nonexistent/pulse.sqlite3"))["live"], False)

    def test_a_sensor_known_only_by_its_bluetooth_identifier_gets_no_made_up_name(self):
        # Some receivers key samples by the peripheral's UUID; the page then says "heart rate sensor" instead.
        for session, shown in (("3f2a9c1e-7b4d-4e8a-9c21-5d6e7f8a9b0c", None), ("C4:7F:51:0A:2B:9E", None),
                               ("", None), ("Polar H10 1A2B", "Polar H10 1A2B"), ("WHOOP 4C0012345", "WHOOP 4C0012345")):
            self.assertEqual(pulse.device_name(session), shown, session)


if __name__ == "__main__":
    unittest.main()
