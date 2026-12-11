// MEALTH page, part 4 of 6: the 3D figure on «About me». The body is built here, in the page, from the person's numbers:
// smooth lofted sections for the trunk, head, arms, hands, legs and feet, with soft normals, drawn with WebGL (a plain canvas
// when WebGL is missing). No library, no scan, no third-party mesh. Numbers the person never measured are estimated from
// height, weight and body fat, so the figure always looks plausible; the person can tune every number and see it live.
"use strict";

const Body3D = (() => {
  const KEYS = ["height", "weight", "body_fat", "neck", "chest", "waist", "hips", "shoulder_width", "upper_arm", "thigh", "calf",
    "foot_length", "sleeve", "inseam"];
  const GIRTHS = ["neck", "chest", "waist", "hips", "upper_arm", "thigh", "calf"];
  const LENGTHS = ["foot_length", "sleeve", "inseam"];
  const MALE = { height: 176, weight: 76, body_fat: 20, neck: 39, chest: 100, waist: 87, hips: 100, shoulder_width: 40, upper_arm: 32,
    thigh: 56, calf: 38, foot_length: 26.5, sleeve: 62, inseam: 80, head: 57 };
  const FEMALE = { height: 163, weight: 62, body_fat: 28, neck: 33, chest: 92, waist: 76, hips: 100, shoulder_width: 36, upper_arm: 29,
    thigh: 57, calf: 36, foot_length: 24, sleeve: 56, inseam: 75, head: 55 };
  const DEFAULTS = { male: MALE, female: FEMALE, neutral: {} };
  for (const key of Object.keys(MALE)) DEFAULTS.neutral[key] = (MALE[key] + FEMALE[key]) / 2;
  // How much each girth follows body fat, per percentage point away from the base's usual fat.
  const FAT = { neck: 0.002, chest: 0.004, waist: 0.012, hips: 0.006, upper_arm: 0.005, thigh: 0.006, calf: 0.002 };
  // Slider limits for the tuning panel and for any number the shape accepts.
  const RANGES = { height: [130, 215], weight: [35, 180], body_fat: [4, 55], neck: [25, 60], chest: [65, 150], waist: [50, 160],
    hips: [65, 160], shoulder_width: [28, 54], upper_arm: [18, 55], thigh: [35, 85], calf: [24, 55], foot_length: [19, 33],
    sleeve: [44, 80], inseam: [55, 100], build: [-1, 1] };

  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const lerp = (a, b, t) => a + (b - a) * t;
  const known = (v) => typeof v === "number" && Number.isFinite(v) && v > 0;

  // ——— Numbers: what the person gave, the rest estimated, and which is which ———
  // given: {key: value} measured or set by hand. Returns {values, estimated: [keys]}.
  function estimate(given, base = "neutral", build = 0) {
    const d = DEFAULTS[base] || DEFAULTS.neutral;
    const ok = {};
    for (const key of KEYS) if (given && known(given[key])) ok[key] = clamp(given[key], ...RANGES[key]);
    const H = ok.height || d.height, tall = H / d.height;
    const expected = d.weight * tall * tall;
    const W = ok.weight || expected, heavy = W / expected;
    const F = ok.body_fat || clamp(d.body_fat + (heavy - 1) * 30, 8, 45);
    const plain = (key) => d[key] * Math.sqrt(tall) * heavy ** 0.45 * (1 + FAT[key] * (F - d.body_fat));
    // The girths the person did give say how their build differs from the average: the others follow part of the way.
    const ratios = GIRTHS.filter((key) => ok[key]).map((key) => ok[key] / plain(key));
    const own = ratios.length ? Math.exp(ratios.reduce((s, r) => s + Math.log(r), 0) / ratios.length) ** 0.7 : 1;
    const values = { height: H, weight: W, body_fat: F }, estimated = [];
    for (const key of GIRTHS) {
      if (ok[key]) { values[key] = ok[key]; continue; }
      const limb = ["neck", "upper_arm", "thigh", "calf"].includes(key) ? 1 + 0.06 * build : 1;
      values[key] = plain(key) * own * limb;
      estimated.push(key);
    }
    for (const key of LENGTHS) {
      values[key] = ok[key] || d[key] * tall;
      if (!ok[key]) estimated.push(key);
    }
    values.shoulder_width = ok.shoulder_width || d.shoulder_width * tall * heavy ** 0.12 * (1 + 0.07 * build);
    if (!ok.shoulder_width) estimated.push("shoulder_width");
    for (const key of ["height", "weight", "body_fat"]) if (!ok[key]) estimated.push(key);
    values.head = d.head * tall ** 0.3;
    return { values, estimated };
  }

  // Each number's state: measured (with its row), set by hand, or estimated from the others.
  function resolve(measured = {}, overrides = {}, base = "neutral", build = 0) {
    const given = {};
    for (const key of KEYS) {
      if (known(overrides[key])) given[key] = overrides[key];
      else if (measured[key] && known(measured[key].value)) given[key] = measured[key].value;
    }
    const { values } = estimate(given, base, build);
    const state = {};
    for (const key of KEYS) state[key] = known(overrides[key]) ? "manual" : measured[key] && known(measured[key].value) ? "measured" : "estimated";
    return { values, state, base, build };
  }

  // ——— Small maths: monotone curves through keys, a Catmull-Rom path, vectors ———
  function curve(keys) {  // keys [[x, y], …] with x rising; a smooth curve that never overshoots (Fritsch–Carlson)
    const n = keys.length, xs = keys.map((k) => k[0]), ys = keys.map((k) => k[1]);
    const dx = [], m = [];
    for (let i = 0; i < n - 1; i++) { dx.push(xs[i + 1] - xs[i]); m.push((ys[i + 1] - ys[i]) / dx[i]); }
    const t = [m[0]];
    for (let i = 1; i < n - 1; i++) t.push(m[i - 1] * m[i] <= 0 ? 0 : (3 * (dx[i - 1] + dx[i])) / ((2 * dx[i] + dx[i - 1]) / m[i - 1] + (dx[i] + 2 * dx[i - 1]) / m[i]));
    t.push(m[n - 2]);
    return (x) => {
      if (x <= xs[0]) return ys[0];
      if (x >= xs[n - 1]) return ys[n - 1];
      let i = 0;
      while (x > xs[i + 1]) i++;
      const h = dx[i], s = (x - xs[i]) / h, s2 = s * s, s3 = s2 * s;
      return (2 * s3 - 3 * s2 + 1) * ys[i] + (s3 - 2 * s2 + s) * h * t[i] + (-2 * s3 + 3 * s2) * ys[i + 1] + (s3 - s2) * h * t[i + 1];
    };
  }
  const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const mul = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const unit = (a) => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };

  // A path through points (Catmull-Rom), sampled finely and measured, so a limb can be walked by distance.
  function path(points, steps = 24) {
    const pts = [points[0], ...points, points[points.length - 1]];
    const out = [];
    for (let i = 1; i < pts.length - 2; i++) {
      for (let s = 0; s < steps; s++) {
        const t = s / steps, t2 = t * t, t3 = t2 * t;
        const p = [0, 1, 2].map((k) => 0.5 * (2 * pts[i][k] + (-pts[i - 1][k] + pts[i + 1][k]) * t
          + (2 * pts[i - 1][k] - 5 * pts[i][k] + 4 * pts[i + 1][k] - pts[i + 2][k]) * t2 + (-pts[i - 1][k] + 3 * pts[i][k] - 3 * pts[i + 1][k] + pts[i + 2][k]) * t3));
        out.push(p);
      }
    }
    out.push(points[points.length - 1]);
    const length = [0];
    for (let i = 1; i < out.length; i++) length.push(length[i - 1] + Math.hypot(...sub(out[i], out[i - 1])));
    const at = (d) => {
      d = clamp(d, 0, length[length.length - 1]);
      let i = 1;
      while (i < length.length - 1 && length[i] < d) i++;
      const t = (d - length[i - 1]) / ((length[i] - length[i - 1]) || 1);
      return { p: add(out[i - 1], mul(sub(out[i], out[i - 1]), t)), t: unit(sub(out[i], out[i - 1])) };
    };
    return { at, total: length[length.length - 1] };
  }

  // ——— The body's plan: landmark heights, section curves and limb paths, all in cm (y up, facing +z) ———
  const SEG = { trunk: 72, head: 56, arm: 32, leg: 40, foot: 28 };
  const N_TRUNK = 2.5;  // superellipse exponent of the trunk: a little squarer than an ellipse

  function sectionPoint(a, zf, zb, n, dz, theta) {
    const c = Math.cos(theta), s = Math.sin(theta), e = 2 / n;
    return [a * Math.sign(c) * Math.abs(c) ** e, dz + (s >= 0 ? zf : zb) * Math.sign(s) * Math.abs(s) ** e];
  }
  function unitPerimeter(zf, zb, n, bump = 0) {
    let length = 0, last = null;
    for (let k = 0; k <= 96; k++) {
      const th = (k / 96) * Math.PI * 2;
      const [x, z0] = sectionPoint(1, zf, zb, n, 0, th);
      const z = z0 + (Math.sin(th) > 0 ? bump * Math.exp(-(((Math.abs(x) - 0.45) / 0.28) ** 2)) : 0);
      if (last) length += Math.hypot(x - last[0], z - last[1]);
      last = [x, z];
    }
    return length;
  }

  function plan(params) {
    const m = params.values, base = params.base || "neutral";
    const female = base === "female", male = base === "male";
    const H = m.height;
    const belly = clamp((m.body_fat - 15) / 100, 0, 0.25);
    const bust = female ? 0.13 : male ? 0.035 : 0.07;
    const ratio = {  // depth in front and behind, as a share of the half width
      hips: [0.5, female ? 0.78 : 0.72], waist: [0.6 + belly * 1.2, 0.58], chest: [0.6, 0.62] };
    const half = (key, b = 0) => m[key] / unitPerimeter(ratio[key][0], ratio[key][1], N_TRUNK, b);
    const hipsA = half("hips"), waistA = half("waist"), chestA = half("chest", bust);
    const neckR = m.neck / (2 * Math.PI);
    const shoulder = m.shoulder_width / 2;
    const armR = m.upper_arm / (2 * Math.PI), thighR = m.thigh / (2 * Math.PI), calfR = m.calf / (2 * Math.PI);
    const yC = clamp(m.inseam, 0.42 * H, 0.5 * H);
    const y = { crotch: yC, hips: yC + 0.04 * H, belly: yC + 0.085 * H, waist: Math.max((female ? 0.618 : 0.606) * H, yC + 0.12 * H),
      under: 0.682 * H, chest: 0.72 * H, armpit: 0.752 * H, shoulder: 0.797 * H, slope: 0.818 * H, neckBase: 0.833 * H,
      neck: 0.848 * H, neckTop: 0.874 * H, chin: 0.87 * H, crown: H };
    const T = [  // y, half width, front, back, z offset, exponent
      [yC - 0.028 * H, hipsA * 0.5, hipsA * 0.25, hipsA * 0.38, -1.2, 2.2],
      [yC - 0.012 * H, hipsA * 0.76, hipsA * 0.5, hipsA * 0.6, -0.6, 2.3],
      [yC, hipsA * 0.9, hipsA * 0.54, hipsA * 0.68, -0.5, N_TRUNK],
      [y.hips, hipsA, hipsA * ratio.hips[0], hipsA * ratio.hips[1], -0.6, N_TRUNK],
      [y.belly, lerp(hipsA, waistA, 0.55), lerp(hipsA * 0.5, waistA * ratio.waist[0], 0.75), lerp(hipsA * 0.68, waistA * 0.58, 0.6), -0.2, N_TRUNK],
      [y.waist, waistA, waistA * ratio.waist[0], waistA * ratio.waist[1], 0, N_TRUNK],
      [y.under, lerp(waistA, chestA, 0.82), chestA * 0.55, chestA * 0.6, 0.2, N_TRUNK],
      [y.chest, chestA, chestA * ratio.chest[0], chestA * ratio.chest[1], 0.4, N_TRUNK],
      [y.armpit, chestA * (female ? 0.98 : 1.03), chestA * 0.52, chestA * 0.62, 0.1, N_TRUNK],
      [y.shoulder, Math.max(shoulder * 0.8, chestA * 0.9), chestA * 0.4, chestA * 0.5, -0.6, 2.4],
      [y.slope, lerp(neckR * 1.3, shoulder * 0.8, 0.38), chestA * 0.3, chestA * 0.38, -1, 2.2],
      [y.neckBase, neckR * 1.22, neckR * 1.0, neckR * 1.1, -1.2, 2.2],
      [y.neck, neckR, neckR * 0.95, neckR, -0.9, 2],
      [y.neckTop, neckR * 0.96, neckR * 0.92, neckR, -0.3, 2],
    ];
    const col = (k) => curve(T.map((row) => [row[0], row[k]]));
    const trunk = { a: col(1), zf: col(2), zb: col(3), dz: col(4), n: col(5), from: T[0][0], to: T[T.length - 1][0] };
    trunk.bust = (yy, x, a) => bust * a * Math.exp(-(((Math.abs(x) - 0.45 * a) / (0.28 * a)) ** 2) - ((yy - y.chest) / (0.035 * H)) ** 2);
    trunk.point = (yy, th) => {
      const a = trunk.a(yy), [x, z0] = sectionPoint(a, trunk.zf(yy), trunk.zb(yy), trunk.n(yy), trunk.dz(yy), th);
      return [x, yy, z0 + (Math.sin(th) > 0 ? trunk.bust(yy, x, a) : 0)];
    };

    // Head: sections from chin to crown, in «average head» centimetres scaled to this person.
    const u = (H * 0.13) / 23, w = (m.head / 57) * (H / 176) ** 0.15;
    const HK = [[23, 3.8, 5.0, 2.4, 1.2], [21.5, 5.4, 7.2, 4.2, 0.9], [18, 6.6, 8.4, 7.0, 0.6], [14, 7.2, 9.2, 9.2, 0.3],
      [10, 7.5, 9.1, 10.2, 0], [6, 7.3, 8.4, 10.2, 0], [3, 6.2, 6.8, 9.0, -0.1], [1, 4.0, 4.2, 6.0, -0.2], [0, 0.5, 0.5, 0.8, -0.2]];
    const hk = (k) => curve(HK.slice().reverse().map((row) => [row[0], row[k]]));
    const head = { a: hk(1), zf: hk(2), zb: hk(3), dz: hk(4), u, w, top: H };
    head.point = (dy, th) => {  // dy: standard cm below the crown
      const [x, z0] = sectionPoint(head.a(dy) * w, head.zf(dy) * w, head.zb(dy) * w, 2.1, head.dz(dy), th);
      const nose = Math.sin(th) > 0 ? 1.4 * w * Math.exp(-((x / (1.1 * w)) ** 2) - ((dy - 13.2) / 2.4) ** 2) : 0;
      return [x, H - dy * u, z0 + nose];
    };

    // Arms: from the shoulder joint, a slight angle out and a soft bend at the elbow; the hand continues the forearm.
    const arms = [1, -1].map((side) => {
      const p0 = [side * (shoulder - armR * 0.35), y.shoulder - 0.012 * H, -0.9];
      const upper = m.sleeve * 0.55, fore = m.sleeve * 0.45, hand = 0.108 * H;
      const d1 = unit([side * 0.12, -1, -0.03]), d2 = unit([side * 0.07, -1, 0.13]);
      const top = add(p0, mul(d1, -armR * 0.75));  // a rounded deltoid cap, straight above the joint
      const elbow = add(p0, mul(d1, upper)), wrist = add(elbow, mul(d2, fore)), tip = add(wrist, mul(unit([side * 0.02, -1, 0.06]), hand));
      const route = path([top, p0, elbow, wrist, tip]);
      const start = Math.hypot(...sub(p0, top));
      const s = H / 176;
      const R = [  // distance from the shoulder joint, half width across (x), half depth (z)
        [-start, 0.12 * armR, 0.12 * armR], [-start * 0.7, 0.68 * armR, 0.72 * armR], [-start * 0.35, 0.92 * armR, 0.96 * armR], [0, 1.0 * armR, 1.05 * armR],
        [0.15 * upper, 1.07 * armR, 1.0 * armR], [0.42 * upper, armR, 0.96 * armR], [0.85 * upper, 0.8 * armR, 0.8 * armR],
        [upper, 0.74 * armR, 0.78 * armR], [upper + 0.22 * fore, 0.86 * armR, 0.8 * armR], [upper + 0.7 * fore, 0.62 * armR, 0.5 * armR],
        [upper + fore, 0.56 * armR, 0.38 * armR],
        [upper + fore + 0.25 * hand, 1.5 * s, 4.0 * s], [upper + fore + 0.5 * hand, 1.3 * s, 4.3 * s], [upper + fore + 0.75 * hand, 1.1 * s, 3.8 * s],
        [upper + fore + 0.94 * hand, 0.8 * s, 2.4 * s], [upper + fore + hand, 0.25 * s, 0.7 * s]];
      return { side, route, start, upper, fore, hand, rx: curve(R.map((r) => [r[0], r[1]])), rz: curve(R.map((r) => [r[0], r[2]])),
        wrist: upper + fore, end: upper + fore + hand };
    });

    // Legs: nearly upright, so horizontal sections whose centre drifts in at the knee; the calf sits a little behind.
    const legX = Math.max(thighR * 0.95, hipsA - thighR * 1.08);
    const LK = [  // y, half width, half depth, centre x (inwards from legX), centre z
      [0.03 * H, 0.5 * calfR, 0.55 * calfR, 1.7, -1.2], [0.045 * H, 0.56 * calfR, 0.6 * calfR, 1.7, -1.1],
      [0.075 * H, 0.47 * calfR, 0.5 * calfR, 1.7, -0.9], [0.13 * H, 0.68 * calfR, 0.7 * calfR, 1.6, -0.6],
      [0.21 * H, calfR, 1.04 * calfR, 1.4, -0.9], [0.25 * H, 0.86 * calfR, 0.9 * calfR, 1.2, -0.3],
      [0.285 * H, 0.64 * thighR, 0.64 * thighR, 1.0, 0.4], [0.31 * H, 0.66 * thighR, 0.68 * thighR, 0.9, 0.3],
      [0.37 * H, 0.83 * thighR, 0.85 * thighR, 0.6, 0.2], [yC - 0.03 * H, thighR, 0.98 * thighR, 0.2, 0],
      [yC, 1.0 * thighR, 1.0 * thighR, 0, -0.3], [yC + 0.02 * H, 0.82 * thighR, 0.88 * thighR, -0.2, -0.5]];
    const lk = (k) => curve(LK.map((r) => [r[0], r[k]]));
    const leg = { rx: lk(1), rz: lk(2), inward: lk(3), cz: lk(4), from: LK[0][0], to: LK[LK.length - 1][0], x: legX };
    leg.centre = (side, yy) => [side * (legX - leg.inward(yy)), yy, leg.cz(yy)];

    // Feet: sections along the foot from heel to toes, a flat sole and a rounded top, the toes turned a little out.
    const L = m.foot_length;
    const FK = [[0, 0.05, 0.06], [0.04, 0.105, 0.19], [0.15, 0.125, 0.28], [0.3, 0.14, 0.3], [0.5, 0.155, 0.22], [0.7, 0.18, 0.13],
      [0.85, 0.17, 0.095], [0.96, 0.12, 0.07], [1, 0.04, 0.03]];
    const foot = { L, w: curve(FK.map((r) => [r[0], r[1] * L])), h: curve(FK.map((r) => [r[0], r[2] * L])) };
    foot.centre = (side, s) => {
      const ankle = leg.centre(side, 0.045 * H);
      const z = ankle[2] - 0.22 * L + s * L;
      return [ankle[0] + side * (z - ankle[2]) * 0.1, 0, z];
    };
    foot.point = (side, s, th) => {
      const c = foot.centre(side, s), w = foot.w(s), h = foot.h(s), sn = Math.sin(th);
      const yy = sn >= 0 ? 0.25 + (h - 0.25) * sn ** 0.85 : 0.25 + 0.25 * sn;
      return [c[0] + w * Math.cos(th), Math.max(0, yy), c[2]];
    };

    const organs = organPlan(m, y, H, { chestA, waistA, hipsA, head, u, w });
    return { H, y, trunk, head, arms, leg, foot, organs, chestA, waistA, hipsA, neckR, shoulder, armR, thighR, calfR, base, female };
  }

  function organPlan(m, y, H, s) {
    const { chestA: ca, waistA: wa, hipsA: ha } = s;
    return [
      ["brain", [0, H - 7 * s.u, 0.3], [6.2 * s.w, 4.6 * s.u, 7.8 * s.w]],
      ["lungs", [ca * 0.42, y.chest + 0.012 * H, -0.6], [ca * 0.34, 0.072 * H, ca * 0.36]],
      ["lungs", [-ca * 0.42, y.chest + 0.012 * H, -0.6], [ca * 0.34, 0.072 * H, ca * 0.36]],
      ["heart", [ca * 0.14, y.chest - 0.014 * H, ca * 0.2], [ca * 0.22, 0.034 * H, ca * 0.2]],
      ["liver", [-wa * 0.3, y.under - 0.02 * H, 0.6], [wa * 0.5, 0.03 * H, wa * 0.36]],
      ["stomach", [wa * 0.32, y.under - 0.028 * H, wa * 0.18], [wa * 0.28, 0.026 * H, wa * 0.24]],
      ["kidneys", [wa * 0.36, y.waist + 0.004 * H, -wa * 0.32], [wa * 0.12, 0.03 * H, wa * 0.13]],
      ["kidneys", [-wa * 0.36, y.waist + 0.004 * H, -wa * 0.32], [wa * 0.12, 0.03 * H, wa * 0.13]],
      ["intestines", [0, y.belly + 0.012 * H, wa * 0.12], [wa * 0.6, 0.045 * H, wa * 0.38]],
      ["bladder", [0, y.hips - 0.012 * H, ha * 0.22], [ha * 0.18, 0.017 * H, ha * 0.16]],
    ];
  }
  const ORGANS = ["brain", "lungs", "heart", "liver", "stomach", "kidneys", "intestines", "bladder"];

  // ——— Building triangles: rings joined into tubes, smooth normals, each part facing outwards ———
  function Builder() {
    const p = [], tone = [], idx = [], parts = [];
    return {
      p, tone, idx, parts,
      loft(name, rings, toneOf, caps = [true, true]) {
        const first = p.length / 3, n = rings[0].length, i0 = idx.length;
        for (const ring of rings) for (const q of ring) { p.push(q[0], q[1], q[2]); tone.push(toneOf(q)); }
        for (let r = 0; r < rings.length - 1; r++) {
          for (let k = 0; k < n; k++) {
            const a = first + r * n + k, b = first + r * n + ((k + 1) % n);
            idx.push(a, a + n, b, b, a + n, b + n);
          }
        }
        [[0, caps[0]], [rings.length - 1, caps[1]]].forEach(([ri, cap], end) => {
          if (!cap) return;
          const ring = rings[ri], c = [0, 1, 2].map((k) => ring.reduce((s, q) => s + q[k], 0) / n);
          const centre = p.length / 3;
          p.push(...c);
          tone.push(toneOf(c));
          for (let k = 0; k < n; k++) {
            const a = first + ri * n + k, b = first + ri * n + ((k + 1) % n);
            if (end) idx.push(centre, a, b); else idx.push(centre, b, a);
          }
        });
        parts.push({ name, first, last: p.length / 3, i0, i1: idx.length });
      },
      finish() {
        const positions = new Float32Array(p), normals = new Float32Array(p.length), indices = Uint32Array.from(idx);
        for (const part of parts) {
          for (let f = part.i0; f < part.i1; f += 3) {
            const a = indices[f] * 3, b = indices[f + 1] * 3, c = indices[f + 2] * 3;
            const u = [positions[b] - positions[a], positions[b + 1] - positions[a + 1], positions[b + 2] - positions[a + 2]];
            const v = [positions[c] - positions[a], positions[c + 1] - positions[a + 1], positions[c + 2] - positions[a + 2]];
            const nn = cross(u, v);
            for (const q of [a, b, c]) { normals[q] += nn[0]; normals[q + 1] += nn[1]; normals[q + 2] += nn[2]; }
          }
          // Point every part outwards, whatever the order its rings were made in.
          const centre = [0, 0, 0];
          for (let i = part.first; i < part.last; i++) for (let k = 0; k < 3; k++) centre[k] += positions[i * 3 + k] / (part.last - part.first);
          let facing = 0;
          for (let i = part.first; i < part.last; i++) {
            facing += dot([normals[i * 3], normals[i * 3 + 1], normals[i * 3 + 2]], sub([positions[i * 3], positions[i * 3 + 1], positions[i * 3 + 2]], centre));
          }
          if (facing < 0) {
            for (let i = part.first * 3; i < part.last * 3; i++) normals[i] = -normals[i];
            for (let f = part.i0; f < part.i1; f += 3) { const t = indices[f + 1]; indices[f + 1] = indices[f + 2]; indices[f + 2] = t; }
          }
        }
        for (let i = 0; i < normals.length; i += 3) {
          const l = Math.hypot(normals[i], normals[i + 1], normals[i + 2]) || 1;
          normals[i] /= l; normals[i + 1] /= l; normals[i + 2] /= l;
        }
        return { positions, normals, tones: Uint8Array.from(tone), indices, parts: parts.map(({ name, i0, i1 }) => ({ name, i0, i1 })) };
      },
    };
  }

  const ring = (n, f) => Array.from({ length: n }, (_, k) => f((k / n) * Math.PI * 2));
  function tubeRing(centre, tangent, rx, rz, n, side = 1) {
    const forward = unit(sub([0, 0, 1], mul(tangent, tangent[2])));
    const across = unit(cross(tangent, forward));
    const out = dot(across, [side, 0, 0]) < 0 ? mul(across, -1) : across;
    return ring(n, (th) => add(centre, add(mul(out, rx * Math.cos(th)), mul(forward, rz * Math.sin(th)))));
  }
  const steps = (from, to, step) => { const n = Math.max(2, Math.ceil((to - from) / step)); return Array.from({ length: n + 1 }, (_, i) => from + ((to - from) * i) / n); };

  // The whole body. Tones: 0 skin, 1 underwear (briefs; a top on the female base).
  function build(params) {
    const P = plan(params), H = P.H, y = P.y, B = Builder();
    const briefs = (q) => q[1] > y.crotch - 0.032 * H && q[1] < y.hips + 0.04 * H;
    const top = (q) => P.female && q[1] > y.under - 0.012 * H && q[1] < y.chest + 0.032 * H;
    B.loft("trunk", steps(P.trunk.from, P.trunk.to, 0.6).map((yy) => ring(SEG.trunk, (th) => P.trunk.point(yy, th))),
      (q) => (briefs(q) || top(q) ? 1 : 0));
    B.loft("head", steps(0, 23.2, 0.45).map((dy) => ring(SEG.head, (th) => P.head.point(dy, th))), () => 0);
    for (const arm of P.arms) {
      const rings = steps(-arm.start, arm.end, 0.7).map((d) => { const at = arm.route.at(d + arm.start); return tubeRing(at.p, at.t, arm.rx(d), arm.rz(d), SEG.arm, arm.side); });
      B.loft(arm.side > 0 ? "arm_left" : "arm_right", rings, () => 0);
    }
    for (const side of [1, -1]) {
      const rings = steps(P.leg.from, P.leg.to, 0.8).map((yy) => { const c = P.leg.centre(side, yy); return ring(SEG.leg, (th) => [c[0] + P.leg.rx(yy) * Math.cos(th), yy, c[2] + P.leg.rz(yy) * Math.sin(th)]); });
      B.loft(side > 0 ? "leg_left" : "leg_right", rings, (q) => (q[1] > y.crotch - 0.034 * H ? 1 : 0));
      B.loft(side > 0 ? "foot_left" : "foot_right", steps(0, 1, 0.035).map((s) => ring(SEG.foot, (th) => P.foot.point(side, s, th))), () => 0);
    }
    const mesh = B.finish();
    mesh.height = H;
    mesh.plan = P;
    return mesh;
  }

  function buildOrgans(P) {
    const B = Builder();
    for (const [name, c, r] of P.organs) {
      const rings = steps(0.12, Math.PI - 0.12, Math.PI / 14).map((phi) => ring(20, (th) => [c[0] + r[0] * Math.sin(phi) * Math.cos(th), c[1] + r[1] * Math.cos(phi), c[2] + r[2] * Math.sin(phi) * Math.sin(th)]));
      B.loft(name, rings, () => 2 + ORGANS.indexOf(name));
    }
    const mesh = B.finish();
    const seen = new Set();
    mesh.labels = P.organs.filter(([name]) => !seen.has(name) && seen.add(name)).map(([key, at]) => ({ key, at }));
    return mesh;
  }

  // ——— Where each measurement sits: rings that hug the surface and lines that follow a limb or the sole ———
  // Each guide: {kind: "ring"|"line", points: [[x,y,z]…], normals: [[…]…], pin: index into points}.
  function guides(P) {
    const H = P.H, y = P.y, out = {};
    const trunkRing = (yy, pinAt) => {
      const points = [], normals = [];
      for (let k = 0; k < 64; k++) {
        const th = (k / 64) * Math.PI * 2, q = P.trunk.point(yy, th), dz = P.trunk.dz(yy);
        const nrm = unit([q[0] / P.trunk.a(yy), 0, (q[2] - dz) / (Math.sin(th) >= 0 ? P.trunk.zf(yy) : P.trunk.zb(yy))]);
        points.push(add(q, mul(nrm, 0.35)));
        normals.push(nrm);
      }
      return { kind: "ring", points, normals, pin: Math.round(pinAt * 64) % 64 };
    };
    out.chest = trunkRing(y.chest, 0.43);
    out.waist = trunkRing(y.waist, 0.07);
    out.hips = trunkRing(y.hips, 0.44);
    out.neck = trunkRing(y.neck, 0.1);
    const arm = P.arms[0];
    const armAt = (d) => arm.route.at(d + arm.start);
    {
      const d = 0.42 * arm.upper, at = armAt(d), points = tubeRing(at.p, at.t, arm.rx(d) + 0.3, arm.rz(d) + 0.3, 40, 1);
      out.upper_arm = { kind: "ring", points, normals: points.map((q) => unit(sub(q, at.p))), pin: 0 };
    }
    {
      const points = [], normals = [];
      for (const d of steps(-arm.start * 0.45, arm.wrist, 1)) {
        const at = armAt(d), outward = unit(sub([1, 0, 0], mul(at.t, at.t[0])));
        const nrm = unit(add(outward, [0, 0, 0.25]));
        points.push(add(at.p, mul(nrm, Math.hypot(arm.rx(d) * nrm[0], arm.rz(d) * nrm[2]) + 0.3)));
        normals.push(nrm);
      }
      out.sleeve = { kind: "line", points, normals, pin: Math.round(points.length * 0.55) };
    }
    const legRing = (side, yy, pinAt) => {
      const c = P.leg.centre(side, yy), points = [], normals = [];
      for (let k = 0; k < 48; k++) {
        const th = (k / 48) * Math.PI * 2, nrm = unit([Math.cos(th) / P.leg.rx(yy), 0, Math.sin(th) / P.leg.rz(yy)]);
        points.push([c[0] + (P.leg.rx(yy) + 0.3) * Math.cos(th), yy, c[2] + (P.leg.rz(yy) + 0.3) * Math.sin(th)]);
        normals.push(nrm);
      }
      return { kind: "ring", points, normals, pin: Math.round(pinAt * 48) % 48 };
    };
    out.thigh = legRing(-1, y.crotch - 0.03 * H, 0.42);
    out.calf = legRing(1, 0.21 * H, 0.04);
    {
      const points = [], normals = [];
      for (const yy of steps(0.04 * H, y.crotch - 0.004 * H, 1).reverse()) {
        const c = P.leg.centre(1, yy), nrm = unit([-1, 0, 0.35]);
        points.push([c[0] - (P.leg.rx(yy) * 0.94 + 0.3), yy, c[2] + P.leg.rz(yy) * 0.33]);
        normals.push(nrm);
      }
      out.inseam = { kind: "line", points, normals, pin: Math.round(points.length * 0.45) };
    }
    {
      const points = [], normals = [];
      for (const s of steps(0.02, 0.99, 0.03)) {
        const c = P.foot.centre(1, s);
        points.push([c[0] + P.foot.w(s) + 0.25, 0.5, c[2]]);
        normals.push([1, 0, 0]);
      }
      out.foot_length = { kind: "line", points, normals, pin: Math.round(points.length * 0.6) };
    }
    {
      const x = -(P.shoulder + P.armR * 2 + 9);
      out.height = { kind: "line", points: [[x, 0, 0], [x, H, 0]], normals: [[0, 0, 1], [0, 0, 1]], pin: 1, beside: true };
    }
    return out;
  }

  // ——— GLB: the shape on screen as a binary glTF 2.0 file, in metres, skin and underwear as vertex colours ———
  function glb(mesh, name = "MEALTH figure") {
    const count = mesh.positions.length / 3;
    const pos = new Float32Array(mesh.positions.length), col = new Float32Array(mesh.positions.length);
    const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
    for (let i = 0; i < mesh.positions.length; i++) {
      pos[i] = mesh.positions[i] / 100;
      lo[i % 3] = Math.min(lo[i % 3], pos[i]);
      hi[i % 3] = Math.max(hi[i % 3], pos[i]);
    }
    for (let i = 0; i < count; i++) col.set(mesh.tones[i] ? [0.47, 0.54, 0.82] : [0.8, 0.85, 0.97], i * 3);
    const idx = Uint32Array.from(mesh.indices);
    const views = [pos, mesh.normals, col, idx];
    let offset = 0;
    const bufferViews = views.map((v, i) => { const view = { buffer: 0, byteOffset: offset, byteLength: v.byteLength, target: i === 3 ? 34963 : 34962 }; offset += v.byteLength; return view; });
    const doc = {
      asset: { version: "2.0", generator: "MEALTH (a figure from measurements, not a scan)" },
      scene: 0, scenes: [{ nodes: [0] }], nodes: [{ mesh: 0, name }],
      materials: [{ name: "figure", pbrMetallicRoughness: { baseColorFactor: [1, 1, 1, 1], metallicFactor: 0, roughnessFactor: 0.65 } }],
      meshes: [{ name, primitives: [{ attributes: { POSITION: 0, NORMAL: 1, COLOR_0: 2 }, indices: 3, material: 0 }] }],
      buffers: [{ byteLength: offset }], bufferViews,
      accessors: [{ bufferView: 0, componentType: 5126, count, type: "VEC3", min: lo, max: hi },
        { bufferView: 1, componentType: 5126, count, type: "VEC3" }, { bufferView: 2, componentType: 5126, count, type: "VEC3" },
        { bufferView: 3, componentType: 5125, count: idx.length, type: "SCALAR" }],
    };
    let text = JSON.stringify(doc);
    while (text.length % 4) text += " ";
    const total = 12 + 8 + text.length + 8 + offset;
    const out = new Uint8Array(total), data = new DataView(out.buffer);
    data.setUint32(0, 0x46546c67, true); data.setUint32(4, 2, true); data.setUint32(8, total, true);
    data.setUint32(12, text.length, true); data.setUint32(16, 0x4e4f534a, true);
    for (let i = 0; i < text.length; i++) out[20 + i] = text.charCodeAt(i);
    let at = 20 + text.length;
    data.setUint32(at, offset, true); data.setUint32(at + 4, 0x004e4942, true);
    at += 8;
    for (const v of views) { out.set(new Uint8Array(v.buffer, v.byteOffset, v.byteLength), at); at += v.byteLength; }
    return out;
  }

  // ——— Drawing ———
  const TILT = -0.1;
  function palette(node) {
    const read = (name, fallback) => (getComputedStyle(node).getPropertyValue(name).trim() || fallback).split(",").map((v) => Number(v) / 255);
    return [read("--fig-skin", "206,220,250"), read("--fig-cloth", "120,140,210"), ...ORGANS.map((key) => read(`--organ-${key}`, "200,120,120"))];
  }

  function project(state) {
    const cy = Math.cos(state.yaw), sy = Math.sin(state.yaw), ct = Math.cos(TILT), st = Math.sin(TILT);
    return {
      point: ([x, y, z]) => {
        const rx = x * cy + z * sy, rz = -x * sy + z * cy, ty = (y - state.centre) * ct - rz * st, tz = (y - state.centre) * st + rz * ct;
        return [state.ox + rx * state.scale, state.oy - ty * state.scale, tz];
      },
      facing: ([x, y, z]) => (-x * sy + z * cy) * ct + y * st,
    };
  }

  const VERTEX = `attribute vec3 p; attribute vec3 n; attribute vec3 c;
uniform vec4 turn; uniform vec4 place; uniform vec2 size;
varying vec3 vn; varying vec3 vc;
void main() {
  float rx = p.x * turn.x + p.z * turn.y, rz = -p.x * turn.y + p.z * turn.x;
  float ty = (p.y - place.w) * turn.z - rz * turn.w, tz = (p.y - place.w) * turn.w + rz * turn.z;
  vec2 s = vec2(place.y + rx * place.x, place.z - ty * place.x);
  gl_Position = vec4(s.x / size.x * 2.0 - 1.0, 1.0 - s.y / size.y * 2.0, -tz / 300.0, 1.0);
  float nx = n.x * turn.x + n.z * turn.y, nz = -n.x * turn.y + n.z * turn.x;
  vn = vec3(nx, n.y * turn.z - nz * turn.w, n.y * turn.w + nz * turn.z);
  vc = c;
}`;
  const FRAGMENT = `precision mediump float;
varying vec3 vn; varying vec3 vc; uniform float alpha;
void main() {
  vec3 N = normalize(vn);
  vec3 key = normalize(vec3(-0.45, 0.55, 0.75)), fill = normalize(vec3(0.6, -0.1, 0.55));
  float d = max(dot(N, key), 0.0) * 0.72 + max(dot(N, fill), 0.0) * 0.28;
  float rim = pow(1.0 - max(N.z, 0.0), 2.4);
  float spec = pow(max(dot(N, normalize(key + vec3(0.0, 0.0, 1.0))), 0.0), 28.0);
  vec3 col = vc * (0.5 + 0.6 * d) + vec3(1.0) * (rim * 0.16 + spec * 0.1);
  gl_FragColor = vec4(col, alpha);
}`;

  function glSetup(canvas) {
    const gl = canvas.getContext("webgl", { antialias: true, alpha: true, premultipliedAlpha: false, preserveDrawingBuffer: true });
    if (!gl || !gl.getExtension("OES_element_index_uint")) return null;
    const shader = (type, text) => { const s = gl.createShader(type); gl.shaderSource(s, text); gl.compileShader(s); return s; };
    const program = gl.createProgram();
    gl.attachShader(program, shader(gl.VERTEX_SHADER, VERTEX));
    gl.attachShader(program, shader(gl.FRAGMENT_SHADER, FRAGMENT));
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null;
    gl.useProgram(program);
    const where = (name) => gl.getUniformLocation(program, name);
    return { gl, program, u: { turn: where("turn"), place: where("place"), size: where("size"), alpha: where("alpha") },
      a: { p: gl.getAttribLocation(program, "p"), n: gl.getAttribLocation(program, "n"), c: gl.getAttribLocation(program, "c") } };
  }

  function upload(G, mesh, colours) {
    const { gl } = G, buffer = (data, target = gl.ARRAY_BUFFER) => { const b = gl.createBuffer(); gl.bindBuffer(target, b); gl.bufferData(target, data, gl.STATIC_DRAW); return b; };
    const col = new Float32Array(mesh.positions.length);
    for (let i = 0; i < mesh.tones.length; i++) col.set(colours[mesh.tones[i]] || colours[0], i * 3);
    return { p: buffer(mesh.positions), n: buffer(mesh.normals), c: buffer(col), i: buffer(mesh.indices, gl.ELEMENT_ARRAY_BUFFER), count: mesh.indices.length };
  }

  function drawGL(G, buffers, alpha) {
    const { gl } = G;
    for (const [name, b] of [["p", buffers.p], ["n", buffers.n], ["c", buffers.c]]) {
      gl.bindBuffer(gl.ARRAY_BUFFER, b);
      gl.enableVertexAttribArray(G.a[name]);
      gl.vertexAttribPointer(G.a[name], 3, gl.FLOAT, false, 0, 0);
    }
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, buffers.i);
    gl.uniform1f(G.u.alpha, alpha);
    gl.drawElements(gl.TRIANGLES, buffers.count, gl.UNSIGNED_INT, 0);
  }

  // Without WebGL: the same triangles on a 2D canvas, back to front, lit by their averaged normals.
  function drawFlat(ctx, mesh, view, colours, alpha) {
    const { positions: v, normals: nn, indices: f, tones } = mesh, list = [];
    const P = (i) => view.point([v[i * 3], v[i * 3 + 1], v[i * 3 + 2]]);
    for (let k = 0; k < f.length; k += 3) {
      const a = P(f[k]), b = P(f[k + 1]), c = P(f[k + 2]);
      const nz = view.facing([(nn[f[k] * 3] + nn[f[k + 1] * 3] + nn[f[k + 2] * 3]) / 3, (nn[f[k] * 3 + 1] + nn[f[k + 1] * 3 + 1] + nn[f[k + 2] * 3 + 1]) / 3,
        (nn[f[k] * 3 + 2] + nn[f[k + 1] * 3 + 2] + nn[f[k + 2] * 3 + 2]) / 3]);
      if (nz < -0.05 && alpha === 1) continue;
      list.push([(a[2] + b[2] + c[2]) / 3, a, b, c, 0.55 + 0.5 * Math.max(0, nz), colours[tones[f[k]]] || colours[0]]);
    }
    list.sort((p, q) => p[0] - q[0]);
    ctx.globalAlpha = alpha;
    for (const [, a, b, c, shade, col] of list) {
      ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.lineTo(c[0], c[1]); ctx.closePath();
      ctx.fillStyle = `rgb(${col.map((x) => Math.round(Math.min(1, x * shade) * 255)).join(",")})`;
      ctx.fill();
      ctx.strokeStyle = ctx.fillStyle; ctx.lineWidth = 0.5; ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }

  // The figure for «About me». options: params (from resolve), pin(key) → {title, value, note} or null for no pin,
  // onPin(key), mesh for a model from photos.
  function view(options) {
    const frame = el("div", "body3d");
    const canvas = el("canvas", "body3d-canvas"), overlay = el("canvas", "body3d-overlay"), pins = el("div", "body3d-pins");
    frame.append(canvas, overlay, pins);
    const state = { params: options.params, yaw: 0.32, inside: false, photo: null, frame, canvas, overlay, pins, mesh: null, organs: null,
      dirty: true, G: undefined };

    function ensure() {
      if (!state.mesh) { state.mesh = state.photo || build(state.params); state.guides = state.photo ? {} : guides(state.mesh.plan); state.dirty = true; }
      if (state.inside && !state.organs && !state.photo) { state.organs = buildOrgans(state.mesh.plan); state.dirty = true; }
    }

    function draw() {
      const width = frame.clientWidth, height = frame.clientHeight || Math.round(width * 1.2);
      if (!width) return;
      ensure();
      const ratio = window.devicePixelRatio || 1;
      for (const c of [canvas, overlay]) { c.width = Math.round(width * ratio); c.height = Math.round(height * ratio); }
      const H = state.mesh.height || 175;
      state.scale = Math.min((height * 0.9) / H, (width * 0.92) / (H * 0.6));
      state.ox = width / 2;
      state.oy = height / 2;
      state.centre = H / 2;
      const view = project(state), colours = palette(frame);
      if (state.G === undefined) state.G = glSetup(canvas);
      const G = state.G;
      if (G) {
        const { gl } = G;
        if (state.dirty) {
          state.buffers = upload(G, state.mesh, colours);
          state.organBuffers = state.organs ? upload(G, state.organs, colours) : null;
          state.dirty = false;
        }
        gl.viewport(0, 0, canvas.width, canvas.height);
        gl.clearColor(0, 0, 0, 0);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
        gl.enable(gl.DEPTH_TEST);
        gl.uniform4f(G.u.turn, Math.cos(state.yaw), Math.sin(state.yaw), Math.cos(TILT), Math.sin(TILT));
        gl.uniform4f(G.u.place, state.scale, state.ox, state.oy, state.centre);
        gl.uniform2f(G.u.size, width, height);
        if (state.inside && state.organBuffers) {
          gl.disable(gl.BLEND); gl.depthMask(true);
          drawGL(G, state.organBuffers, 1);
          gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false);
          drawGL(G, state.buffers, 0.16);
          gl.depthMask(true);
        } else {
          gl.disable(gl.BLEND); gl.depthMask(true);
          drawGL(G, state.buffers, 1);
        }
      } else {
        const ctx = canvas.getContext("2d");
        ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
        ctx.clearRect(0, 0, width, height);
        if (state.inside && state.organs) drawFlat(ctx, state.organs, view, colours, 1);
        drawFlat(ctx, state.mesh, view, colours, state.inside ? 0.18 : 1);
      }
      const ctx = overlay.getContext("2d");
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      ctx.clearRect(0, 0, width, height);
      if (state.photo) { for (const pin of pins.children) pin.hidden = true; return; }
      if (state.inside) placeOrgans(ctx, view); else drawGuides(ctx, view);
    }

    function tapeColour(alpha) {
      const raw = getComputedStyle(frame).getPropertyValue("--fig-tape").trim() || "93,141,246";
      return `rgba(${raw},${alpha})`;
    }

    function drawGuides(ctx, view) {
      for (const pin of pins.children) {
        const key = pin.dataset.key, g = state.guides[key];
        if (!g) { pin.hidden = true; continue; }
        const pts = g.points.map(view.point), face = g.normals.map((n) => view.facing(n));
        const segments = g.kind === "ring" ? pts.length : pts.length - 1;
        ctx.lineCap = "round";
        for (let i = 0; i < segments; i++) {
          const a = pts[i], b = pts[(i + 1) % pts.length], front = g.beside || (face[i] + face[(i + 1) % pts.length]) / 2 > -0.05;
          ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]);
          ctx.strokeStyle = tapeColour(front ? 0.95 : 0.18);
          ctx.lineWidth = front ? 1.8 : 1;
          if (g.beside) ctx.setLineDash([3, 4]); else ctx.setLineDash([]);
          ctx.stroke();
        }
        ctx.setLineDash([]);
        const at = key === "height" ? view.point([0, state.mesh.height, 0]) : pts[g.pin], visible = key === "height" || g.beside || face[g.pin] > -0.1;
        pin.hidden = !visible;
        pin.style.left = `${at[0]}px`;
        pin.style.top = `${at[1]}px`;
        pin.classList.toggle("pin-left", at[0] < state.ox);
      }
    }

    // «Inside»: the names in two columns beside the body, top to bottom, each with a thin line to its organ.
    function placeOrgans(ctx, view) {
      const placed = state.organs.labels.map((label) => ({ label, p: view.point(label.at) })).sort((a, b) => a.p[1] - b.p[1]);
      const reach = state.scale * (state.mesh.plan.shoulder + 16), last = { "-1": -Infinity, 1: -Infinity };
      placed.forEach((item, i) => {
        const side = i % 2 ? -1 : 1, yy = Math.max(item.p[1], last[side] + 30);
        last[side] = yy;
        const x = state.ox + side * reach, pin = [...pins.children].find((node) => node.dataset.key === item.label.key);
        if (!pin) return;
        pin.hidden = false;
        pin.style.left = `${x}px`;
        pin.style.top = `${yy}px`;
        pin.classList.toggle("pin-left", side < 0);
        ctx.beginPath(); ctx.moveTo(item.p[0], item.p[1]); ctx.lineTo(x - side * 6, yy);
        ctx.strokeStyle = tapeColour(0.9); ctx.lineWidth = 1; ctx.stroke();
        ctx.beginPath(); ctx.arc(item.p[0], item.p[1], 2.5, 0, Math.PI * 2); ctx.fillStyle = tapeColour(1); ctx.fill();
      });
    }

    function fill() {
      pins.replaceChildren();
      if (state.inside) {
        for (const key of ORGANS) {
          const tag = el("span", "body3d-pin organ", el("b", null, tr(`figure.organs.${key}`)));
          tag.dataset.key = key;
          pins.append(tag);
        }
        return;
      }
      for (const key of KEYS) {
        const info = options.pin ? options.pin(key) : null;
        if (!info) continue;
        const pin = el("button", "body3d-pin", el("i"), el("span", null, el("b", null, info.title), info.value, el("small", null, info.note)));
        pin.type = "button";
        pin.dataset.key = key;
        pin.setAttribute("aria-label", `${info.title}: ${info.value}, ${info.note}`);
        if (options.onPin) pin.addEventListener("click", () => options.onPin(key));
        pins.append(pin);
      }
    }

    let drag = null, frameRequest = 0;
    const redraw = () => { if (!frameRequest) frameRequest = requestAnimationFrame(() => { frameRequest = 0; draw(); }); };
    overlay.addEventListener("pointerdown", (event) => { drag = { x: event.clientX, yaw: state.yaw }; overlay.setPointerCapture(event.pointerId); });
    overlay.addEventListener("pointermove", (event) => { if (drag) { state.yaw = drag.yaw + (event.clientX - drag.x) / 110; redraw(); } });
    const stop = () => { drag = null; };
    overlay.addEventListener("pointerup", stop);
    overlay.addEventListener("pointercancel", stop);
    overlay.setAttribute("role", "img");
    overlay.setAttribute("aria-label", tr("figure.label"));
    fill();
    new ResizeObserver(redraw).observe(frame);
    redraw();
    return {
      frame,
      setInside(inside) { state.inside = inside; fill(); redraw(); },
      setPhoto(mesh) { state.photo = mesh ? normalsFor(mesh) : null; state.mesh = null; state.organs = null; fill(); redraw(); },
      setParams(params) { state.params = params; state.mesh = null; state.organs = null; fill(); redraw(); },
      turn(yaw) { state.yaw = yaw; redraw(); },
      glb() { ensure(); return glb(state.mesh); },
    };
  }

  // A model from photos (flat arrays from the server): typed arrays with smooth normals, all one tone.
  function normalsFor(raw) {
    const positions = Float32Array.from(raw.vertices), indices = Uint32Array.from(raw.faces), normals = new Float32Array(positions.length);
    for (let f = 0; f < indices.length; f += 3) {
      const a = indices[f] * 3, b = indices[f + 1] * 3, c = indices[f + 2] * 3;
      const nn = cross([positions[b] - positions[a], positions[b + 1] - positions[a + 1], positions[b + 2] - positions[a + 2]],
        [positions[c] - positions[a], positions[c + 1] - positions[a + 1], positions[c + 2] - positions[a + 2]]);
      for (const q of [a, b, c]) { normals[q] += nn[0]; normals[q + 1] += nn[1]; normals[q + 2] += nn[2]; }
    }
    for (let i = 0; i < normals.length; i += 3) { const l = Math.hypot(normals[i], normals[i + 1], normals[i + 2]) || 1; normals[i] /= l; normals[i + 1] /= l; normals[i + 2] /= l; }
    return { positions, normals, indices, tones: new Uint8Array(positions.length / 3), height: raw.height, parts: [] };
  }

  return { view, estimate, resolve, build, buildOrgans, guides, glb, plan, KEYS, RANGES, ORGANS, DEFAULTS };
})();
