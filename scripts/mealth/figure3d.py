"""The figure on «About me» as a 3D body, built here from the person's numbers: height, weight, body fat and tape
measurements. No scan, no photo, no third-party mesh: every vertex comes from the arithmetic below.

    base      → male, female or neutral: only the proportions a missing number falls back to
    sections  → the trunk, the legs, the arms and the head as stacks of ellipses at the heights most adult bodies
                have them (a share of height), each girth turned into an ellipse of that circumference
    mesh      → triangles in centimetres, feet on the floor (y = 0), facing +z
    points    → where each measurement sits on the body, with its value, day, source and kind
    rings     → the tapes around the body; lines for sleeve, inseam, foot length and height
    organs    → a plain schematic inside (ellipsoids placed by the same proportions), for «Inside»
    glb       → the mesh as a binary glTF 2.0 file, in metres

A number that is missing falls back to an average adult of the chosen base, scaled to the height, and to the weight
when the weight is known, so the figure is always whole. It is a shape to hang the numbers on, not a likeness.
"""
from __future__ import annotations

import json
import math
import struct

from . import metrics

BASES = ("neutral", "male", "female")
# cm, for a body of the base's height; girths are circumferences
DEFAULTS = {
    "male": {"height": 176, "neck": 39, "chest": 100, "waist": 87, "hips": 100, "upper_arm": 32, "thigh": 56, "calf": 38,
             "foot_length": 26.5, "sleeve": 62, "inseam": 80, "head": 57, "weight": 76},
    "female": {"height": 163, "neck": 33, "chest": 92, "waist": 76, "hips": 100, "upper_arm": 29, "thigh": 57, "calf": 36,
               "foot_length": 24, "sleeve": 56, "inseam": 75, "head": 55, "weight": 62},
}
DEFAULTS["neutral"] = {key: round((DEFAULTS["male"][key] + DEFAULTS["female"][key]) / 2, 1) for key in DEFAULTS["male"]}
GIRTHS = ("neck", "chest", "waist", "hips", "upper_arm", "thigh", "calf", "head")
LENGTHS = ("foot_length", "sleeve", "inseam")
SHAPE_KEYS = ("height", "weight", "body_fat") + GIRTHS[:-1] + LENGTHS
DEPTH = {"chest": 0.70, "waist": 0.74, "hips": 0.74}  # depth / width of the trunk's ellipse
SHOULDER = {"male": 1.22, "female": 1.10, "neutral": 1.16}  # shoulder half-width / chest half-width
SEGMENTS = 24
ORGANS = ("brain", "lungs", "heart", "liver", "stomach", "kidneys", "intestines", "bladder")


def ellipse_half(girth: float, ratio: float) -> tuple:
    """Half-width and half-depth of an ellipse with this circumference (Ramanujan) and depth/width ratio."""
    a = girth / (math.pi * (1 + ratio))
    for _ in range(4):  # a few corrections so the perimeter matches closely
        b = a * ratio
        h = ((a - b) / (a + b)) ** 2
        perimeter = math.pi * (a + b) * (1 + 3 * h / (10 + math.sqrt(4 - 3 * h)))
        a *= girth / perimeter
    return a, a * ratio


def perimeter(a: float, b: float) -> float:
    h = ((a - b) / (a + b)) ** 2
    return math.pi * (a + b) * (1 + 3 * h / (10 + math.sqrt(4 - 3 * h)))


