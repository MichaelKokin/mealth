// MEALTH page, part 4 of 6: the 3D figure on «About me», drawn on a plain canvas from the mesh figure3d.py builds out of the
// person's numbers. No library and no scan: triangles sorted back to front and lit from the upper left. Drag to turn.
// «Outside» shows the body with its tapes and points; «Inside» a plain schematic of the main organs, named.
"use strict";

const Body3D = (() => {
  const TILT = -0.12;
  const views = new Set();

  function cssColor(node, name, alpha = 1) {
    const raw = getComputedStyle(node).getPropertyValue(name).trim() || "120,140,200";
    return (shade = 1) => {
      const [r, g, b] = raw.split(",").map((v) => Math.max(0, Math.min(255, Math.round(Number(v) * shade))));
      return `rgba(${r},${g},${b},${alpha})`;
    };
  }

  function prepare(mesh) {
    const v = mesh.vertices, f = mesh.faces;
    return { v, f, n: f.length / 3 };
  }

  // The view: turn around the vertical axis, tip a little, then scale into the canvas.
  function transform(state) {
    const { yaw, scale, ox, oy, centre } = state;
    const cy = Math.cos(yaw), sy = Math.sin(yaw), ct = Math.cos(TILT), st = Math.sin(TILT);
    return (x, y, z) => {
      const rx = x * cy + z * sy, rz = -x * sy + z * cy;
      const ty = (y - centre) * ct - rz * st, tz = (y - centre) * st + rz * ct;
      return [ox + rx * scale, oy - ty * scale, tz];
    };
  }

  function drawMesh(ctx, mesh, at, paint, options = {}) {
    const { v, f, n } = mesh;
    const pts = new Array(v.length / 3);
    for (let i = 0; i < pts.length; i++) pts[i] = at(v[i * 3], v[i * 3 + 1], v[i * 3 + 2]);
    const list = [];
    for (let k = 0; k < n; k++) {
      const a = pts[f[k * 3]], b = pts[f[k * 3 + 1]], c = pts[f[k * 3 + 2]];
      const ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2], wx = c[0] - a[0], wy = c[1] - a[1], wz = c[2] - a[2];
      let nx = uy * wz - uz * wy, ny = uz * wx - ux * wz, nz = ux * wy - uy * wx;
      // screen y points down, so a face toward the viewer has nz < 0 here
      if (nz > 0 && options.cull !== false) continue;
      const len = Math.hypot(nx, ny, nz) || 1;
      nx /= len; ny /= len; nz /= len;
      const light = Math.max(0, -nx * 0.45 + ny * -0.5 + -nz * 0.74);
      list.push([(a[2] + b[2] + c[2]) / 3, a, b, c, 0.55 + 0.55 * light, options.part ? options.part(k) : null]);
    }
    list.sort((p, q) => p[0] - q[0]);
    for (const [, a, b, c, shade, part] of list) {
      ctx.beginPath();
      ctx.moveTo(a[0], a[1]);
      ctx.lineTo(b[0], b[1]);
      ctx.lineTo(c[0], c[1]);
      ctx.closePath();
      ctx.fillStyle = paint(shade, part);
      ctx.fill();
      if (!options.noSeam) { ctx.strokeStyle = ctx.fillStyle; ctx.lineWidth = 0.6; ctx.stroke(); }
    }
  }

  function draw(state) {
    const { canvas, data, frame } = state;
    const width = frame.clientWidth;
    if (!width) return;
    const mesh = state.photo || data.mesh;
    const H = mesh.height || 175;
    const height = frame.clientHeight || Math.round(width * state.aspect);
    const ratio = window.devicePixelRatio || 1;
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    const ctx = canvas.getContext("2d");
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, width, height);
    state.scale = Math.min((height * 0.9) / H, (width * 0.9) / (H * 0.62));
    state.ox = width / 2;
    state.oy = height / 2;
    state.centre = H / 2;
    const at = transform(state);
    state.at = at;
    const skin = cssColor(frame, "--fig-skin", state.inside ? 0.16 : 1);
    if (state.inside && !state.photo) {
      const organs = state.organs || (state.organs = prepare(data.organs));
      const names = data.organs.parts.map((p) => p.name);
      const ranges = data.organs.parts.map((p) => p.faces);
      const tone = Object.fromEntries(names.map((key) => [key, cssColor(frame, `--organ-${key}`, 0.95)]));
      const partOf = (k) => names[ranges.findIndex(([from, to]) => k >= from && k < to)];
      drawMesh(ctx, organs, at, (shade, part) => tone[part](shade), { part: partOf });
    }
    const body = state.body || (state.body = prepare(mesh));
    drawMesh(ctx, body, at, (shade) => skin(shade), { noSeam: state.inside });
    if (!state.inside && !state.photo) drawMarks(ctx, state);
    placePins(state);
  }

  function drawMarks(ctx, state) {
    const { at, data } = state;
    const tape = cssColor(state.frame, "--fig-tape");
    const measured = (key) => data.values[key];
    const path = (points, closed) => {
      const p = points.map(([x, y, z]) => at(x, y, z));
      const centre = p.reduce((s, q) => s + q[2], 0) / p.length;
      for (let i = 0; i < p.length - (closed ? 0 : 1); i++) {
        const a = p[i], b = p[(i + 1) % p.length];
        const front = closed ? (a[2] + b[2]) / 2 >= centre - 0.01 : true;
        ctx.beginPath();
        ctx.moveTo(a[0], a[1]);
        ctx.lineTo(b[0], b[1]);
        ctx.strokeStyle = tape(1);
        ctx.globalAlpha = front ? 1 : 0.25;
        ctx.lineWidth = front ? 2 : 1;
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
    };
    for (const [key, ring] of Object.entries(data.marks.rings)) if (measured(key)) path(ring, true);
    for (const [key, line] of Object.entries(data.marks.lines)) if (measured(key) && key !== "height") path(line, false);
  }

  function placePins(state) {
    const { data, at, pins, inside, photo } = state;
    if (inside && !photo) { placeOrgans(state); return; }
    for (const pin of pins.children) {
      const key = pin.dataset.key;
      const point = data.marks.points[key];
      if (!point || photo) { pin.hidden = true; continue; }
      const [x, y, z] = at(...point);
      pin.hidden = z < -4 && key !== "height";
      pin.style.left = `${x}px`;
      pin.style.top = `${y}px`;
      pin.classList.toggle("pin-left", x < state.ox);
    }
  }

  // «Inside»: names in two columns beside the body, top to bottom, each with a thin line to its organ.
  function placeOrgans(state) {
    const { data, at, pins, canvas } = state;
    const placed = data.organs.labels.map((label) => ({ label, p: at(...label.at) })).sort((a, b) => a.p[1] - b.p[1]);
    const reach = state.scale * (data.resolved ? data.resolved.chest / 3.2 + 14 : 46);
    const last = { "-1": -Infinity, 1: -Infinity };
    const ctx = canvas.getContext("2d");
    const ink = cssColor(state.frame, "--fig-tape");
    placed.forEach((item, i) => {
      const side = i % 2 ? -1 : 1;
      const y = Math.max(item.p[1], last[side] + 30);
      last[side] = y;
      const x = state.ox + side * reach;
      const pin = [...pins.children].find((node) => node.dataset.key === item.label.key);
      if (!pin) return;
      pin.hidden = false;
      pin.style.left = `${x}px`;
      pin.style.top = `${y}px`;
      pin.classList.toggle("pin-left", side < 0);
      ctx.beginPath();
      ctx.moveTo(item.p[0], item.p[1]);
      ctx.lineTo(x - side * 6, y);
      ctx.strokeStyle = ink(1);
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(item.p[0], item.p[1], 2.5, 0, Math.PI * 2);
      ctx.fillStyle = ink(1);
      ctx.fill();
    });
  }

  // The figure for «About me». data: /api/figure; labels(key) gives a measurement's name; onPin(key) opens it.
  function view(data, { labels, onPin, photo } = {}) {
    const frame = el("div", "body3d");
    const canvas = el("canvas", "body3d-canvas");
    const pins = el("div", "body3d-pins");
    const state = { data, frame, canvas, pins, yaw: 0.35, inside: false, photo: null, aspect: 1.18 };
    frame.append(canvas, pins);
    const fill = () => {
      pins.replaceChildren();
      if (state.inside) {
        for (const label of data.organs.labels) {
          const tag = el("span", "body3d-pin organ", el("b", null, tr(`figure.organs.${label.key}`)));
          tag.dataset.key = label.key;
          pins.append(tag);
        }
        return;
      }
      for (const [key, value] of Object.entries(data.values)) {
        if (!value) continue;
        const text = el("span", null, el("b", null, labels(key)), unitText(value.value, value.unit, key === "height" ? 0 : 1),
          el("small", null, tr("about.pin", { date: fullDay(value.day), source: value.source })));
        const pin = el("button", "body3d-pin", el("i"), text);
        pin.type = "button";
        pin.dataset.key = key;
        pin.setAttribute("aria-label", `${labels(key)}: ${unitText(value.value, value.unit, 1)}, ${tr("about.pin", { date: fullDay(value.day), source: value.source })}`);
        if (onPin) pin.addEventListener("click", () => onPin(key));
        pins.append(pin);
      }
    };
    fill();
    let drag = null;
    canvas.addEventListener("pointerdown", (event) => { drag = { x: event.clientX, yaw: state.yaw }; canvas.setPointerCapture(event.pointerId); });
    canvas.addEventListener("pointermove", (event) => {
      if (!drag) return;
      state.yaw = drag.yaw + (event.clientX - drag.x) / 120;
      draw(state);
    });
    const stop = () => { drag = null; };
    canvas.addEventListener("pointerup", stop);
    canvas.addEventListener("pointercancel", stop);
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", tr("figure.label"));
    views.add(state);
    const observer = new ResizeObserver(() => draw(state));
    observer.observe(frame);
    requestAnimationFrame(() => draw(state));
    return {
      frame,
      setInside(inside) { state.inside = inside; fill(); draw(state); },
      setPhoto(mesh) { state.photo = mesh; state.body = null; draw(state); },
      turn(by) { state.yaw += by; draw(state); },
    };
  }

  return { view };
})();
