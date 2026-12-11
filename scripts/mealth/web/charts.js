// MEALTH page, part 2 of 5: small SVG charts. A time axis, smooth lines with a soft gradient, one hover readout.
// No dependencies; dates and numbers are written in the chosen language (localeTag from base.js).
"use strict";

const Charts = (() => {
  const NS = "http://www.w3.org/2000/svg";
  const DAY = 86400000;
  let uid = 0;

  const monthShort = () => new Intl.DateTimeFormat(localeTag, { month: "short", timeZone: "UTC" });
  const dateLong = () => new Intl.DateTimeFormat(localeTag, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
  const plain = (v) => new Intl.NumberFormat(localeTag, { maximumFractionDigits: 1 }).format(v);

  function node(tag, attrs, parent) {
    const item = document.createElementNS(NS, tag);
    for (const [key, value] of Object.entries(attrs || {})) if (value !== null && value !== undefined) item.setAttribute(key, value);
    if (parent) parent.append(item);
    return item;
  }

  function box(className, text) {
    const item = document.createElement("div");
    item.className = className;
    if (text !== null && text !== undefined) item.textContent = text;
    return item;
  }

  // Monotone cubic interpolation (Fritsch–Carlson): smooth, but never overshoots the data.
  function monotonePath(points) {
    const n = points.length;
    if (!n) return "";
    const move = `M${points[0][0].toFixed(1)},${points[0][1].toFixed(1)}`;
    if (n === 1) return move;
    if (n === 2) return move + `L${points[1][0].toFixed(1)},${points[1][1].toFixed(1)}`;
    const dx = [], slope = [];
    for (let i = 0; i < n - 1; i++) {
      dx[i] = points[i + 1][0] - points[i][0] || 1e-6;
      slope[i] = (points[i + 1][1] - points[i][1]) / dx[i];
    }
    const tangent = [slope[0]];
    for (let i = 1; i < n - 1; i++) tangent[i] = slope[i - 1] * slope[i] <= 0 ? 0 : (slope[i - 1] + slope[i]) / 2;
    tangent[n - 1] = slope[n - 2];
    for (let i = 0; i < n - 1; i++) {
      if (!slope[i]) { tangent[i] = tangent[i + 1] = 0; continue; }
      const a = tangent[i] / slope[i], b = tangent[i + 1] / slope[i], sum = a * a + b * b;
      if (sum > 9) { const k = 3 / Math.sqrt(sum); tangent[i] = k * a * slope[i]; tangent[i + 1] = k * b * slope[i]; }
    }
    let path = move;
    for (let i = 0; i < n - 1; i++) {
      const h = dx[i] / 3, [x0, y0] = points[i], [x1, y1] = points[i + 1];
      path += `C${(x0 + h).toFixed(1)},${(y0 + h * tangent[i]).toFixed(1)} ${(x1 - h).toFixed(1)},` +
        `${(y1 - h * tangent[i + 1]).toFixed(1)} ${x1.toFixed(1)},${y1.toFixed(1)}`;
    }
    return path;
  }

  function niceTicks(low, high, count) {
    const raw = (high - low) / Math.max(1, count);
    const power = 10 ** Math.floor(Math.log10(raw || 1));
    const step = [1, 2, 2.5, 5, 10].map((f) => f * power).find((s) => s >= raw) || raw;
    const ticks = [];
    for (let v = Math.ceil(low / step) * step; v <= high + step * 1e-9; v += step) ticks.push(+v.toFixed(10));
    return ticks;
  }

  // Short spans get day ticks, longer ones months, several years get years.
  function timeTicks(from, to, width) {
    const days = (to - from) / DAY;
    const ticks = [];
    if (days <= 45) {
      const every = Math.max(1, Math.ceil(days / Math.max(2, width / 58)));
      const day = new Intl.DateTimeFormat(localeTag, { day: "numeric", month: "short", timeZone: "UTC" });
      for (let t = Math.ceil(from / DAY) * DAY, i = 0; t <= to; t += DAY, i++) {
        if (i % every === 0) ticks.push({ t, label: day.format(t).replace(".", ""), major: new Date(t).getUTCDate() === 1 });
      }
      return ticks;
    }
    const years = days / 365.25;
    if (years > 2.2) {
      const every = width / years < 34 ? 2 : 1;
      for (let y = new Date(from).getUTCFullYear() + 1; Date.UTC(y, 0, 1) <= to; y++) {
        if (y % every === 0) ticks.push({ t: Date.UTC(y, 0, 1), label: String(y), major: true });
      }
      return ticks;
    }
    const months = days / 30.44;
    const every = Math.max(1, Math.ceil(months / Math.max(2, width / 62)));
    const start = new Date(from), format = monthShort();
    for (let m = start.getUTCMonth() + 1, y = start.getUTCFullYear(); Date.UTC(y, m, 1) <= to; m++) {
      const t = Date.UTC(y, m, 1), month = new Date(t).getUTCMonth();
      if (month % every) continue;
      ticks.push({ t, label: month === 0 ? String(new Date(t).getUTCFullYear()) : format.format(t).replace(".", ""), major: month === 0 });
    }
    return ticks;
  }

  // One floating readout per chart; text lines, the first one bold.
  function tipBox(root) {
    let tip = root.querySelector(":scope > .tc-tip");
    if (!tip) { tip = box("tc-tip"); tip.hidden = true; root.append(tip); }
    return tip;
  }

  function showTip(root, tip, x, y, lines) {
    tip.replaceChildren(...lines.filter(Boolean).map((line, i) => box(i ? "tc-tip-line" : "tc-tip-head", line)));
    tip.hidden = false;
    const width = tip.offsetWidth, rootWidth = root.clientWidth;
    tip.style.left = Math.max(0, Math.min(rootWidth - width, x - width / 2)) + "px";
    tip.style.top = Math.max(-8, y - tip.offsetHeight - 12) + "px";
  }

  const charts = new WeakMap();
  let observer = null; // created on first use, so the script also loads where there is no layout (Node tests)
  function watch(root) {
    if (typeof ResizeObserver === "undefined") return;
    observer = observer || new ResizeObserver((entries) => {
      for (const entry of entries) {
        const chart = charts.get(entry.target);
        if (chart && Math.round(entry.contentRect.width) !== chart.width) draw(entry.target, chart.options);
      }
    });
    observer.observe(root);
  }

  /**
   * series: [{name, color, points: [{t, v, label?}], area, dots ('all'|'last'|'none'), maxGap (days), format(v),
   *   bars (columns from zero, one per point)}]
   * from/to in ms; onPoint(point) is called when a point is clicked; selected is the chosen point's t;
   * average: {value, label} draws the period's mean as a dashed line; onOpen(point) runs on a double click or Enter.
   * band: {low, high} shades a range behind the line (a lab's reference range; either side may be missing), and a point
   * with flag: true gets a ring, for a value outside it.
   * The chart takes the keyboard focus: the arrows, Home and End walk the points of the first series, Escape leaves.
   */
  function timeChart(root, options) {
    root.classList.add("tc");
    charts.set(root, { options, width: -1 });
    watch(root);
    draw(root, options);
  }

  function draw(root, o) {
    const width = Math.round(root.clientWidth);
    charts.set(root, { options: o, width });
    if (!width) return;
    const compact = Boolean(o.compact);
    const height = o.height || (compact ? 92 : 180);
    const margin = { left: o.yAxis === false ? 6 : compact ? 30 : 40, right: compact ? 8 : 14, top: compact ? 8 : 14, bottom: compact ? 18 : 24 };
    const plotW = Math.max(20, width - margin.left - margin.right), plotH = height - margin.top - margin.bottom;
    const from = o.from, to = Math.max(o.to, o.from + DAY);
    const x = (t) => margin.left + (t - from) / (to - from) * plotW;
    const band = o.band && (Number.isFinite(o.band.low) || Number.isFinite(o.band.high)) ? o.band : null;
    const values = o.series.flatMap((s) => s.points.map((p) => p.v)).concat(band ? [band.low, band.high] : []).filter(Number.isFinite);
    let low = o.yMin !== undefined ? o.yMin : Math.min(...values), high = o.yMax !== undefined ? o.yMax : Math.max(...values);
    if (!Number.isFinite(low) || !Number.isFinite(high)) { low = 0; high = 1; }
    if (low === high) { low -= 1; high += 1; }
    const pad = (high - low) * 0.12;
    if (o.yMin === undefined) low -= pad;
    if (o.yMax === undefined) high += pad;
    const y = (v) => margin.top + (1 - (v - low) / (high - low)) * plotH;
    const id = "tc" + (++uid);
    const graph = node("svg", { width, height, viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": o.label || "" });
    const defs = node("defs", {}, graph);
    node("clipPath", { id: id + "c" }, defs).append(node("rect", { x: margin.left - 4, y: 0, width: plotW + 8, height: margin.top + plotH + 2 }));

    const grid = node("g", { class: "tc-grid" }, graph);
    const yTicks = niceTicks(low, high, compact ? 2 : 4).filter((v) => v > low && v < high);
    for (const v of yTicks) {
      node("line", { x1: margin.left, x2: margin.left + plotW, y1: y(v), y2: y(v) }, grid);
      if (o.yAxis !== false) node("text", { x: margin.left - 7, y: y(v) + 3.5, "text-anchor": "end", class: "tc-y" }, grid).textContent = (o.yFormat || plain)(v);
    }
    let lastLabel = -Infinity;
    for (const tick of timeTicks(from, to, plotW)) {
      const px = x(tick.t);
      if (px < margin.left + 2 || px > margin.left + plotW - 2) continue;
      node("line", { x1: px, x2: px, y1: margin.top, y2: margin.top + plotH, class: tick.major ? "major" : "" }, grid);
      if (px - lastLabel < tick.label.length * 6.5 + 8 || px + tick.label.length * 3.3 > width) continue;
      lastLabel = px;
      node("text", { x: px, y: margin.top + plotH + (compact ? 13 : 16), "text-anchor": "middle", class: "tc-x" }, grid).textContent = tick.label;
    }
    node("line", { x1: margin.left, x2: margin.left + plotW, y1: margin.top + plotH, y2: margin.top + plotH, class: "tc-base" }, grid);
    if (band) {
      const top = Number.isFinite(band.high) ? Math.max(margin.top, y(band.high)) : margin.top;
      const bottom = Number.isFinite(band.low) ? Math.min(margin.top + plotH, y(band.low)) : margin.top + plotH;
      if (bottom > top) node("rect", { x: margin.left, y: top, width: plotW, height: bottom - top, class: "tc-band" }, grid);
    }

    const plot = node("g", { "clip-path": `url(#${id}c)` }, graph);
    const drawn = [];
    o.series.forEach((s, index) => {
      const pts = s.points.filter((p) => Number.isFinite(p.v) && p.t >= from - DAY && p.t <= to + DAY).sort((a, b) => a.t - b.t);
      if (!pts.length) return;
      const color = s.color || "var(--tc-accent)";
      const gap = (s.maxGap || Infinity) * DAY;
      const runs = [[]];
      for (const p of pts) {
        const run = runs[runs.length - 1];
        if (run.length && p.t - run[run.length - 1].t > gap) runs.push([p]); else run.push(p);
      }
      if (s.bars) {
        const gaps = pts.slice(1).map((p, i) => x(p.t) - x(pts[i].t)).filter((g) => g > 0);
        const wide = Math.max(3, Math.min(28, (gaps.length ? Math.min(...gaps) : plotW / 8) * 0.62));
        const zero = y(Math.max(low, Math.min(high, 0)));
        for (const p of pts) {
          const top = Math.min(y(p.v), zero), tall = Math.max(1, Math.abs(zero - y(p.v)));
          node("rect", { x: (x(p.t) - wide / 2).toFixed(1), y: top.toFixed(1), width: wide.toFixed(1), height: tall.toFixed(1), rx: Math.min(4, wide / 3),
            fill: color, class: p.open ? "tc-bar open" : "tc-bar" }, plot);
        }
        drawn.push({ series: s, points: pts, color });
        return;
      }
      if (s.area !== false) {
        const gradient = node("linearGradient", { id: id + "g" + index, x1: 0, x2: 0, y1: 0, y2: 1 }, defs);
        node("stop", { offset: "0%", "stop-color": color, "stop-opacity": compact ? 0.16 : 0.22 }, gradient);
        node("stop", { offset: "100%", "stop-color": color, "stop-opacity": 0 }, gradient);
        for (const run of runs) {
          if (run.length < 2) continue;
          const coords = run.map((p) => [x(p.t), y(p.v)]), bottom = margin.top + plotH;
          node("path", { d: monotonePath(coords) + `L${coords[coords.length - 1][0]},${bottom}L${coords[0][0]},${bottom}Z`,
            fill: `url(#${id}g${index})`, class: "tc-area" }, plot);
        }
      }
      for (const run of runs) {
        if (run.length < 2) continue;
        node("path", { d: monotonePath(run.map((p) => [x(p.t), y(p.v)])), stroke: color, class: "tc-line" }, plot);
      }
      const dots = s.dots || (pts.length <= 40 ? "all" : "last");
      pts.forEach((p, i) => {
        const last = i === pts.length - 1;
        const alone = runs.some((run) => run.length === 1 && run[0] === p);
        if (!alone && (dots === "none" || (dots === "last" && !last))) return;
        if (last) node("circle", { cx: x(p.t), cy: y(p.v), r: compact ? 6 : 8, fill: color, class: "tc-halo" }, plot);
        node("circle", { cx: x(p.t), cy: y(p.v), r: last ? (compact ? 3.2 : 4) : compact ? 2.2 : 2.8, stroke: color, class: "tc-dot" }, plot);
        if (p.flag) node("circle", { cx: x(p.t), cy: y(p.v), r: compact ? 5 : 7, class: "tc-flag" }, plot);
      });
      if (index === 0 && o.selected !== undefined && o.selected !== null) {
        const chosen = pts.find((p) => p.t === o.selected);
        if (chosen) node("circle", { cx: x(chosen.t), cy: y(chosen.v), r: compact ? 6 : 8, stroke: color, class: "tc-chosen" }, plot);
      }
      drawn.push({ series: s, points: pts, color });
    });

    if (o.average && Number.isFinite(o.average.value) && o.average.value > low && o.average.value < high) {
      const level = y(o.average.value);
      node("line", { x1: margin.left, x2: margin.left + plotW, y1: level, y2: level, class: "tc-mean" }, graph);
      if (o.average.label) {
        node("text", { x: margin.left + plotW - 2, y: level - 6 < margin.top + 8 ? level + 13 : level - 6, "text-anchor": "end",
          class: "tc-mean-label" }, graph).textContent = o.average.label;
      }
    }

    const cross = node("line", { class: "tc-cross", y1: margin.top, y2: margin.top + plotH, visibility: "hidden" }, graph);
    const marker = node("circle", { class: "tc-marker", r: 5, visibility: "hidden" }, graph);
    const old = root.querySelector(":scope > svg");
    if (old) old.remove();
    root.prepend(graph);
    const tip = tipBox(root);
    tip.hidden = true;
    let target = null;
    const hide = () => {
      tip.hidden = true; cross.setAttribute("visibility", "hidden"); marker.setAttribute("visibility", "hidden"); target = null;
      graph.classList.remove("pointing");
    };
    const point = (p, d, above) => {
      target = p;
      graph.classList.toggle("pointing", Boolean(o.onPoint));
      cross.setAttribute("x1", x(p.t)); cross.setAttribute("x2", x(p.t)); cross.setAttribute("visibility", "visible");
      marker.setAttribute("cx", x(p.t)); marker.setAttribute("cy", y(p.v)); marker.setAttribute("stroke", d.color);
      marker.setAttribute("visibility", "visible");
      const format = d.series.format || plain;
      const lines = [format(p.v), p.date || dateLong().format(p.t), p.label];
      // Other series at the same moment (eaten beside spent) join the readout.
      for (const other of drawn) {
        if (other === d) continue;
        const same = other.points.find((q) => q.t === p.t);
        if (same) lines.push(`${other.series.name ? other.series.name + ": " : ""}${(other.series.format || plain)(same.v)}`);
      }
      // Above the higher of the point and the pointer, so the readout never covers the pointer.
      showTip(root, tip, x(p.t), Math.min(y(p.v), above === undefined ? y(p.v) : above), lines);
      graph.setAttribute("aria-valuetext", lines.filter(Boolean).join(", "));
    };
    graph.addEventListener("pointerleave", () => { if (document.activeElement !== graph) hide(); });
    graph.addEventListener("pointermove", (event) => {
      const area = graph.getBoundingClientRect(), px = event.clientX - area.left, py = event.clientY - area.top;
      let best = null;
      for (const d of drawn) {
        for (const p of d.points) {
          const dist = Math.abs(x(p.t) - px);
          if (!best || dist < best.dist) best = { dist, p, d };
        }
      }
      if (!best || best.dist > Math.max(40, plotW / 6)) { hide(); return; }
      point(best.p, best.d, py);
    });
    graph.addEventListener("click", () => { if (target && o.onPoint) o.onPoint(target); });
    graph.addEventListener("dblclick", () => { if (target && o.onOpen) o.onOpen(target); });
    // The keyboard walks the first series; its readout is the same one the pointer gets.
    const walk = drawn[0];
    if (walk && walk.points.length) {
      graph.setAttribute("tabindex", "0");
      graph.setAttribute("role", "slider");
      graph.setAttribute("aria-valuemin", "1");
      graph.setAttribute("aria-valuemax", String(walk.points.length));
      let index = walk.points.length - 1;
      const at = (i) => { index = Math.max(0, Math.min(walk.points.length - 1, i)); graph.setAttribute("aria-valuenow", String(index + 1)); point(walk.points[index], walk); };
      graph.addEventListener("focus", () => at(index));
      graph.addEventListener("blur", hide);
      graph.addEventListener("keydown", (event) => {
        const keys = { ArrowLeft: index - 1, ArrowDown: index - 1, ArrowRight: index + 1, ArrowUp: index + 1, Home: 0, End: walk.points.length - 1 };
        if (event.key in keys) at(keys[event.key]);
        else if (event.key === "Enter" && target) (o.onOpen || o.onPoint || (() => {}))(target);
        else if (event.key === " " && target && o.onPoint) o.onPoint(target);
        else if (event.key === "Escape") { hide(); graph.blur(); }
        else return;
        event.preventDefault();
      });
    }
  }

  // The headline for a period: the mean of the days with data.
  function periodSummary(values) {
    const total = values.reduce((sum, value) => sum + value, 0);
    return { value: total / values.length, days: values.length, low: Math.min(...values), high: Math.max(...values) };
  }

  function median(values) {
    const sorted = values.filter(Number.isFinite).sort((a, b) => a - b);
    if (!sorted.length) return null;
    const mid = sorted.length / 2;
    return sorted.length % 2 ? sorted[Math.floor(mid)] : (sorted[mid - 1] + sorted[mid]) / 2;
  }

  return { timeChart, periodSummary, median, monotonePath, DAY };
})();
