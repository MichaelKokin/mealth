"""The 3D figure from measurements, its GLB export, the share card's choices and the plumbing of the model from photos."""
import json
import struct
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import _path  # noqa: F401

from mealth import about, body, figure3d, photo3d
from mealth.config import Config
from mealth.store import Store


def bounds(mesh, axis):
    values = mesh["vertices"][axis::3]
    return min(values), max(values)


def width_at(mesh, y, band=1.5, part="trunk"):
    """The trunk's widest x near a height."""
    faces = next(p["faces"] for p in mesh["parts"] if p["name"] == part)
    ids = {i for f in range(faces[0], faces[1]) for i in mesh["faces"][f * 3:f * 3 + 3]}
    v = mesh["vertices"]
    xs = [abs(v[i * 3]) for i in ids if abs(v[i * 3 + 1] - y) < band]
    return max(xs)


class ShapeTests(unittest.TestCase):
    def test_each_girth_becomes_a_section_of_that_circumference(self):
        m = figure3d.resolve({"height": 178, "chest": 101, "waist": 84, "hips": 99}, "male")
        s = figure3d.sections(m)
        for key in ("chest", "waist", "hips"):
            a, b = s[key]
            self.assertAlmostEqual(figure3d.perimeter(a, b), m[key], delta=0.05)

    def test_height_sets_the_figure_and_the_feet_stand_on_the_floor(self):
        for height in (150, 178, 201):
            mesh = figure3d.build(figure3d.resolve({"height": height}))
            low, high = bounds(mesh, 1)
            self.assertAlmostEqual(low, 0, delta=0.6)
            self.assertAlmostEqual(high, height, delta=height * 0.02)

    def test_a_wider_waist_makes_a_wider_waist_and_nothing_else_changes_height(self):
        thin = figure3d.resolve({"height": 178, "waist": 76}, "male")
        wide = figure3d.resolve({"height": 178, "waist": 110}, "male")
        y = figure3d.sections(thin)["y"]["waist"]
        self.assertGreater(width_at(figure3d.build(wide), y), width_at(figure3d.build(thin), y) + 3)

    def test_missing_numbers_fall_back_to_the_base_and_weight_widens_them(self):
        light = figure3d.resolve({"height": 178, "weight": 62})
        heavy = figure3d.resolve({"height": 178, "weight": 105})
        self.assertGreater(heavy["waist"], light["waist"])
        self.assertEqual(light["_given"], ["height", "weight"])
        self.assertEqual(figure3d.resolve({})["height"], figure3d.DEFAULTS["neutral"]["height"])
        male, female = figure3d.resolve({}, "male"), figure3d.resolve({}, "female")
        self.assertGreater(figure3d.sections(male)["shoulder"] / male["hips"], figure3d.sections(female)["shoulder"] / female["hips"])
        self.assertEqual(figure3d.resolve({}, "robot")["_base"], "neutral")

    def test_body_fat_rounds_the_belly(self):
        lean = figure3d.sections(figure3d.resolve({"waist": 88, "body_fat": 12}))
        soft = figure3d.sections(figure3d.resolve({"waist": 88, "body_fat": 32}))
        self.assertGreater(soft["waist"][1], lean["waist"][1])

    def test_every_measurement_has_a_point_and_rings_sit_at_their_heights(self):
        m = figure3d.resolve({"height": 178})
        marks = figure3d.marks(m)
        for key in ("height", "chest", "waist", "hips", "neck", "upper_arm", "thigh", "calf", "foot_length", "sleeve", "inseam"):
            self.assertIn(key, marks["points"])
        y = figure3d.sections(m)["y"]
        self.assertTrue(all(abs(p[1] - y["waist"]) < 0.01 for p in marks["rings"]["waist"]))
        self.assertGreater(marks["points"]["chest"][1], marks["points"]["waist"][1])
        self.assertGreater(marks["points"]["waist"][1], marks["points"]["hips"][1])
        self.assertLess(marks["points"]["foot_length"][1], 2)

    def test_the_mesh_is_closed_triangles_and_the_organs_are_inside_the_body(self):
        built = figure3d.build(figure3d.resolve({"height": 170}), organs=True)
        count = len(built["vertices"]) // 3
        self.assertEqual(len(built["faces"]) % 3, 0)
        self.assertTrue(all(0 <= i < count for i in built["faces"]))
        self.assertEqual([p["key"] for p in built["organs"]["labels"]], list(figure3d.ORGANS))
        for label in built["organs"]["labels"]:
            self.assertTrue(0 < label["at"][1] < 170)


class ExportTests(unittest.TestCase):
    def test_the_glb_is_a_valid_gltf_binary_in_metres(self):
        built = figure3d.build(figure3d.resolve({"height": 180}))
        data = figure3d.glb(built)
        magic, version, total = struct.unpack_from("<III", data, 0)
        self.assertEqual((magic, version, total), (0x46546C67, 2, len(data)))
        doc = figure3d.read_glb(data)
        self.assertEqual(doc["asset"]["version"], "2.0")
        self.assertEqual(doc["accessors"][0]["count"], len(built["vertices"]) // 3)
        self.assertEqual(doc["accessors"][1]["count"], len(built["faces"]))
        self.assertAlmostEqual(doc["accessors"][0]["max"][1], 1.8, delta=0.04)
        json_length = struct.unpack_from("<I", data, 12)[0]
        bin_length, bin_kind = struct.unpack_from("<II", data, 20 + json_length)
        self.assertEqual(bin_kind, 0x004E4942)
        self.assertEqual(bin_length, sum(v["byteLength"] for v in doc["bufferViews"]))
        self.assertEqual(json_length % 4, 0)
        with self.assertRaises(ValueError):
            figure3d.read_glb(b"glTF" + data[4:-1])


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
        self.assertEqual(first["values"]["waist"]["value"], 82)
        self.assertEqual(first["values"]["waist"]["source"], "tape measure")
        self.assertIsNone(first["values"]["chest"])
        self.store.add(body.entries("2026-05-11", {"waist": 95}, "tape measure", self.config.tz))
        second = figure3d.figure(self.store, self.config)
        self.assertEqual(second["values"]["waist"]["value"], 95)
        self.assertGreater(second["resolved"]["waist"], first["resolved"]["waist"])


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