def resolve(given: dict, base: str = "neutral") -> dict:
    """Every number the shape needs: the given ones, the rest from the base scaled to height and weight.
    Returns {key: value} and, under "_given", the keys that were measured."""
    base = base if base in BASES else "neutral"
    d = DEFAULTS[base]
    ok = {key: float(value) for key, value in (given or {}).items() if isinstance(value, (int, float)) and value > 0}
    height = ok.get("height", d["height"])
    tall = height / d["height"]
    girth_scale = math.sqrt(tall)
    if "weight" in ok:  # the same height at a heavier weight is wider: girths go with √(weight / expected weight)
        expected = d["weight"] * tall ** 2
        girth_scale *= math.sqrt(ok["weight"] / expected) ** 0.9
    out = {"height": height}
    for key in GIRTHS:
        out[key] = ok.get(key, d[key] * girth_scale if key != "head" else d[key])
    for key in LENGTHS:
        out[key] = ok.get(key, d[key] * tall)
    out["weight"] = ok.get("weight", d["weight"] * tall ** 2)
    fat = ok.get("body_fat", 22.0 if base != "female" else 30.0)
    out["body_fat"] = fat
    out["_given"] = sorted(key for key in ok if key in SHAPE_KEYS)
    out["_base"] = base
    return out


def _ring(cx, y, cz, a, b, n=SEGMENTS):
    return [(cx + a * math.cos(2 * math.pi * i / n), y, cz + b * math.sin(2 * math.pi * i / n)) for i in range(n)]


class Builder:
    def __init__(self):
        self.vertices, self.faces, self.parts = [], [], []

    def tube(self, name, rings, cap_start=True, cap_end=True):
        start_face = len(self.faces)
        first = len(self.vertices)
        n = len(rings[0])
        for ring in rings:
            self.vertices.extend(ring)
        for r in range(len(rings) - 1):
            for i in range(n):
                a, b = first + r * n + i, first + r * n + (i + 1) % n
                c, d = a + n, b + n
                self.faces.append((a, c, b))
                self.faces.append((b, c, d))
        for ring_index, cap, flip in ((0, cap_start, True), (len(rings) - 1, cap_end, False)):
            if not cap:
                continue
            ring = rings[ring_index]
            centre = len(self.vertices)
            self.vertices.append(tuple(sum(p[k] for p in ring) / n for k in range(3)))
            base = first + ring_index * n
            for i in range(n):
                a, b = base + i, base + (i + 1) % n
                self.faces.append((centre, b, a) if flip else (centre, a, b))
        self.parts.append({"name": name, "faces": [start_face, len(self.faces)]})

    def ellipsoid(self, name, centre, radii, n=SEGMENTS, rows=12):
        cx, cy, cz = centre
        rx, ry, rz = radii
        rings = []
        for r in range(1, rows):
            phi = math.pi * r / rows
            rings.append(_ring(cx, cy + ry * math.cos(phi), cz, rx * math.sin(phi), rz * math.sin(phi), n))
        start_face = len(self.faces)
        top, bottom = len(self.vertices), len(self.vertices) + 1
        self.vertices.extend([(cx, cy + ry, cz), (cx, cy - ry, cz)])
        first = len(self.vertices)
        for ring in rings:
            self.vertices.extend(ring)
        for r in range(len(rings) - 1):
            for i in range(n):
                a, b = first + r * n + i, first + r * n + (i + 1) % n
                self.faces.append((a, a + n, b))
                self.faces.append((b, a + n, b + n))
        last = first + (len(rings) - 1) * n
        for i in range(n):
            self.faces.append((top, first + i, first + (i + 1) % n))
            self.faces.append((bottom, last + (i + 1) % n, last + i))
        self.parts.append({"name": name, "faces": [start_face, len(self.faces)]})


