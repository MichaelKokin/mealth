"""The page's API: localhost only, every card with source and date, strict headers."""
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from datetime import date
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
        for name in ("pulse", "ribbon", "pearls"):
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

    def test_server_listens_on_loopback_only(self):
        self.assertEqual(self.httpd.server_address[0], "127.0.0.1")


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


if __name__ == "__main__":
    unittest.main()
