"""The 3D figure from measurements (built by body3d.js), its settings and GLB export, the share card's choices and the plumbing of the model from photos."""
import base64
import json
import shutil
import struct
import subprocess
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import _path  # noqa: F401

from mealth import about, body, figure3d, photo3d
from mealth.config import Config
from mealth.store import Store


WEB = Path(__file__).resolve().parents[1] / "scripts" / "mealth" / "web"
HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const context = vm.createContext({ console, el: () => ({}), tr: (key) => key, Buffer });
vm.runInContext(fs.readFileSync(process.argv[1], "utf8") + "\nthis.Body3D = Body3D;", context);
const B = context.Body3D;
const perimeter = (points) => points.reduce((s, p, i) => { const q = points[(i + 1) % points.length]; return s + Math.hypot(p[0] - q[0], p[2] - q[2]); }, 0);
const length = (points) => points.slice(1).reduce((s, p, i) => s + Math.hypot(p[0] - points[i][0], p[1] - points[i][1], p[2] - points[i][2]), 0);
const result = (function () { BODY })();
console.log(JSON.stringify(result));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class ShapeTests(unittest.TestCase):
    """The body is built in the page (body3d.js); these run that same file."""

    def js(self, body):
        out = subprocess.run(["node", "-e", HARNESS.replace("BODY", body), str(WEB / "body3d.js")], capture_output=True, text=True)
        if out.returncode:
            raise AssertionError(out.stderr)
        return json.loads(out.stdout)

    def test_missing_girths_are_estimated_from_height_weight_and_fat(self):
        got = self.js("""
          const plain = B.estimate({ height: 180 }, "male").values, heavy = B.estimate({ height: 180, weight: 100 }, "male").values;
          const fat = B.estimate({ height: 180, weight: 80, body_fat: 32 }, "male").values, lean = B.estimate({ height: 180, weight: 80, body_fat: 12 }, "male").values;
          const given = B.estimate({ height: 180, waist: 84 }, "male");
          const wide = B.estimate({ height: 180, chest: 120, hips: 115 }, "male").values;
          return { plain, heavy, fat, lean, kept: given.values.waist, estimated: given.estimated, wideNeck: wide.neck };""")
        for key in ("neck", "chest", "waist", "hips", "upper_arm", "thigh", "calf"):
            self.assertGreater(got["heavy"][key], got["plain"][key], key)  # heavier, wider
            self.assertTrue(20 < got["plain"][key] < 130, key)
        self.assertGreater(got["fat"]["waist"] - got["lean"]["waist"], got["fat"]["calf"] - got["lean"]["calf"])  # fat goes to the waist first
        self.assertEqual(got["kept"], 84)  # a given number is never changed
        self.assertNotIn("waist", got["estimated"])
        self.assertIn("chest", got["estimated"])
        self.assertIn("sleeve", got["estimated"])
        self.assertGreater(got["wideNeck"], got["plain"]["neck"])  # big given girths pull the unknown ones along
        self.assertAlmostEqual(got["plain"]["inseam"] / 180, 80 / 176, places=2)

    def test_each_number_is_measured_set_by_hand_or_estimated(self):
        got = self.js("""
          const r = B.resolve({ waist: { value: 90, day: "2026-05-01", source: "tape" }, height: { value: 175 } }, { waist: 84, hips: 101 }, "female", 0.5);
          return { state: r.state, waist: r.values.waist, hips: r.values.hips, height: r.values.height, base: r.base, build: r.build };""")
        self.assertEqual((got["state"]["waist"], got["state"]["hips"], got["state"]["height"], got["state"]["chest"]),
                         ("manual", "manual", "measured", "estimated"))
        self.assertEqual((got["waist"], got["hips"], got["height"], got["base"], got["build"]), (84, 101, 175, "female", 0.5))

    def test_the_body_stands_on_the_floor_at_its_height_with_girths_true_to_size(self):
        got = self.js("""
          const out = {};
          for (const base of ["male", "female", "neutral"]) {
            const p = B.resolve({ height: { value: 168 }, waist: { value: 80 }, chest: { value: 96 } }, {}, base);
            const m = B.build(p), v = m.positions;
            let lo = 1e9, hi = -1e9, bad = 0;
            for (let i = 0; i < v.length; i += 3) { lo = Math.min(lo, v[i + 1]); hi = Math.max(hi, v[i + 1]); }
            for (const x of v) if (!Number.isFinite(x)) bad++;
            for (const x of m.normals) if (!Number.isFinite(x)) bad++;
            const g = B.guides(m.plan);
            out[base] = { lo, hi, bad, vertices: v.length / 3, triangles: m.indices.length / 3, maxIndex: Math.max(...m.indices.slice(0, 100000)),
              waist: perimeter(g.waist.points), chest: perimeter(g.chest.points), waistY: g.waist.points[0][1], y: m.plan.y,
              cloth: m.tones.filter((t) => t === 1).length, organs: B.buildOrgans(m.plan).labels.length };
          }
          return out;""")
        for base, m in got.items():
            self.assertAlmostEqual(m["lo"], 0, delta=0.01, msg=base)
            self.assertAlmostEqual(m["hi"], 168, delta=0.5, msg=base)
            self.assertEqual(m["bad"], 0)
            self.assertTrue(10000 < m["vertices"] < 60000, m["vertices"])  # smooth, but light enough to rebuild while dragging
            self.assertLess(m["maxIndex"], m["vertices"])
            # The guide ring hugs the surface: its length is the measured girth, plus the tape lifted a few millimetres
            self.assertAlmostEqual(m["waist"], 80 + 2 * 3.1416 * 0.35, delta=80 * 0.03, msg=base)
            self.assertAlmostEqual(m["chest"], 96 + 2 * 3.1416 * 0.35, delta=96 * 0.03, msg=base)
            self.assertAlmostEqual(m["waistY"], m["y"]["waist"], delta=0.01)
            self.assertGreater(m["cloth"], 500)  # underwear-level, never bare
            self.assertEqual(m["organs"], 8)

    def test_lengths_follow_the_limb_and_the_sole(self):
        got = self.js("""
          const p = B.resolve({ height: { value: 180 }, sleeve: { value: 64 }, inseam: { value: 82 }, foot_length: { value: 27 } }, {}, "male");
          const m = B.build(p), g = B.guides(m.plan), P = m.plan;
          const legGap = g.inseam.points.map((q) => { const c = P.leg.centre(1, q[1]); return Math.hypot((q[0] - c[0]) / (P.leg.rx(q[1]) + 0.3), (q[2] - c[2]) / (P.leg.rz(q[1]) + 0.3)); });
          const sleeveX = g.sleeve.points.map((q) => q[0]);
          return { sleeve: length(g.sleeve.points), inseamTop: g.inseam.points[0][1], inseamBottom: g.inseam.points[g.inseam.points.length - 1][1],
            legGap: [Math.min(...legGap), Math.max(...legGap)], foot: length(g.foot_length.points), footY: g.foot_length.points.map((q) => q[1]),
            sleeveOutside: Math.min(...sleeveX), shoulder: P.shoulder, kinds: Object.fromEntries(Object.entries(g).map(([k, v]) => [k, v.kind])) };""")
        self.assertAlmostEqual(got["sleeve"], 64, delta=64 * 0.12)  # along the arm, not a straight line through the body
        self.assertAlmostEqual(got["inseamTop"], 82, delta=1.5)
        self.assertLess(got["inseamBottom"], 9)
        self.assertGreater(got["legGap"][0], 0.85)  # on the inner leg surface all the way down
        self.assertLess(got["legGap"][1], 1.15)
        self.assertAlmostEqual(got["foot"], 27, delta=1.5)
        self.assertTrue(all(0 < y < 1 for y in got["footY"]))  # along the sole edge
        self.assertGreater(got["sleeveOutside"], got["shoulder"] * 0.7)  # on the outer arm, outside the trunk
        for key in ("chest", "waist", "hips", "neck", "upper_arm", "thigh", "calf"):
            self.assertEqual(got["kinds"][key], "ring")
        for key in ("sleeve", "inseam", "foot_length"):
            self.assertEqual(got["kinds"][key], "line")

    def test_the_download_is_the_tuned_shape_as_gltf_binary_in_metres(self):
        got = self.js("""
          const measured = { height: { value: 180 }, waist: { value: 84 } };
          const plain = B.glb(B.build(B.resolve(measured, {}, "male"))), tuned = B.glb(B.build(B.resolve(measured, { height: 160, waist: 100 }, "male")));
          return [Buffer.from(plain).toString("base64"), Buffer.from(tuned).toString("base64")];""")
        docs = []
        for blob in got:
            data = base64.b64decode(blob)
            magic, version, total = struct.unpack_from("<III", data, 0)
            self.assertEqual((magic, version, total), (0x46546C67, 2, len(data)))
            json_length, json_kind = struct.unpack_from("<II", data, 12)
            self.assertEqual((json_kind, json_length % 4), (0x4E4F534A, 0))
            doc = json.loads(data[20:20 + json_length])
            bin_length, bin_kind = struct.unpack_from("<II", data, 20 + json_length)
            self.assertEqual((bin_kind, bin_length), (0x004E4942, sum(v["byteLength"] for v in doc["bufferViews"])))
            self.assertEqual(doc["asset"]["version"], "2.0")
            self.assertEqual(set(doc["meshes"][0]["primitives"][0]["attributes"]), {"POSITION", "NORMAL", "COLOR_0"})
            docs.append(doc)
        self.assertAlmostEqual(docs[0]["accessors"][0]["max"][1], 1.80, places=2)  # metres
        self.assertAlmostEqual(docs[1]["accessors"][0]["max"][1], 1.60, places=2)  # what the person tuned, not the measurement


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.config = Config(self.folder.name)
        self.config.data.update(timezone="UTC")
        self.store = Store(self.config.store_path)
        self.store.add(body.entries("2026-05-10", {"height": 175, "waist": 82}, "tape measure", self.config.tz))

    def tearDown(self):
        self.folder.cleanup()

    def test_flags_say_measured_set_by_hand_or_estimated(self):
        figure3d.change(self.config, {"overrides": {"waist": 79, "weight": 70}})
        got = figure3d.figure(self.store, self.config)
        self.assertEqual((got["state"]["height"], got["state"]["waist"], got["state"]["weight"], got["state"]["chest"]),
                         ("measured", "manual", "manual", "estimated"))
        self.assertEqual((got["measured"]["waist"]["value"], got["measured"]["waist"]["day"], got["measured"]["waist"]["source"]),
                         (82, "2026-05-10", "tape measure"))
        self.assertEqual(got["base"], "neutral")

    def test_a_tweak_is_a_figure_preference_and_never_a_measurement(self):
        before = len(self.store.rows())
        figure3d.change(self.config, {"base": "female", "build": -0.3, "overrides": {"waist": 79, "weight": 70}})
        self.assertEqual(len(self.store.rows()), before)
        saved = json.loads(self.config.path.read_text())["figure"]
        self.assertEqual(saved, {"base": "female", "build": -0.3, "overrides": {"waist": 79.0, "weight": 70.0}})
        self.assertEqual(figure3d.figure(self.store, self.config)["measured"]["waist"]["value"], 82)
        figure3d.change(self.config, {"overrides": {}})  # «back to measurements»
        self.assertEqual(figure3d.figure(self.store, self.config)["state"]["waist"], "measured")

    def test_save_as_measurement_writes_only_tape_and_height(self):
        self.assertEqual(set(figure3d.SAVABLE), {"height", "neck", "chest", "waist", "hips", "shoulder_width", "upper_arm", "thigh",
                                                 "calf", "foot_length", "sleeve", "inseam"})
        rows = body.entries("2026-05-11", {"shoulder_width": 44, "waist": 80}, "set by hand on the figure", self.config.tz)
        self.assertEqual({(r["metric"], r["kind"]) for r in rows}, {("shoulder_width", "reported"), ("waist", "reported")})

    def test_bad_settings_are_refused(self):
        for bad in ({"base": "giant"}, {"build": 2}, {"build": True}, {"overrides": {"waist": 10}}, {"overrides": {"waist": "80"}},
                    {"overrides": {"nose": 3}}, {"overrides": [80]}):
            with self.assertRaises(ValueError, msg=bad):
                figure3d.change(self.config, bad)


class NumbersTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.config = Config(self.folder.name)
        self.config.data.update(timezone="UTC", profile={"name": "Test Person", "born": "1990-01-01"})
        self.store = Store(self.config.store_path)
        today = date(2026, 5, 10).isoformat()
        rows = body.entries(today, {"height": 175, "waist": 82}, "tape measure", self.config.tz)
        rows += [{"metric": "weight", "value": 74, "unit": "kg", "day": today, "source": "Scale", "via": "test"},
                 {"metric": "body_fat", "value": 19, "unit": "%", "day": today, "source": "Scale", "via": "test"},
                 {"metric": "resting_hr", "value": 55, "unit": "bpm", "day": today, "source": "Ring", "via": "test"},
                 {"metric": "steps", "value": 6000, "unit": "steps", "day": today, "source": "Ring", "via": "test"}]
        self.store.add(rows)
        self.now = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)

    def tearDown(self):
        self.folder.cleanup()

    def items(self):
        return about.numbers(self.store, self.config, now=self.now)

    def test_each_number_says_where_it_comes_from_and_how(self):
        by = {i["key"]: i for i in self.items()}
        self.assertEqual(by["tape.waist"]["kind"], "reported")
        self.assertEqual(by["body.weight"]["kind"], "measured")
        self.assertEqual(by["body.body_fat"]["kind"], "estimate")
        self.assertEqual(by["body.bmi"]["kind"], "calculated")
        self.assertAlmostEqual(by["body.bmi"]["value"], 24.2, places=1)
        self.assertEqual(by["live.heartbeats"]["value"], 55 * 720)
        self.assertEqual(by["live.heartbeats"]["kind"], "calculated")
        self.assertNotIn("live.breaths", by)  # no breathing rate, no made-up number
        for item in by.values():
            self.assertTrue(item.get("source"), item["key"])

    def test_the_share_card_leaves_medical_weight_and_measurements_out_by_default(self):
        items = self.items()
        shown = set(about.share_choice(items))
        self.assertIn("about.name", shown)
        self.assertIn("body.height", shown)
        self.assertIn("live.steps", shown)
        for key in ("body.weight", "body.bmi", "body.body_fat", "tape.waist"):
            self.assertNotIn(key, shown)
        self.assertFalse(any(i["medical"] and i["share"] for i in items))

    def test_the_person_chooses_and_a_count_needs_what_it_is_counted_from(self):
        items = self.items()
        shown = about.share_choice(items, {"body.weight": True, "about.name": False, "live.resting_hr": False})
        self.assertIn("body.weight", shown)
        self.assertNotIn("about.name", shown)
        self.assertNotIn("live.heartbeats", shown)
        self.assertNotIn("live.blood", shown)

    def test_the_figure_follows_the_newest_measurements(self):
        first = figure3d.figure(self.store, self.config)
        self.assertEqual((first["measured"]["waist"]["value"], first["measured"]["waist"]["source"]), (82, "tape measure"))
        self.assertNotIn("chest", first["measured"])
        self.store.add(body.entries("2026-05-11", {"waist": 95}, "tape measure", self.config.tz))
        self.assertEqual(figure3d.figure(self.store, self.config)["measured"]["waist"]["value"], 95)


class PhotoTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.config = Config(self.folder.name)
        self.photos = Path(self.folder.name) / "photos"
        self.photos.mkdir()

    def tearDown(self):
        self.folder.cleanup()

    def test_the_mac_check_says_why_not(self):
        mac = lambda m, v: photo3d.support(lambda: "Darwin", lambda: m, lambda: (v, "", ""))
        self.assertEqual(mac("arm64", "15.2")["ok"], True)
        self.assertEqual(mac("x86_64", "15.2")["reason"], "intel")
        self.assertEqual(mac("arm64", "11.7")["reason"], "old_macos")
        self.assertEqual(photo3d.support(lambda: "Linux")["reason"], "not_mac")

    def test_the_folder_needs_enough_photos(self):
        self.assertEqual(photo3d.check_folder(self.photos / "none")["reason"], "no_folder")
        for i in range(5):
            (self.photos / f"p{i}.jpg").write_bytes(b"x")
        (self.photos / "notes.txt").write_text("x")
        self.assertEqual(photo3d.check_folder(self.photos), {"ok": False, "reason": "too_few", "count": 5, "need": photo3d.MIN_PHOTOS})
        for i in range(5, 25):
            (self.photos / f"p{i}.HEIC").write_bytes(b"x")
        self.assertEqual(photo3d.check_folder(self.photos)["count"], 25)

    def test_the_tool_is_compiled_once_and_started_in_the_background(self):
        calls = []

        def run(command, **_):
            calls.append(command)
            Path(command[command.index("-o") + 1]).write_bytes(b"tool")
            return SimpleNamespace(returncode=0, stderr="")
        tool = photo3d.tool(self.config, compiler=["swiftc"], run=run)
        self.assertEqual(photo3d.tool(self.config, compiler=["swiftc"], run=run), tool)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][-1], str(photo3d.SWIFT))
        for i in range(30):
            (self.photos / f"p{i}.jpg").write_bytes(b"x")
        started = []
        popen = lambda command, **_: started.append(command) or SimpleNamespace(pid=4242)
        state = photo3d.start(self.config, self.photos, tool_path=tool, popen=popen, checked={"ok": True})
        self.assertEqual((state["state"], state["photos"]), ("running", 30))
        self.assertEqual(started[0][:2], [str(tool), str(self.photos)])
        self.assertTrue(started[0][2].endswith("model.usdz") and started[0][3].endswith("model.obj"))

    def test_an_unsupported_mac_keeps_the_figure_from_measurements(self):
        state = photo3d.start(self.config, self.photos, checked={"ok": False, "reason": "intel"}, popen=None)
        self.assertEqual(state["state"], "unsupported")
        self.assertEqual(photo3d.status(self.config)["show"], "measurements")
        with self.assertRaises(ValueError):
            photo3d.choose(self.config, "photos")

    def test_the_log_turns_into_progress_then_the_model_is_shown(self):
        out = photo3d.folder(self.config)
        photo3d.write_status(self.config, {"state": "running", "fraction": 0})
        (out / "capture.log").write_text(json.dumps({"event": "progress", "fraction": 0.42}) + "\n")
        self.assertEqual(photo3d.follow(self.config)["fraction"], 0.42)
        (out / "model.obj").write_text("v 0 0 0\nv 0.4 1.8 0\nv 0 0 0.2\nv 0.4 0 0.2\nf 1 2 3 4\n")
        with open(out / "capture.log", "a") as log:
            log.write(json.dumps({"event": "done"}) + "\n")
        state = photo3d.follow(self.config)
        self.assertEqual((state["state"], state["show"]), ("done", "photos"))
        model = photo3d.model(self.config)
        self.assertEqual(len(model["faces"]), 6)  # a quad becomes two triangles
        self.assertAlmostEqual(model["height"], 180, delta=0.1)  # metres to cm
        self.assertEqual(min(model["vertices"][1::3]), 0)
        photo3d.choose(self.config, "measurements")
        self.assertEqual(photo3d.status(self.config)["show"], "measurements")

    def test_a_large_model_is_thinned_for_the_page(self):
        path = Path(self.folder.name) / "big.obj"
        lines = [f"v {i} {i % 7} 0" for i in range(1, 102)] + [f"f {i} {i + 1} {i + 2}" for i in range(1, 100)]
        path.write_text("\n".join(lines))
        self.assertEqual(len(photo3d.read_obj(path, limit=10)["faces"]), 30)


if __name__ == "__main__":
    unittest.main()