def sections(m: dict) -> dict:
    """The body's sections in cm: trunk rings, leg and arm rings, the head, and the anchors the points use."""
    H = m["height"]
    base = m.get("_base", "neutral")
    fat = m["body_fat"]
    belly = min(0.22, max(0.0, (fat - 15) / 100 * 1.1))
    chest_a, chest_b = ellipse_half(m["chest"], DEPTH["chest"])
    waist_a, waist_b = ellipse_half(m["waist"], DEPTH["waist"] + belly)
    hips_a, hips_b = ellipse_half(m["hips"], DEPTH["hips"])
    neck_r = m["neck"] / (2 * math.pi)
    shoulder = chest_a * SHOULDER[base]
    crotch = min(max(m["inseam"], 0.38 * H), 0.52 * H)
    y = {"crotch": crotch, "hips": crotch + 0.04 * H, "belly": crotch + 0.085 * H, "waist": 0.615 * H, "underbust": 0.685 * H,
         "chest": 0.725 * H, "armpit": 0.755 * H, "shoulder": 0.805 * H, "shoulder_top": 0.822 * H, "neck": 0.845 * H,
         "neck_top": 0.868 * H, "head": 0.932 * H}
    y["waist"] = max(y["waist"], y["belly"] + 0.02 * H)
    mid = lambda p, q, t: p + (q - p) * t
    trunk = [
        (y["crotch"], hips_a * 0.82, hips_b * 0.86, -0.3),
        (y["hips"], hips_a, hips_b, -0.6),
        (y["belly"], mid(hips_a, waist_a, 0.55), mid(hips_b, waist_b, 0.7), 0.4),
        (y["waist"], waist_a, waist_b, 0.3),
        (y["underbust"], mid(waist_a, chest_a, 0.75), mid(waist_b, chest_b, 0.7), 0.4),
        (y["chest"], chest_a, chest_b, 0.8 if base != "female" else 1.4),
        (y["armpit"], chest_a * 1.02, chest_b * 0.94, 0.4),
        (y["shoulder"], shoulder, chest_b * 0.62, 0.0),
        (y["shoulder_top"], neck_r * 1.9 + (shoulder - neck_r * 1.9) * 0.35, chest_b * 0.5, -0.4),
        (y["neck"], neck_r, neck_r * 1.02, 0.2),
        (y["neck_top"], neck_r * 0.98, neck_r, 0.4),
    ]
    thigh_r = m["thigh"] / (2 * math.pi)
    calf_r = m["calf"] / (2 * math.pi)
    leg_x = max(thigh_r * 0.98, hips_a - thigh_r * 1.02)
    legs = [  # y, radius x, radius z, x offset towards the middle
        (crotch + 0.02 * H, thigh_r * 1.04, thigh_r * 1.0, 0),
        (crotch - 0.035 * H, thigh_r, thigh_r * 0.98, 0.3),
        (0.285 * H, thigh_r * 0.62, thigh_r * 0.64, 1.6),
        (0.205 * H, calf_r, calf_r * 1.02, 1.9),
        (0.095 * H, calf_r * 0.58, calf_r * 0.6, 2.2),
        (0.05 * H, calf_r * 0.5, calf_r * 0.55, 2.3),
    ]
    arm_r = m["upper_arm"] / (2 * math.pi)
    sleeve = m["sleeve"]
    shoulder_x = shoulder - arm_r * 0.55
    arms = [  # along the sleeve: share, radius, sideways drift
        (0.0, arm_r * 1.12, 0.0), (0.22, arm_r, 0.8), (0.46, arm_r * 0.78, 1.6), (0.62, arm_r * 0.86, 2.1),
        (0.98, arm_r * 0.52, 3.2), (1.0, arm_r * 0.5, 3.3),
    ]
    head_r = m["head"] / (2 * math.pi)
    return {"H": H, "y": y, "trunk": trunk, "legs": legs, "leg_x": leg_x, "arms": arms, "arm_x": shoulder_x, "sleeve": sleeve,
            "shoulder": shoulder, "chest": (chest_a, chest_b), "waist": (waist_a, waist_b), "hips": (hips_a, hips_b),
            "neck_r": neck_r, "thigh_r": thigh_r, "calf_r": calf_r, "arm_r": arm_r, "head": (head_r * 0.92, 0.066 * H, head_r * 1.1),
            "foot": m["foot_length"], "crotch": crotch}


def _arm_point(s, side, share):
    """The centre of the arm at a share of the sleeve, hanging down and a little away from the body."""
    top = s["y"]["shoulder"] - s["arm_r"] * 0.4
    drift = next(d for t, _, d in reversed(s["arms"]) if t <= share + 1e-9) if share < 1 else s["arms"][-1][2]
    return (side * (s["arm_x"] + drift + share * 2.0), top - share * s["sleeve"] * 0.97, -0.5)


def build(m: dict, organs: bool = False) -> dict:
    s = sections(m)
    b = Builder()
    b.tube("trunk", [_ring(0, yy, dz, a, bb) for yy, a, bb, dz in s["trunk"]])
    for side, name in ((1, "leg_left"), (-1, "leg_right")):
        rings = [_ring(side * max(s["leg_x"] - inward * 0.6, rx * 0.6), yy, 0, rx, rz) for yy, rx, rz, inward in s["legs"]]
        b.tube(name, rings)
        foot = s["foot"]
        ankle_x = side * max(s["leg_x"] - s["legs"][-1][3] * 0.6, 3)
        b.ellipsoid(name.replace("leg", "foot"), (ankle_x * 1.04, 3.4, foot * 0.28), (s["calf_r"] * 0.62, 3.4, foot * 0.5), 16, 8)
    for side, name in ((1, "arm_left"), (-1, "arm_right")):
        rings = []
        for share, r, _ in s["arms"]:
            cx, cy, cz = _arm_point(s, side, share)
            rings.append(_ring(cx, cy, cz, r, r * 0.96, 16))
        b.tube(name, rings)
        wx, wy, wz = _arm_point(s, side, 1.0)
        hand = 0.105 * s["H"]
        b.ellipsoid(name.replace("arm", "hand"), (wx + side * 0.4, wy - hand * 0.48, wz + 0.4), (s["arm_r"] * 0.55, hand * 0.5, s["arm_r"] * 0.3), 14, 8)
    hx, hy, hz = s["head"]
    b.ellipsoid("head", (0, s["y"]["head"], 0.6), (hx, hy, hz))
    body_faces = len(b.faces)
    out = {"vertices": [round(v, 2) for p in b.vertices for v in p], "faces": [i for f in b.faces for i in f],
           "parts": b.parts, "body_faces": body_faces, "height": s["H"]}
    if organs:
        out["organs"] = organ_mesh(s)
    return out


def organ_mesh(s: dict) -> dict:
    """A plain schematic of the main organs, placed by the body's own proportions. Not anatomy: positions and sizes
    an atlas would give for an average adult, for orientation only."""
    H = s["H"]
    y = s["y"]
    ca, cb = s["chest"]
    wa, wb = s["waist"]
    b = Builder()
    hx, hy, hz = s["head"]
    places = {
        "brain": [((0, y["head"] + hy * 0.25, 0.4), (hx * 0.8, hy * 0.55, hz * 0.8))],
        "lungs": [((side * ca * 0.42, y["chest"] + 0.01 * H, -0.5), (ca * 0.36, 0.075 * H, cb * 0.62)) for side in (1, -1)],
        "heart": [((ca * 0.16, y["chest"] - 0.012 * H, cb * 0.3), (ca * 0.24, 0.035 * H, cb * 0.3))],
        "liver": [((-wa * 0.28, y["underbust"] - 0.02 * H, 0.5), (wa * 0.52, 0.03 * H, wb * 0.55))],
        "stomach": [((wa * 0.32, y["underbust"] - 0.03 * H, wb * 0.25), (wa * 0.3, 0.027 * H, wb * 0.35))],
        "kidneys": [((side * wa * 0.38, y["waist"] + 0.005 * H, -wb * 0.5), (wa * 0.13, 0.03 * H, wb * 0.2)) for side in (1, -1)],
        "intestines": [((0, y["belly"] + 0.01 * H, wb * 0.15), (wa * 0.62, 0.045 * H, wb * 0.55))],
        "bladder": [((0, y["hips"] - 0.012 * H, s["hips"][1] * 0.35), (s["hips"][0] * 0.2, 0.017 * H, s["hips"][1] * 0.25))],
    }
    labels = []
    for key in ORGANS:
        for centre, radii in places[key]:
            b.ellipsoid(key, centre, radii, 16, 9)
        centre = places[key][0][0]
        labels.append({"key": key, "at": [round(v, 2) for v in centre], "side": 1 if centre[0] >= 0 else -1})
    return {"vertices": [round(v, 2) for p in b.vertices for v in p], "faces": [i for f in b.faces for i in f],
            "parts": b.parts, "labels": labels}


def marks(m: dict) -> dict:
    """Points, rings and lines where each measurement sits on the body (cm, the same space as the mesh)."""
    s = sections(m)
    y = s["y"]
    H = s["H"]
    rnd = lambda pts: [[round(v, 2) for v in p] for p in pts]
    rings, points, lines = {}, {}, {}
    for key, (a, bb), yy, side in (("chest", s["chest"], y["chest"], -1), ("waist", s["waist"], y["waist"], 1),
                                    ("hips", s["hips"], y["hips"], -1)):
        dz = next(d for yv, _, _, d in s["trunk"] if yv == yy)
        rings[key] = rnd(_ring(0, yy, dz, a * 1.015, bb * 1.015, 32))
        points[key] = [side * a * 1.02, yy, dz]
    rings["neck"] = rnd(_ring(0, y["neck"], 0.2, s["neck_r"] * 1.03, s["neck_r"] * 1.05, 24))
    points["neck"] = [s["neck_r"], y["neck"], 0.2]
    ax, ay, az = _arm_point(s, 1, 0.22)
    rings["upper_arm"] = rnd(_ring(ax, ay, az, s["arm_r"] * 1.04, s["arm_r"] * 1.0, 20))
    points["upper_arm"] = [ax + s["arm_r"], ay, az]
    leg_x = s["leg_x"]
    thigh_y = s["crotch"] - 0.035 * H
    rings["thigh"] = rnd(_ring(-(leg_x - 0.18), thigh_y, 0, s["thigh_r"] * 1.04, s["thigh_r"] * 1.02, 24))
    points["thigh"] = [-(leg_x - 0.18) - s["thigh_r"], thigh_y, 0]
    calf_y = 0.205 * H
    rings["calf"] = rnd(_ring(leg_x - 1.14, calf_y, 0, s["calf_r"] * 1.05, s["calf_r"] * 1.07, 20))
    points["calf"] = [leg_x - 1.14 + s["calf_r"], calf_y, 0]
    top = _arm_point(s, -1, 0.0)
    wrist = _arm_point(s, -1, 1.0)
    lines["sleeve"] = rnd([(top[0], top[1] + s["arm_r"] * 0.8, top[2] + s["arm_r"] * 1.05),
                           (wrist[0], wrist[1], wrist[2] + s["arm_r"] * 0.6)])
    points["sleeve"] = [(lines["sleeve"][0][k] + lines["sleeve"][1][k]) / 2 for k in range(3)]
    lines["inseam"] = rnd([(0.6, s["crotch"], 1), (leg_x - 0.8 - s["calf_r"] * 0.5, 0.5, 1)])
    points["inseam"] = [lines["inseam"][1][0] * 0.55, s["crotch"] * 0.5, 1]
    foot = s["foot"]
    fx = leg_x - 1.38
    lines["foot_length"] = rnd([(fx + 5, 0.3, -foot * 0.22), (fx + 5, 0.3, foot * 0.75)])
    points["foot_length"] = [fx + 5, 0.3, foot * 0.3]
    lines["height"] = rnd([(-s["shoulder"] - 12, 0, 0), (-s["shoulder"] - 12, H, 0)])
    points["height"] = [0, H, 0.6]
    return {"rings": rings, "lines": lines, "points": {k: [round(v, 2) for v in p] for k, p in points.items()}}


def latest(store, config) -> dict:
    """The newest value of each number the shape uses: {metric: row}."""
    if store is None:
        return {}
    out = {}
    for row in store.latest(config.prefer, config.highest):
        if row["metric"] in SHAPE_KEYS:
            out[row["metric"]] = row
    return out


def figure(store, config, base: str | None = None) -> dict:
    """What the page draws: the mesh, the schematic inside, the marks and each measured value with its source."""
    rows = latest(store, config)
    base = base or (config.data.get("figure") or {}).get("base") or "neutral"
    m = resolve({key: row["value"] for key, row in rows.items()}, base)
    built = build(m, organs=True)
    mk = marks(m)
    values = {}
    for key in mk["points"]:
        row = rows.get(key)
        values[key] = {"value": row["value"], "unit": row["unit"], "day": row["day"], "source": row["source"],
                       "kind": row.get("kind", "measured")} if row else None
    return {"base": m["_base"], "given": m["_given"], "resolved": {k: round(v, 1) for k, v in m.items() if not k.startswith("_")},
            "mesh": {k: built[k] for k in ("vertices", "faces", "parts", "body_faces", "height")}, "organs": built["organs"],
            "marks": mk, "values": values}


# ---------- export ----------

def glb(mesh: dict, name: str = "MEALTH figure") -> bytes:
    """A binary glTF 2.0 file: one mesh, positions in metres (y up, facing +z), indices as 32-bit integers."""
    v = mesh["vertices"]
    positions = [v[i] / 100.0 for i in range(len(v))]
    count = len(positions) // 3
    xs, ys, zs = positions[0::3], positions[1::3], positions[2::3]
    pos_bytes = struct.pack(f"<{len(positions)}f", *positions)
    idx_bytes = struct.pack(f"<{len(mesh['faces'])}I", *mesh["faces"])
    pad = lambda data, fill=b"\0": data + fill * ((4 - len(data) % 4) % 4)
    pos_bytes, idx_bytes = pad(pos_bytes), pad(idx_bytes)
    doc = {
        "asset": {"version": "2.0", "generator": "MEALTH (figure from measurements, not a scan)"},
        "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": name}],
        "materials": [{"name": "skin", "pbrMetallicRoughness": {"baseColorFactor": [0.62, 0.7, 0.95, 1], "metallicFactor": 0, "roughnessFactor": 0.6}}],
        "meshes": [{"name": name, "primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}]}],
        "buffers": [{"byteLength": len(pos_bytes) + len(idx_bytes)}],
        "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(pos_bytes), "target": 34962},
                        {"buffer": 0, "byteOffset": len(pos_bytes), "byteLength": len(idx_bytes), "target": 34963}],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": count, "type": "VEC3",
                       "min": [min(xs), min(ys), min(zs)], "max": [max(xs), max(ys), max(zs)]},
                      {"bufferView": 1, "componentType": 5125, "count": len(mesh["faces"]), "type": "SCALAR"}],
    }
    text = pad(json.dumps(doc, separators=(",", ":")).encode("utf-8"), b" ")
    binary = pos_bytes + idx_bytes
    total = 12 + 8 + len(text) + 8 + len(binary)
    return (struct.pack("<III", 0x46546C67, 2, total) + struct.pack("<II", len(text), 0x4E4F534A) + text
            + struct.pack("<II", len(binary), 0x004E4942) + binary)


def read_glb(data: bytes) -> dict:
    """The JSON part of a GLB, and the vertex count, for checks."""
    magic, version, total = struct.unpack_from("<III", data, 0)
    if magic != 0x46546C67 or version != 2 or total != len(data):
        raise ValueError("not a GLB")
    length, kind = struct.unpack_from("<II", data, 12)
    if kind != 0x4E4F534A:
        raise ValueError("no JSON chunk")
    return json.loads(data[20:20 + length].decode("utf-8"))


UNITS = {key: metrics.unit_of(key) or "cm" for key in SHAPE_KEYS}
