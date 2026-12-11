// MEALTH page, part 5 of 6: «About me», «Body» and the three record pages («Overview», «Medical record», «Labs»).
// They read the state app.js loads (summaryData, pulseState, recordsData); every number keeps its source and date.
"use strict";

// ——— Small stats in the About card: a line icon, a light number with a small unit, an optional sparkline ———
const ICONS = {
  ruler: "M3 13 13 3l2 2L5 15zM6 10l1.5 1.5M8 8l1.5 1.5M10 6l1.5 1.5",
  tape: "M9 4.5c3.6 0 6 1.6 6 3.5S12.6 11.5 9 11.5 3 9.9 3 8s2.4-3.5 6-3.5zM15 8v4.5H9M11 12.5v-1.5M13 12.5v-1.5",
  scale: "M3 6h12l-1.5 9h-9zM6.5 9.5a2.5 2.5 0 0 1 5 0",
  gauge: "M3.5 12a5.5 5.5 0 1 1 11 0M9 12l2.5-3",
  drop: "M9 2.5s4.5 4.8 4.5 8a4.5 4.5 0 0 1-9 0c0-3.2 4.5-8 4.5-8z",
  heart: "M9 15s-5.5-3.4-5.5-7.2A3 3 0 0 1 9 6a3 3 0 0 1 5.5 1.8C14.5 11.6 9 15 9 15z",
  beats: "M2.5 9.5h3l1.5-4 2.5 8 2-6 1 2h3",
  steps: "M5.5 3c1.3 0 2 1.4 2 3.2S6.8 9.5 5.5 9.5 3.5 8 3.5 6.2 4.2 3 5.5 3zM4 11.5h3M12.5 6.5c1.3 0 2 1.4 2 3.2s-.7 3.3-2 3.3-2-1.5-2-3.3.7-3.2 2-3.2zM11 15h3",
  flame: "M9 15.5a4 4 0 0 1-4-4c0-2.6 2.2-3.8 2.5-6.5 1.8 1.2 2.4 2.6 2.2 4 .9-.4 1.5-1.2 1.6-2 1.2 1.1 1.7 2.6 1.7 4.5a4 4 0 0 1-4 4z",
  moon: "M13.5 11.5A5.5 5.5 0 0 1 6.5 4.5a5.5 5.5 0 1 0 7 7z",
  plate: "M9 4a5 5 0 1 0 0 10A5 5 0 0 0 9 4zM9 7.2a1.8 1.8 0 1 0 0 3.6 1.8 1.8 0 0 0 0-3.6z",
  calendar: "M3.5 4.5h11v10h-11zM3.5 7.5h11M6.5 3v3M11.5 3v3",
  pill: "M4.6 13.4a2.8 2.8 0 0 1 0-4l4-4a2.8 2.8 0 0 1 4 4l-4 4a2.8 2.8 0 0 1-4 0zM6.6 7.4l4 4",
  flask: "M7 3h4M7.5 3v4.5L4 14h10l-3.5-6.5V3",
  folder: "M2.5 5.5h5l1.5 1.5h6.5v7.5h-13z",
};

function statIcon(name) {
  const icon = svg("svg", { viewBox: "0 0 18 18", "aria-hidden": "true", class: "stat-icon" });
  icon.append(svg("path", { d: ICONS[name] || ICONS.gauge }));
  return icon;
}

function statSpark(points) {
  const list = (points || []).filter((p) => Number.isFinite(p.value));
  if (list.length < 2) return null;
  const values = list.map((p) => p.value);
  const low = Math.min(...values), high = Math.max(...values), range = high - low || 1;
  const coords = list.map((p, i) => [(i / (list.length - 1) * 34).toFixed(1), (9 - (p.value - low) / range * 7).toFixed(1)]);
  const line = svg("svg", { viewBox: "-2 0 39 11", "aria-hidden": "true", class: "stat-spark" });
  const [x, y] = coords[coords.length - 1];
  line.append(svg("polyline", { points: coords.map((c) => c.join(",")).join(" ") }), svg("circle", { cx: x, cy: y, r: 1.7 }));
  return line;
}

// A value as [[number, unit], …], so «7 h 12 min» keeps its numbers large and its units small.
function valueParts(card, value = card.value) {
  if (card.metric === "sleep_minutes" || card.metric === "sleep_need") {
    const total = Math.round(value), h = Math.floor(total / 60), m = total % 60;
    return [[num(h), tr("units.spanHours", { h: "" }).trim()], [num(m), tr("units.spanMinutes", { m: "" }).trim()]];
  }
  if (card.unit === "clock") return [[clock(value), ""]];
  return [unitParts(value, card.unit, card.decimals)];
}

function stat(item) {
  const node = el(item.href ? "a" : "div", "stat");
  if (item.href) node.href = item.href;
  if (item.title) node.title = item.title;
  if (item.tone) node.dataset.tone = item.tone;
  if (item.beat > 0) { node.dataset.beat = ""; node.style.setProperty("--bpm", String(item.beat)); }
  if (item.id) node.id = item.id;
  const value = el("span", "stat-value");
  if (!item.parts) value.append(el("span", "stat-number", "—"));
  else item.parts.forEach(([big, small]) => { value.append(el("span", "stat-number", big)); if (small) value.append(el("span", "stat-unit", small)); });
  const line = item.spark ? statSpark(item.spark) : null;
  if (line) value.append(line);
  node.append(el("span", "stat-label", statIcon(item.icon), el("span", "stat-name", item.label)), value);
  if (item.note) node.append(el("span", "stat-note", item.note));
  return node;
}

function statSection(title, items, variant) {
  const list = items.filter(Boolean);
  if (!list.length) return null;
  return el("section", variant ? `stat-section ${variant}` : "stat-section", el("h2", null, title), el("div", "stat-grid", ...list.map(stat)));
}

const cardsByMetric = () => Object.fromEntries(((summaryData && summaryData.cards) || []).map((card) => [card.metric, card]));

// Whole years from a birth date (YYYY-MM-DD) or a birth year, on the person's own today.
function ageOn(born, day) {
  if (!born || !day) return null;
  const [y, m, d] = born.split("-").map(Number), [ty, tm, td] = day.split("-").map(Number);
  if (!m) return ty - y;
  return ty - y - (tm < m || (tm === m && td < d) ? 1 : 0);
}

// A stat from a summary card: its label, value, sparkline and where it leads.
function cardStat(card, icon, href, extra = {}) {
  if (!card) return null;
  return { label: card.label, icon, parts: valueParts(card), spark: card.spark, href,
    title: `${card.source} · ${fullDay(card.day)}`,
    note: card.day === today ? null : relDay(card.day) + (card.summed && unfinished(card) ? ` · ${tr("app.partial")}` : ""), ...extra };
}

// ——— «About me»: the 3D figure on the left, one glass card of current numbers on the right ———
let figureData = null, aboutNumbers = null, figureView = null, figureInside = false;
const TAPE_ABOUT = ["chest", "waist", "hips", "foot_length", "sleeve", "inseam"];

async function loadFigure() {
  if (!figureData) {
    [figureData, aboutNumbers] = await Promise.all([readJSON("/api/figure").catch(() => null),
      readJSON("/api/about").then((r) => r.numbers).catch(() => [])]);
  }
  return figureData;
}

function forgetFigure() { figureData = null; aboutNumbers = null; tune = null; }

// A number from /api/about in words: its label and its value with the unit, in the page's language.
function numberLabel(item) {
  if (item.group === "about") return tr(`share.${item.metric}`);
  if (item.group === "health") return tr(`share.health.${item.metric}`);
  if (["heartbeats", "breaths", "blood"].includes(item.metric)) return tr(`about.${item.metric}`);
  return tr(`metrics.${item.metric}`);
}

function numberValue(item) {
  if (item.metric === "name") return item.value;
  if (item.metric === "age") { const age = ageOn(item.value, today); return age === null ? "—" : tr("units.years", { count: age }); }
  if (item.metric === "blood") return new Intl.NumberFormat(localeTag, { style: "unit", unit: "liter", unitDisplay: "short", maximumFractionDigits: 0 }).format(item.value);
  if (item.unit === "beats" || item.unit === "breaths") return num(item.value, 0);
  if (item.metric === "sleep_minutes") return hoursText(item.value);
  const digits = Number.isInteger(item.value) ? 0 : 1;
  return unitText(item.value, item.unit || "", digits);
}

const TUNE_KEYS = ["height", "weight", "body_fat", "chest", "waist", "hips", "neck", "shoulder_width", "upper_arm", "thigh", "calf",
  "foot_length", "sleeve", "inseam"];
const tuneUnit = (key) => (key === "weight" ? "kg" : key === "body_fat" ? "%" : "cm");
let tuneOpen = false, tune = null;

function figureParams(data) {
  return Body3D.resolve(data.measured || {}, tune.overrides, tune.base, tune.build);
}

function figurePin(data, key) {
  const row = (data.measured || {})[key], manual = tune.overrides[key];
  const title = tr(`metrics.${key}`);
  if (typeof manual === "number") return { title, value: unitText(manual, tuneUnit(key), 1), note: tr("figure.tune.manualShort") };
  if (!row || key === "weight" || key === "body_fat") return null;
  return { title, value: unitText(row.value, row.unit || "cm", key === "height" ? 0 : 1), note: tr("about.pin", { date: fullDay(row.day), source: row.source }) };
}

function figureStage(cards) {
  const stage = el("div", "about-stage");
  const holder = el("div", "figure-view");
  const note = el("p", "figure-note");
  stage.append(holder, note);
  const data = figureData;
  if (!data || !data.measured) {  // the plain drawing from before, when the 3D figure cannot be had
    const { frame, measured } = Figure.view(cards, (key) => { location.hash = `body/${key}`; });
    holder.append(frame);
    note.textContent = measured.length ? tr("about.figureNote") : tr("about.figureEmpty");
    return stage;
  }
  if (!tune) tune = { base: data.base, build: data.build || 0, overrides: { ...(data.overrides || {}) } };
  const photos = data.photos || {};
  const usePhoto = photos.show === "photos" && data.photo_mesh;
  figureView = Body3D.view({ params: figureParams(data), pin: (key) => figurePin(data, key), onPin: (key) => { location.hash = `body/${key}`; } });
  if (usePhoto) figureView.setPhoto(data.photo_mesh);
  const toggle = el("div", "segmented figure-toggle");
  toggle.setAttribute("role", "group");
  const plainNote = () => (usePhoto ? tr("about.figurePhotos") : Object.keys(data.measured).length ? tr("about.figureNote") : tr("about.figureEmpty"));
  for (const [inside, key] of [[false, "about.outside"], [true, "about.inside"]]) {
    const button = el("button", inside === figureInside ? "chosen" : null, tr(key));
    button.type = "button";
    button.setAttribute("aria-pressed", String(inside === figureInside));
    button.disabled = Boolean(usePhoto) && inside;
    button.addEventListener("click", () => {
      figureInside = inside;
      figureView.setInside(inside);
      for (const b of toggle.children) { b.classList.toggle("chosen", b === button); b.setAttribute("aria-pressed", String(b === button)); }
      note.textContent = inside ? tr("about.insideNote") : plainNote();
    });
    toggle.append(button);
  }
  if (figureInside && !usePhoto) figureView.setInside(true);
  holder.append(toggle, figureView.frame);
  note.textContent = figureInside ? tr("about.insideNote") : plainNote();
  if (!usePhoto) {
    const open = el("button", tuneOpen ? "button quiet tune-open chosen" : "button quiet tune-open", tr("figure.tune.open"));
    open.type = "button";
    open.setAttribute("aria-expanded", String(tuneOpen));
    const panel = tunePanel(data);
    panel.hidden = !tuneOpen;
    open.addEventListener("click", () => {
      tuneOpen = !tuneOpen;
      panel.hidden = !tuneOpen;
      open.classList.toggle("chosen", tuneOpen);
      open.setAttribute("aria-expanded", String(tuneOpen));
    });
    holder.append(panel);
    stage.append(el("div", "figure-actions", open));
  }
  stage.append(photoOffer(photos));
  return stage;
}

// «Tune the figure»: every number the body is built from, with where it comes from. Dragging changes only the drawing;
// «Save as measurement» writes real measurements like `body add`; «Save the look» keeps a figure preference.
function tunePanel(data) {
  const panel = el("aside", "tune-panel");
  const said = el("p", "tune-said");
  said.setAttribute("role", "status");
  const rows = {};
  const update = () => {
    const params = figureParams(data);
    figureView.setParams(params);
    for (const key of TUNE_KEYS) {
      const row = rows[key], value = params.values[key], state = params.state[key], measured = data.measured[key];
      row.number.textContent = unitText(value, tuneUnit(key), key === "height" ? 0 : 1);
      if (document.activeElement !== row.slider) row.slider.value = String(Math.round(value * 10) / 10);
      row.flag.className = `tune-flag flag-${state}`;
      row.flag.textContent = state === "measured" ? tr("figure.tune.measured", { date: shortDay(measured.day), source: measured.source })
        : state === "manual" ? tr("figure.tune.manual") + (measured ? ` · ${tr("figure.tune.wasMeasured", { value: unitText(measured.value, tuneUnit(key), 1) })}` : "")
          : tr("figure.tune.estimated");
    }
    build.value = String(tune.build);
    for (const b of bases.children) b.classList.toggle("chosen", b.dataset.base === tune.base);
  };
  const bases = el("div", "segmented tune-bases");
  for (const base of ["female", "male", "neutral"]) {
    const b = el("button", null, tr(`about.bases.${base}`));
    b.type = "button";
    b.dataset.base = base;
    b.addEventListener("click", () => { tune.base = base; update(); });
    bases.append(b);
  }
  const build = el("input", "tune-slider");
  Object.assign(build, { type: "range", min: "-1", max: "1", step: "0.1" });
  build.addEventListener("input", () => { tune.build = Number(build.value); update(); });
  const list = el("div", "tune-list");
  for (const key of TUNE_KEYS) {
    const [low, high] = Body3D.RANGES[key];
    const slider = el("input", "tune-slider");
    Object.assign(slider, { type: "range", min: String(low), max: String(high), step: key === "height" ? "1" : "0.5" });
    slider.setAttribute("aria-label", tr(`metrics.${key}`));
    slider.addEventListener("input", () => { tune.overrides[key] = Number(slider.value); update(); });
    const number = el("strong", "tune-number"), flag = el("small", "tune-flag");
    rows[key] = { slider, number, flag };
    list.append(el("div", "tune-row", el("div", "tune-head", el("span", null, tr(`metrics.${key}`)), number), slider, flag));
  }
  const send = async (values, message) => {
    try { await postJSON("/api/figure/settings", values); said.textContent = message; } catch (_) { said.textContent = tr("figure.tune.notSaved"); }
  };
  const asMeasure = el("button", "button", tr("figure.tune.saveMeasure"));
  asMeasure.type = "button";
  asMeasure.addEventListener("click", async () => {
    const values = {};
    for (const key of data.savable || []) if (typeof tune.overrides[key] === "number") values[key] = tune.overrides[key];
    if (!Object.keys(values).length) { said.textContent = tr("figure.tune.nothingToSave"); return; }
    try {
      await postJSON("/api/body/add", { day: today, source: tr("figure.tune.source"), values });
      for (const key of Object.keys(values)) delete tune.overrides[key];
      await postJSON("/api/figure/settings", { overrides: tune.overrides });
      said.textContent = tr("figure.tune.savedMeasure", { count: Object.keys(values).length });
      tune = null;
      forgetFigure();
      historyCache.clear();
      await loadData();
      renderAbout();
    } catch (_) { said.textContent = tr("figure.tune.notSaved"); }
  });
  const asLook = el("button", "button quiet", tr("figure.tune.saveView"));
  asLook.type = "button";
  asLook.addEventListener("click", () => send({ base: tune.base, build: tune.build, overrides: tune.overrides }, tr("figure.tune.viewSaved")));
  const reset = el("button", "button quiet", tr("figure.tune.reset"));
  reset.type = "button";
  reset.addEventListener("click", () => {
    tune.overrides = {};
    tune.build = 0;
    update();
    send({ build: 0, overrides: {} }, tr("figure.tune.resetDone"));
  });
  panel.append(el("h2", null, tr("figure.tune.title")), el("p", "card-detail", tr("figure.tune.lede")),
    el("div", "tune-row", el("div", "tune-head", el("span", null, tr("about.base"))), bases),
    el("div", "tune-row", el("div", "tune-head", el("span", null, tr("figure.tune.build")), el("small", null, tr("figure.tune.buildHint"))), build),
    list, el("p", "tune-note", tr("figure.tune.weightNote")), el("div", "tune-actions", asMeasure, asLook, reset), said);
  requestAnimationFrame(update);
  return panel;
}

// The optional model from photos: how to take them, whether this Mac can, and the switch between the two figures.
function photoOffer(photos) {
  const box = el("details", "photo-offer");
  box.append(el("summary", null, tr("about.photoTitle")), el("p", "card-detail", tr("about.photoText")));
  const support = photos.support || {};
  if (!support.ok) box.append(el("p", "photo-state", tr(`about.photoUnsupported.${support.reason || "not_mac"}`)));
  else if (photos.state === "running") box.append(el("p", "photo-state", tr("about.photoRunning", { percent: Math.round((photos.fraction || 0) * 100) })));
  else if (photos.state === "failed") box.append(el("p", "photo-state", tr("about.photoFailed", { message: photos.message || "" })));
  box.append(el("ol", "photo-how", ...(trList("about.photoHow")).map((line) => el("li", null, line))));
  if (photos.model) {
    const show = photos.show === "photos" ? "measurements" : "photos";
    const button = el("button", "button quiet", tr(show === "photos" ? "about.showPhotos" : "about.showMeasures"));
    button.type = "button";
    button.addEventListener("click", async () => { await postJSON("/api/figure/settings", { show }).catch(() => null); forgetFigure(); renderAbout(); });
    box.append(button);
  }
  if (photos.state === "running") box.open = true;
  return box;
}

async function renderAbout() {
  const data = summaryData, view = $("view-about");
  if (!data) return;
  await loadFigure();
  if (summaryData !== data) return;
  const cards = cardsByMetric(), profile = data.profile || {};
  const stage = figureStage(cards);
  const numbers = aboutNumbers || [];
  const byKey = Object.fromEntries(numbers.map((item) => [item.key, item]));

  const age = ageOn(profile.born, today);
  const status = el("p", "about-status", age !== null && age >= 0 ? tr("about.status", { age: tr("units.years", { count: age }), date: longDay(today) }) : longDay(today));
  const card = el("aside", "about-card", el("p", "about-kicker", tr("about.kicker")), el("h1", null, profile.name || tr("about.title")), status);

  if (!data.cards.length) {
    const go = el("a", "button", tr("app.emptyButton"));
    go.href = "#agent";
    card.append(el("section", "stat-section", el("h2", null, tr("app.emptyTitle")), el("p", "stat-empty", tr("app.emptyText")), go));
    view.replaceChildren(el("section", "about", stage, card));
    return;
  }

  // Body: the BMI is the scale's when it sends one, otherwise counted here from the latest height and weight.
  let bmi = cardStat(cards.bmi, "gauge", "#body/bmi");
  if (!bmi && cards.height && cards.weight) {
    const value = cards.weight.value / (cards.height.value / 100) ** 2;
    bmi = { label: tr("metrics.bmi"), icon: "gauge", parts: [[num(value, 1), ""]], href: "#body/weight", note: tr("about.bmiNote") };
  }
  const bodyItems = [cardStat(cards.height, "ruler", "#body/height"), cardStat(cards.weight, "scale", "#body/weight"), bmi,
    cardStat(cards.body_fat, "drop", "#body/body_fat")];
  const tapeItems = TAPE_ABOUT.map((key) => cardStat(cards[key], "tape", `#body/${key}`, { spark: null, note: null }));

  // Today, live: the pulse beats at its own rate; heartbeats, breaths and blood are counted here and say so.
  const live = pulseState.live;
  const resting = cards.resting_hr || cards.lowest_hr_night;
  const fresh = (c) => c && c.day >= addDays(today, -1);
  const counted = (key, icon) => {
    const item = byKey[`live.${key}`];
    return item ? { label: tr(`about.${key}`), icon, parts: [[numberValue(item), ""]], href: "#charts/heart",
      note: tr("sources.kinds.calculated"), title: tr(`sources.from.${item.source_key}`) } : null;
  };
  const liveItems = [
    live ? { label: tr("about.pulseNow"), icon: "heart", tone: "heart", beat: pulseState.bpm, id: "about-pulse",
      parts: [[whole(pulseState.bpm), tr("units.bpmWord")]], href: "#charts/heart", title: `${pulseState.source} · ${tr("app.now")}` } : null,
    resting ? cardStat(resting, "beats", "#charts/heart", { tone: live ? null : "heart", beat: live ? 0 : resting.value }) : null,
    fresh(cards.steps) ? cardStat(cards.steps, "steps", "#charts/activity") : null,
    fresh(cards.active_kcal) ? cardStat(cards.active_kcal, "flame", "#charts/activity") : null,
    counted("heartbeats", "beats"), counted("breaths", "drop"), counted("blood", "heart"),
  ].filter(Boolean).slice(0, 7);

  const sleep = cards.sleep_minutes;
  const week = sleep ? sleep.spark.filter((p) => p.day > addDays(today, -8)).map((p) => p.value) : [];
  const sleepItems = [
    sleep ? { ...cardStat(sleep, "moon", "#charts/sleep"), label: tr("about.lastNight") } : null,
    week.length >= 3 ? { label: tr("about.week"), icon: "moon", href: "#charts/sleep",
      parts: valueParts(sleep, week.reduce((a, b) => a + b, 0) / week.length) } : null,
    cardStat(cards.sleep_score, "gauge", "#charts/sleep"),
    cardStat(cards.hrv_rmssd || cards.hrv_night, "beats", "#charts/heart"),
  ];
  const emptySection = (title, text) => el("section", "stat-section", el("h2", null, title), el("p", "stat-empty", text));

  card.append(...[statSection(tr("about.sections.body"), bodyItems), statSection(tr("about.sections.tape"), tapeItems, "tape-stats"),
    statSection(tr("about.sections.live"), liveItems, "tri-stats") || emptySection(tr("about.sections.live"), tr("about.liveEmpty")),
    statSection(tr("about.sections.sleep"), sleepItems) || emptySection(tr("about.sections.sleep"), tr("about.sleepEmpty"))].filter(Boolean));

  const fetched = (data.sources || []).map((s) => s.fetched_at).filter(Boolean).sort().pop();
  const foot = el("div", "about-foot");
  if (fetched) foot.append(el("span", "stats-updated", tr("about.updated", { time: `${relDay(new Date(fetched).toLocaleDateString("en-CA", { timeZone: zone }))}, ${fmtTime(fetched)}` })));
  const links = el("nav", "about-links");
  const action = (key, run) => { const b = el("button", "corner-link", tr(key)); b.type = "button"; b.addEventListener("click", run); return b; };
  const download = el("a", "corner-link", tr("about.download"));
  const photoShown = figureData && figureData.photos && figureData.photos.show === "photos" && figureData.photo_mesh;
  download.href = photoShown ? "/api/figure/model" : "#about";
  download.setAttribute("download", photoShown ? "" : `mealth-figure-${today}.glb`);
  if (!photoShown) download.addEventListener("click", (event) => {  // the shape on screen, tuned or not, as GLB
    event.preventDefault();
    if (!figureView) return;
    const link = el("a");
    link.href = URL.createObjectURL(new Blob([figureView.glb()], { type: "model/gltf-binary" }));
    link.download = `mealth-figure-${today}.glb`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 4000);
  });
  links.append(action("about.share", () => openShare(numbers, profile)), el("span", "dot-sep", "·"),
    action("about.sources", () => openSources(numbers)), el("span", "dot-sep", "·"), download);
  const more = el("nav", "about-links small");
  for (const [href, key] of [["#charts", "about.linkCharts"], ["#body", "about.linkBody"], ["#agent", "about.linkAgent"]]) {
    const link = el("a", "corner-link", tr(key), " →");
    link.href = href;
    more.append(link);
  }
  card.append(foot, links, more);
  view.replaceChildren(el("section", "about", stage, card));
}

// «Where the numbers come from»: every number on the page with its source, its date and how it came about.
function openSources(numbers) {
  const groups = ["about", "body", "tape", "live", "sleep", "health"];
  const parts = [el("p", "card-detail", tr("sources.lede"))];
  for (const group of groups) {
    const items = numbers.filter((item) => item.group === group);
    if (!items.length) continue;
    const table = el("div", "sources-list");
    for (const item of items) {
      table.append(el("div", "sources-row", el("span", "sources-name", numberLabel(item), item.medical ? el("small", "sources-medical", tr("share.medical")) : null),
        el("strong", null, numberValue(item)),
        el("span", "sources-meta", `${item.source_key ? tr(`sources.from.${item.source_key}`) : item.source || "—"} · ${item.day ? fullDay(item.day) : tr("sources.noDate")}`),
        el("span", `sources-kind kind-${item.kind}`, tr(`sources.kinds.${item.kind}`))));
    }
    parts.push(el("h3", "group-title", tr(`share.groups.${group}`)), table);
  }
  showDialog(tr("sources.title"), ...parts);
}

// «Share»: a picture made in the page from the chosen numbers. Medical numbers, weight and measurements start off.
const shareChoice = {};

function openShare(numbers, profile) {
  const chosen = (item) => (item.key in shareChoice ? shareChoice[item.key] : item.share);
  const preview = el("canvas", "share-canvas");
  const picks = el("div", "share-picks");
  const groups = ["about", "body", "tape", "live", "sleep", "health"];
  const redraw = () => drawShareCard(preview, numbers.filter(chosen), profile);
  for (const group of groups) {
    const items = numbers.filter((item) => item.group === group);
    if (!items.length) continue;
    const box = el("fieldset", "share-group", el("legend", null, tr(`share.groups.${group}`)));
    for (const item of items) {
      const input = el("input");
      input.type = "checkbox";
      input.checked = chosen(item);
      input.dataset.key = item.key;
      input.addEventListener("change", () => { shareChoice[item.key] = input.checked; redraw(); });
      box.append(el("label", item.medical ? "share-pick medical" : "share-pick", input, el("span", null, numberLabel(item)),
        el("small", null, numberValue(item))));
    }
    picks.append(box);
  }
  const save = el("button", "button", tr("share.save"));
  save.type = "button";
  save.addEventListener("click", () => {
    const link = el("a");
    link.href = preview.toDataURL("image/png");
    link.download = `mealth-${today}.png`;
    link.click();
  });
  const actions = el("div", "share-actions", save);
  if (navigator.canShare) {
    const share = el("button", "button quiet", tr("share.shareSheet"));
    share.type = "button";
    share.addEventListener("click", () => preview.toBlob(async (blob) => {
      const file = new File([blob], `mealth-${today}.png`, { type: "image/png" });
      if (navigator.canShare({ files: [file] })) await navigator.share({ files: [file] }).catch(() => null);
    }));
    actions.append(share);
  }
  showDialog(tr("share.title"), el("p", "card-detail", tr("share.lede")),
    el("div", "share-layout", picks, el("div", "share-preview", el("p", "kicker", tr("share.preview")), preview, actions)));
  redraw();
}

function drawShareCard(canvas, items, profile) {
  const style = getComputedStyle(document.documentElement);
  const color = (name, fallback) => `rgb(${(style.getPropertyValue(name).trim() || fallback)})`;
  const W = 1080, pad = 72;
  const rows = items.filter((item) => item.group !== "about");
  const H = Math.max(720, 360 + Math.ceil(rows.length / 2) * 150);
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d");
  const fill = ctx.createLinearGradient(0, 0, W, H);
  fill.addColorStop(0, color("--share-top", "232,238,255"));
  fill.addColorStop(1, color("--share-bottom", "250,240,250"));
  ctx.fillStyle = fill;
  ctx.fillRect(0, 0, W, H);
  const font = getComputedStyle(document.body).fontFamily;
  const ink = color("--share-ink", "20,24,40"), soft = color("--share-soft", "90,96,120");
  const name = items.find((item) => item.metric === "name"), age = items.find((item) => item.metric === "age");
  ctx.fillStyle = ink;
  ctx.font = `300 76px ${font}`;
  ctx.fillText(name ? name.value : tr("about.title"), pad, 150);
  ctx.fillStyle = soft;
  ctx.font = `400 34px ${font}`;
  ctx.fillText([age ? numberValue(age) : null, longDay(today)].filter(Boolean).join(" · "), pad, 210);
  rows.forEach((item, i) => {
    const x = pad + (i % 2) * (W - pad * 2) / 2, y = 320 + Math.floor(i / 2) * 150;
    ctx.fillStyle = soft;
    ctx.font = `400 28px ${font}`;
    ctx.fillText(numberLabel(item), x, y);
    ctx.fillStyle = ink;
    ctx.font = `500 54px ${font}`;
    ctx.fillText(numberValue(item), x, y + 62);
  });
  ctx.fillStyle = soft;
  ctx.font = `400 24px ${font}`;
  ctx.fillText(tr("share.footer"), pad, H - pad / 1.5);
}

// Only the beating number changes every two seconds; the rest of the card stays as it is.
function updateAboutPulse() {
  const item = $("about-pulse");
  if (!item || !pulseState.live) return;
  item.style.setProperty("--bpm", String(pulseState.bpm));
  item.querySelector(".stat-number").textContent = whole(pulseState.bpm);
}

// ——— «Body»: measurement cards beside the history of the chosen one ———
const TAPE_KEYS = ["height", "chest", "waist", "hips", "neck", "shoulder_width", "upper_arm", "thigh", "calf", "foot_length", "sleeve", "inseam"];
const BODY_CARDS = ["height", "weight", "body_fat", "bmi", ...TAPE_KEYS.slice(1)];
const COMPOSITION = ["fat_mass", "lean_mass", "muscle_mass", "bone_mass", "hydration"];
const historyCache = new Map();
let bodyChoice = null;

function bodyHistory(metric) {
  if (!historyCache.has(metric)) {
    historyCache.set(metric, readJSON(`/api/series?metric=${encodeURIComponent(metric)}&days=3650`).catch(() => ({ rows: [] })));
  }
  return historyCache.get(metric);
}

function tapeCard(key, card, chosen) {
  const node = el("button", chosen ? "tape-card chosen" : "tape-card");
  node.type = "button";
  node.setAttribute("aria-pressed", String(chosen));
  const text = el("span", "tape-text", el("span", "tape-name", card ? card.label : tr(`metrics.${key}`)));
  if (card) {
    const [big, small] = unitParts(card.value, card.unit, card.decimals);
    text.append(el("span", "tape-value", el("strong", null, big), small ? el("small", null, small) : null),
      el("span", "tape-meta", `${shortDay(card.day)} · ${card.source}`));
  } else {
    node.classList.add("missing");
    text.append(el("span", "tape-value", el("strong", null, "—")), el("span", "tape-meta", tr("body.notMeasured")));
  }
  node.append(Figure.icon(key), text);
  node.addEventListener("click", () => { location.hash = `body/${key}`; });
  return node;
}

async function inspector(card) {
  const box = el("aside", "inspector");
  if (!card) {
    box.append(el("p", "card-detail", tr("body.choose")));
    return box;
  }
  const reply = await bodyHistory(card.metric);
  const rows = (reply.rows || []).filter((row) => row.source && row.day && Number.isFinite(row.value));
  const first = rows[0], last = rows[rows.length - 1] || card;
  box.append(el("p", "kicker", tr("body.history")), el("h2", null, card.label),
    el("p", "inspector-number", unitText(last.value, card.unit, card.decimals)),
    el("p", "inspector-meta", `${fullDay(last.day)} · ${last.source}`));
  if (first && first.day !== last.day) {
    const change = last.value - first.value;
    box.append(el("p", "tape-change", tr("body.change", { value: (change > 0 ? "+" : change < 0 ? "−" : "") + unitText(Math.abs(change), card.unit, card.decimals),
      date: fullDay(first.day) })));
  }
  if (rows.length > 1) {
    const plot = el("div", "reading-graph");
    box.append(plot);
    requestAnimationFrame(() => Charts.timeChart(plot, { compact: true, height: 110,
      from: Date.parse(first.day), to: Date.parse(last.day), label: tr("charts.chartLabel", { title: card.label }),
      series: [{ points: rows.map((row) => ({ t: Date.parse(row.day), v: row.value, label: row.source })), format: (v) => unitText(v, card.unit, card.decimals) }] }));
  }
  const list = el("div", "reading-list");
  for (const row of rows.slice().reverse().slice(0, 14)) {
    list.append(el("div", "reading-row", el("span", "row-caption", fullDay(row.day), el("small", null, row.source + (row.via && row.via !== row.source ? ` · ${row.via}` : ""))),
      el("strong", null, unitText(row.value, card.unit, card.decimals))));
  }
  box.append(list);
  return box;
}

async function renderBody(choice) {
  const data = summaryData, view = $("view-body");
  if (!data) return;
  const cards = cardsByMetric();
  const present = BODY_CARDS.filter((key) => cards[key]);
  const shown = BODY_CARDS.filter((key) => cards[key] || TAPE_KEYS.includes(key));
  bodyChoice = shown.includes(choice) && cards[choice] ? choice : present.includes(bodyChoice) ? bodyChoice : present[0] || null;
  const head = sectionHead(tr("nav.body"), tr("body.title"), tr("body.lede"));
  const sheet = el("div", "body-sheet", ...shown.map((key) => tapeCard(key, cards[key], key === bodyChoice)));
  const grid = el("div", "body-grid", sheet, await inspector(bodyChoice ? cards[bodyChoice] : null));
  const parts = [head, grid];
  const composition = COMPOSITION.filter((key) => cards[key]);
  if (composition.length) {
    parts.push(el("section", "body-more", el("h2", "group-title", tr("body.composition")),
      el("div", "composition-readings", ...composition.map((key) => {
        const card = cards[key], node = el("button", "composition-card", el("span", "composition-name", card.label),
          el("strong", null, unitText(card.value, card.unit, card.decimals)), el("small", null, `${shortDay(card.day)} · ${card.source}`));
        node.type = "button";
        node.addEventListener("click", () => openDetail(card));
        return node;
      }))));
  }
  const trends = await bodyTrends(cards);
  if (trends) parts.push(trends);
  const command = `python3 -m mealth body add --day ${today} --waist 84 --source "tape measure"`;
  parts.push(el("article", "card body-add", el("h2", null, tr("body.addTitle")), el("p", "card-detail", tr("body.addText")), bodyForm(cards),
    copyRow(tr("app.terminal"), command)));
  view.replaceChildren(...parts);
}

// «Changes over time»: each measurement with more than one reading, first to last, with its line.
async function bodyTrends(cards) {
  const keys = BODY_CARDS.filter((key) => cards[key]);
  const histories = await Promise.all(keys.map((key) => bodyHistory(key)));
  const tiles = [];
  keys.forEach((key, i) => {
    const card = cards[key];
    const rows = (histories[i].rows || []).filter((row) => row.source && row.day && Number.isFinite(row.value));
    if (rows.length < 2 || rows[0].day === rows[rows.length - 1].day) return;
    const first = rows[0], last = rows[rows.length - 1], change = last.value - first.value;
    const plot = el("div", "trend-plot");
    const tile = el("button", "trend-tile", el("span", "tape-name", card.label),
      el("strong", null, unitText(last.value, card.unit, card.decimals)),
      el("small", null, tr("body.trendFrom", { value: (change > 0 ? "+" : change < 0 ? "−" : "") + unitText(Math.abs(change), card.unit, card.decimals),
        date: shortDay(first.day) })), plot);
    tile.type = "button";
    tile.addEventListener("click", () => { location.hash = `body/${key}`; });
    requestAnimationFrame(() => Charts.timeChart(plot, { compact: true, height: 60, from: Date.parse(first.day), to: Date.parse(last.day),
      label: tr("charts.chartLabel", { title: card.label }),
      series: [{ points: rows.map((row) => ({ t: Date.parse(row.day), v: row.value, label: row.source })), format: (v) => unitText(v, card.unit, card.decimals) }] }));
    tiles.push(tile);
  });
  if (!tiles.length) return null;
  return el("section", "body-more", el("h2", "group-title", tr("body.trendsTitle")), el("p", "card-detail", tr("body.trendsLede")),
    el("div", "trend-grid", ...tiles));
}

// Adding a measurement here: the numbers in cm, the day and who measured; the server writes them like `body add`.
function bodyForm(cards) {
  const form = el("form", "body-form");
  const fields = el("div", "body-form-fields");
  for (const key of TAPE_KEYS) {
    const input = el("input");
    input.type = "number";
    input.step = "0.1";
    input.min = "10";
    input.max = "250";
    input.name = key;
    input.inputMode = "decimal";
    if (cards[key]) input.placeholder = num(cards[key].value, cards[key].decimals);
    fields.append(el("label", "body-field", el("span", null, tr(`metrics.${key}`)), input));
  }
  const day = el("input");
  day.type = "date";
  day.name = "day";
  day.value = today;
  day.max = today;
  const source = el("input");
  source.type = "text";
  source.name = "source";
  source.maxLength = 60;
  source.placeholder = tr("body.formSourceHint");
  const save = el("button", "button", tr("body.formSave"));
  save.type = "submit";
  const said = el("p", "body-form-said");
  said.setAttribute("role", "status");
  form.append(fields, el("div", "body-form-row", el("label", "body-field", el("span", null, tr("body.formDay")), day),
    el("label", "body-field", el("span", null, tr("body.formSource")), source), save), said);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const values = {};
    for (const input of fields.querySelectorAll("input")) if (input.value !== "") values[input.name] = Number(input.value);
    try {
      const reply = await postJSON("/api/body/add", { day: day.value, source: source.value || tr("body.formSourceHint"), values });
      said.textContent = tr("body.formSaved", { count: Object.keys(reply.values || {}).length });
      historyCache.clear();
      forgetFigure();
      await loadData();
    } catch (_) {
      said.textContent = tr("body.formNotSaved");
    }
  });
  return form;
}

// ——— «Overview», «Medical record», «Labs»: live empty states. What appears here, what to put where, what is there now ———
function fileList(info) {
  if (!info || !info.exists) return el("p", "card-detail", tr("records.noFolder"));
  if (!info.files.length) return el("p", "card-detail", tr("records.noFiles"));
  const list = el("ul", "file-list", ...info.files.slice(0, 30).map((file) => el("li", null, el("span", "file-name", file.name),
    el("small", null, `${yearDay(file.modified)} · ${new Intl.NumberFormat(localeTag, { style: "unit", unit: "kilobyte", unitDisplay: "short",
      maximumFractionDigits: 0 }).format(Math.max(1, file.size / 1024))}`))));
  if (info.more || info.files.length > 30) list.append(el("li", "file-more", tr("records.more")));
  return list;
}

function folderPart(info) {
  return el("div", "folder-part", el("p", "kicker", tr("records.folder")), copyRow("", info ? info.folder : "records/", tr("records.copyPath")), fileList(info));
}

function listCard(title, items, ...extra) {
  return el("article", "card record-card", el("h2", null, title), el("ul", "record-list", ...items.map((line) => el("li", null, line))), ...extra);
}

function nowLine(icon, text, href) {
  const line = el(href ? "a" : "p", "record-now", statIcon(icon), el("span", null, text));
  if (href) line.href = href;
  return line;
}

// «Sources right now» on «Overview»: days of device data, Apple Health's freshness and the files in each records folder.
function recordsNowCard() {
  const records = recordsData || {};
  const sources = (summaryData && summaryData.sources) || [];
  const first = sources.map((s) => s.first_day).filter(Boolean).sort()[0];
  const span = first ? Math.round((Date.parse(today) - Date.parse(first)) / dayMs) + 1 : 0;
  const count = (info) => tr("records.files", { count: info && info.files ? info.files.length : 0 });
  // Apple Health: the daily files when they come, else the last export, and a pointer to fresh data when it is old.
  const apple = (summaryData && summaryData.apple) || {};
  const appleLine = apple.live ? nowLine("calendar", tr("records.overview.appleLive", { day: relDay(apple.live) }), "#agent")
    : apple.export ? nowLine("calendar", tr(apple.export < addDays(today, -3) ? "records.overview.appleOld"
      : "records.overview.appleExport", { date: fullDay(apple.export) }), "#agent") : null;
  return el("article", "card record-card record-status", el("h2", null, tr("overview.nowTitle")),
    nowLine("beats", first ? tr("records.overview.devices", { days: tr("units.days", { count: span }), date: fullDay(first) }) : tr("records.overview.noDevices"), "#charts"),
    appleLine,
    nowLine("pill", tr("records.overview.medical", { files: count(records.medical) }), "#medical"),
    nowLine("flask", tr("records.overview.labs", { files: count(records.labs) }), "#labs"));
}

// ——— «Labs»: results read from the lab files (labs.py), the review queue, trends and questions for the doctor ———
// A result counts only when it is in labsData.results: read by the parser, or confirmed by the person in the queue.
// Flags compare a value with the lab's own range and nothing else; the questions name numbers, never causes.
const LAB_MOVE = 0.2; // a change of a fifth or more between the last two results of a test is listed
const labName = (row) => (row.series && !row.series.startsWith("name:") ? tr(`labs.analytes.${row.series}`) : row.name);

// A value with as many decimals as the lab printed; a range or a converted value with no more than it needs.
function labNumber(value, printed) {
  if (!Number.isFinite(value)) return "—";
  if (printed) return num(value, Math.min((String(printed).split(/[.,]/)[1] || "").replace(/\D/g, "").length, 3));
  const digits = Math.abs(value) >= 100 ? 0 : Math.abs(value) >= 10 ? 1 : 2;
  return new Intl.NumberFormat(localeTag, { maximumFractionDigits: digits }).format(value);
}
const LAB_OUT = ["high", "low", "marked", "differs"];
const labOut = (row) => LAB_OUT.includes(row.status);
const labValue = (row) => (row.kind === "text" ? row.text
  : `${row.op || ""}${labNumber(row.value, row.printed)}${row.unit ? ` ${row.unit}` : ""}`);
const labStatus = (row) => tr(row.kind === "text" && row.status === "in" ? "labs.textIn" : `labs.${row.status}`);
const labMain = (row, value = row.main) => `${labNumber(value)}${row.main_unit ? ` ${row.main_unit}` : ""}`;

function labRange(low, high, row, unit = row.unit) {
  if (row.kind === "text") return row.reference || "";
  const tail = unit ? ` ${unit}` : "";
  if (Number.isFinite(low) && Number.isFinite(high)) return `${labNumber(low)}–${labNumber(high)}${tail}`;
  if (Number.isFinite(high)) return `${row.high_open ? "<" : "≤"} ${labNumber(high)}${tail}`;
  if (Number.isFinite(low)) return `${row.low_open ? ">" : "≥"} ${labNumber(low)}${tail}`;
  return "";
}

// One list per test: a known test by its key (values in its main unit), any other by its printed name and unit.
function labSeries(results) {
  const series = new Map();
  for (const row of results) {
    if (!series.has(row.series)) series.set(row.series, []);
    series.get(row.series).push(row);
  }
  return [...series.entries()].map(([key, rows]) => {
    rows.sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0));
    const last = rows[rows.length - 1];
    return { key, rows, last, label: labName(last), group: last.group || "other" };
  });
}

function labMoves(series, since) {
  const out = [];
  for (const s of series) {
    const points = s.rows.filter((row) => Number.isFinite(row.main) && !row.op);
    if (points.length < 2) continue;
    const [before, after] = points.slice(-2);
    if (after.date < since || !before.main || before.date === after.date) continue;
    const ratio = (after.main - before.main) / Math.abs(before.main);
    if (Math.abs(ratio) >= LAB_MOVE) out.push({ series: s, before, after, ratio });
  }
  return out.sort((a, b) => Math.abs(b.ratio) - Math.abs(a.ratio));
}

function labFileLink(row) {
  const link = el("a", "lab-file", tr("labs.openShort", { file: row.file, page: num(row.page || 1) }));
  link.href = `/api/labs/file?name=${encodeURIComponent(row.file)}#page=${row.page || 1}`;
  link.target = "_blank";
  link.rel = "noopener";
  return link;
}

function labHow(row) {
  if (row.fixed) return tr("labs.how.fixed");
  if (row.read_by === "model") return tr("labs.how.model");
  return tr(row.confirmed ? "labs.how.parserConfirmed" : "labs.how.parser");
}

function labSpark(s) {
  const points = s.rows.filter((row) => Number.isFinite(row.main));
  if (!points.length) return null;
  const last = s.last, values = points.map((row) => row.main).concat([last.main_low, last.main_high].filter(Number.isFinite));
  const low = Math.min(...values), high = Math.max(...values), range = high - low || 1;
  const from = Date.parse(points[0].date), span = Date.parse(points[points.length - 1].date) - from || 1;
  const x = (row) => (points.length < 2 ? 50 : (Date.parse(row.date) - from) / span * 100), y = (v) => 26 - (v - low) / range * 22;
  const box = svg("svg", { viewBox: "-4 0 108 30", "aria-hidden": "true", class: "lab-spark", preserveAspectRatio: "none" });
  if (Number.isFinite(last.main_low) || Number.isFinite(last.main_high)) {
    const top = Number.isFinite(last.main_high) ? y(last.main_high) : 2, bottom = Number.isFinite(last.main_low) ? y(last.main_low) : 28;
    box.append(svg("rect", { x: -4, y: top.toFixed(1), width: 108, height: Math.max(0.5, bottom - top).toFixed(1), class: "lab-spark-band" }));
  }
  if (points.length > 1) box.append(svg("polyline", { points: points.map((row) => `${x(row).toFixed(1)},${y(row.main).toFixed(1)}`).join(" ") }));
  for (const row of points) {
    box.append(svg("circle", { cx: x(row).toFixed(1), cy: y(row.main).toFixed(1), r: 2.4, class: labOut(row) ? "out" : "" }));
  }
  return box;
}

function labTile(s) {
  const last = s.last, out = labOut(last);
  const tile = el("button", out ? "lab-tile out" : "lab-tile");
  tile.type = "button";
  tile.addEventListener("click", () => openLabSeries(s));
  const years = s.rows.length > 1 ? tr("labs.count", { count: s.rows.length, year: s.rows[0].date.slice(0, 4) }) : yearDay(last.date);
  tile.append(...[el("span", "lab-tile-name", s.label), el("strong", "lab-tile-value", labValue(last)),
    el("span", "lab-tile-range", [labRange(last.low, last.high, last), out ? labStatus(last) : ""].filter(Boolean).join(" · ")),
    last.kind === "text" ? null : labSpark(s), el("span", "lab-tile-meta", years)].filter(Boolean));
  return tile;
}

function openLabSeries(s) {
  const last = s.last;
  const chart = el("div", "detail-chart");
  const points = s.rows.filter((row) => Number.isFinite(row.main)).map((row) => ({ t: Date.parse(row.date), v: row.main, flag: labOut(row), row }));
  const first = points.length ? points[0].t : Date.parse(last.date);
  const parts = [el("p", "card-detail", [labValue(last), labRange(last.low, last.high, last), labStatus(last), yearDay(last.date)].filter(Boolean).join(" · "))];
  if (points.length) {
    parts.push(chart);
    const converted = s.rows.some((row) => row.unit !== last.main_unit);
    parts.push(el("p", "card-detail", tr("labs.trend.band", { unit: last.main_unit || "" }) + (converted ? ` ${tr("labs.trend.converted", { unit: last.main_unit })}` : "")));
  }
  const table = el("table", "detail-table lab-table");
  table.append(el("thead", null, el("tr", null, ...["date", "value", "range", "source", "how"].map((key) => el("th", null, tr(`labs.trend.${key}`))))));
  const body = el("tbody");
  for (const row of s.rows.slice().reverse()) {
    const value = el("td", null, labValue(row));
    if (row.unit !== row.main_unit && Number.isFinite(row.main)) value.append(el("small", "lab-converted", ` = ${labMain(row)}`));
    if (labOut(row)) value.append(el("span", "tag partial", labStatus(row)));
    body.append(el("tr", null, el("td", null, yearDay(row.date)), value, el("td", null, labRange(row.low, row.high, row) || "—"),
      el("td", null, labFileLink(row), row.lab ? el("small", "lab-lab", ` · ${row.lab}`) : null), el("td", "card-detail", labHow(row))));
  }
  table.append(body);
  parts.push(table);
  showDialog(s.label, ...parts);
  if (points.length) {
    Charts.timeChart(chart, { from: first - 20 * dayMs, to: Math.max(points[points.length - 1].t, first) + 20 * dayMs, label: s.label,
      height: 220, band: { low: last.main_low, high: last.main_high },
      series: [{ points, area: false, dots: "all", format: (v) => labMain(last, v) }] });
  }
}

// ——— The review queue: nothing here is a result until the person confirms it ———
const LAB_FIELDS = ["name", "value", "unit", "low", "high", "date"];

function queueItem(item) {
  const start = item.proposal || item.parsed || {};
  const form = el("form", "queue-form");
  const inputs = {};
  for (const key of LAB_FIELDS) {
    const input = el("input");
    input.name = key;
    input.type = key === "date" ? "date" : "text";
    if (key === "date") input.max = today;
    if (["value", "low", "high"].includes(key)) input.inputMode = "decimal";
    const value = key === "value" && start.kind === "text" ? start.text : start[key];
    input.value = value === null || value === undefined ? "" : String(value);
    if (key === "value" && start.kind === "text") input.inputMode = "text";
    input.dataset.start = input.value;
    inputs[key] = input;
    form.append(el("label", `queue-field queue-${key}`, el("span", null, tr(`labs.field.${key}`)), input));
  }
  const confirm = el("button", "queue-confirm", tr("labs.confirm"));
  confirm.type = "submit";
  const skip = el("button", "queue-skip", tr("labs.skip"));
  skip.type = "button";
  const note = el("p", "card-detail queue-note");
  const ready = () => { confirm.disabled = !(inputs.name.value.trim() && inputs.value.value.trim() && inputs.date.value); };
  form.addEventListener("input", ready);
  ready();
  const send = async (action, values) => {
    confirm.disabled = skip.disabled = true;
    note.textContent = tr("labs.saving");
    try {
      await postJSON("/api/labs/review", { id: item.id, action, values });
      await loadLabs(true);
    } catch (error) {
      note.textContent = tr("labs.notSaved");
      confirm.disabled = skip.disabled = false;
    }
  };
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const changed = LAB_FIELDS.some((key) => inputs[key].value !== inputs[key].dataset.start);
    const values = Object.fromEntries(LAB_FIELDS.map((key) => [key, inputs[key].value.trim()]));
    if (start.kind === "text") values.kind = "text";
    send(changed ? "fix" : "confirm", changed ? values : null);
  });
  skip.addEventListener("click", () => send("skip"));
  form.append(el("div", "queue-actions", confirm, skip));
  const reasons = el("div", "queue-reasons", ...(item.reasons || []).map((reason) => el("span", "tag partial", tr(`labs.reasons.${reason}`))));
  return el("article", "queue-item", el("div", "queue-head", labFileLink(item), reasons),
    item.line ? el("code", "queue-line", item.line) : null,
    el("p", "queue-source", tr(item.proposal ? "labs.proposed" : "labs.parsedAs")), form, note);
}

function queueCard(queue) {
  if (!queue.length) return null;
  return el("article", "card lab-queue", el("h2", null, tr("labs.queueTitle"), el("span", "lab-count", num(queue.length))),
    el("p", "card-detail", tr("labs.queueLede")), ...queue.map(queueItem));
}

// ——— «What changed in the labs»: one date against the previous result of the same lab (labs.py: days) ———
let labDay = null;

function labChangeRow(item, byId, s) {
  const row = byId[item.id], previous = item.previous ? byId[item.previous] : null;
  const name = el("button", "lab-change-name", s ? s.label : labName(row));
  name.type = "button";
  if (s) name.addEventListener("click", () => openLabSeries(s));
  const out = el("li", "lab-change-row", el("div", "lab-change-reading", name, el("strong", null, labValue(row))));
  if (previous) out.append(el("p", "lab-change-prior", tr("labs.change.before", { value: labValue(previous), date: yearDay(previous.date) })));
  const range = labRange(row.low, row.high, row);
  const status = el("p", labOut(row) ? "lab-change-status out" : "lab-change-status", labStatus(row) + (range ? ` · ${range}` : ""));
  out.append(status);
  if (item.reason && !(item.reason === "bothIn" && row.status === "in")) out.append(el("p", "lab-change-why", tr(`labs.why.${item.reason}`)));
  for (const other of item.others || []) {
    if (byId[other]) out.append(el("p", "lab-change-prior", tr("labs.change.another", { value: labValue(byId[other]) })));
  }
  return out;
}

function labTopic(topic, byId, bySeries, links) {
  const rows = topic.items.map((item) => byId[item.id]);
  const names = rows.map((row) => bySeries[row.series]?.label || labName(row));
  const title = topic.system === "other" ? names[0] : tr(`labs.groups.${topic.system}`);
  const article = el("article", "lab-topic", el("h4", null, title));
  topic.items.slice(0, 3).forEach((item, index) => {
    const row = rows[index], range = labRange(row.low, row.high, row);
    article.append(el("p", "lab-topic-finding", tr(range ? "labs.topics.findingRange" : "labs.topics.finding",
      { name: names[index], value: labValue(row), status: labStatus(row), range })
      + (item.previous && byId[item.previous] ? ` ${tr("labs.topics.before", { value: labValue(byId[item.previous]), date: yearDay(byId[item.previous].date) })}` : "")));
  });
  article.append(el("p", "lab-topic-why", tr(`labs.notes.${topic.system}`)));
  article.append(el("p", "lab-topic-question", el("strong", null, tr("labs.topics.question")),
    el("span", null, tr(`labs.questions.${topic.state}`, { names: names.join(", ") }))));
  const slugs = [...new Set(rows.map((row) => links[row.series]).filter(Boolean))];
  const list = el("ul");
  rows.forEach((row, index) => {
    const s = bySeries[row.series];
    const button = el("button", "lab-link", `${names[index]} · ${yearDay(row.date)}`);
    button.type = "button";
    if (s) button.addEventListener("click", () => openLabSeries(s));
    list.append(el("li", null, button));
  });
  for (const slug of slugs) {
    const series = rows.find((row) => links[row.series] === slug).series;
    const link = el("a", null, tr("labs.topics.medline", { name: bySeries[series]?.label || series }));
    link.href = `https://medlineplus.gov/lab-tests/${slug}/`;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    list.append(el("li", null, link));
  }
  article.append(el("details", "lab-topic-results", el("summary", null, tr(slugs.length ? "labs.topics.reading" : "labs.topics.results")), list));
  return article;
}

function labChangeCard(data, series) {
  const days = data.days || [];
  if (!days.length) return null;
  if (!days.some((d) => d.date === labDay)) labDay = days[0].date;
  const day = days.find((d) => d.date === labDay);
  const byId = Object.fromEntries((data.results || []).map((row) => [row.id, row]));
  const bySeries = Object.fromEntries(series.map((s) => [s.key, s]));
  const select = el("select", "lab-date");
  for (const d of days) {
    const option = el("option", null, fullDay(d.date));
    option.value = d.date;
    option.selected = d.date === labDay;
    select.append(option);
  }
  const card = el("article", "card lab-change");
  select.addEventListener("change", () => {
    labDay = select.value;
    const next = labChangeCard(data, series);
    card.replaceWith(next);
    next.querySelector(".lab-date")?.focus();
  });
  const items = day.items;
  const outside = items.filter((item) => item.attention).length, compared = items.filter((item) => item.previous).length;
  card.append(el("div", "lab-change-head", el("h2", null, tr("labs.change.title")),
    el("label", "lab-date-field", el("span", null, tr("labs.change.date")), select)));
  card.append(el("p", "card-detail", [tr("labs.change.tests", { count: items.length }), tr("labs.change.outside", { count: outside }),
    compared ? tr("labs.change.compared", { count: compared }) : tr("labs.change.noCompared"), ...day.labs].join(" · ")));
  const primary = day.topics?.primary || [], secondary = day.topics?.secondary || [];
  const links = data.medlineplus || {};
  const talk = el("section", "lab-topics", el("h3", null, tr("labs.topics.title")), el("p", "card-detail", tr("labs.topics.intro")));
  if (primary.length) talk.append(el("div", "lab-topics-primary", ...primary.map((topic) => labTopic(topic, byId, bySeries, links))));
  else talk.append(el("p", null, tr("labs.topics.nothing")));
  if (secondary.length) {
    talk.append(el("details", "lab-topics-more", el("summary", null, tr("labs.topics.more", { count: secondary.length })),
      el("div", "lab-topics-primary", ...secondary.map((topic) => labTopic(topic, byId, bySeries, links)))));
  }
  card.append(talk);
  const groups = { further: [], closer: [], other: [], rest: [] };
  for (const item of items) {
    groups[item.direction === "further" ? "further" : item.direction === "closer" ? "closer" : item.attention ? "other" : "rest"].push(item);
  }
  // Newly outside and newly back first, then by name.
  const crossing = (item) => (item.reason === "left" || item.reason === "back" ? 0 : 1);
  const label = (item) => bySeries[item.series]?.label || "";
  for (const list of Object.values(groups)) list.sort((a, b) => crossing(a) - crossing(b) || label(a).localeCompare(label(b), localeTag));
  const rows = (list) => el("ul", "lab-change-list", ...list.map((item) => labChangeRow(item, byId, bySeries[item.series])));
  const columns = el("div", "lab-change-columns");
  for (const key of ["further", "closer", "other"]) {
    const list = groups[key];
    const column = el("section", "lab-change-group", el("h3", null, tr(`labs.change.${key}`), el("span", "lab-count", num(list.length))));
    if (list.length) {
      column.append(el("details", "lab-change-values", el("summary", null, tr("labs.change.values"),
        el("span", "lab-change-preview", list.map(label).join(" · "))), rows(list)));
    } else {
      column.append(el("p", "card-detail", tr(key === "other" ? "labs.change.emptyOther" : compared ? "labs.change.emptyCompare" : "labs.change.emptyNone")));
    }
    columns.append(column);
  }
  card.append(columns);
  if (groups.rest.length) card.append(el("details", "lab-change-rest", el("summary", null, tr("labs.change.rest", { count: groups.rest.length })), rows(groups.rest)));
  return card;
}

function labChip(s) {
  const last = s.last;
  const chip = el("button", labOut(last) ? "lab-chip out" : "lab-chip", el("span", null, s.label), el("strong", null, labValue(last)),
    el("small", null, [labOut(last) ? labStatus(last) : "", yearDay(last.date)].filter(Boolean).join(" · ")));
  chip.type = "button";
  chip.addEventListener("click", () => openLabSeries(s));
  return chip;
}

function labSystems(data, series) {
  const block = el("section", "lab-block lab-systems", el("h2", null, tr("labs.allTitle")));
  const nav = el("nav", "lab-jump");
  nav.setAttribute("aria-label", tr("labs.systemsNav"));
  block.append(nav);
  for (const group of data.groups || []) {
    const list = series.filter((s) => s.group === group);
    if (!list.length) continue;
    const section = el("div", "lab-system", el("h3", "lab-group", tr(`labs.groups.${group}`)));
    section.id = `lab-system-${group}`;
    const numbers = list.filter((s) => s.last.kind !== "text")
      .sort((a, b) => Number(labOut(b.last)) - Number(labOut(a.last)) || b.rows.length - a.rows.length);
    const words = list.filter((s) => s.last.kind === "text");
    if (numbers.length) section.append(el("div", "lab-grid", ...numbers.map(labTile)));
    if (words.length) section.append(el("div", "lab-chips", ...words.map(labChip)));
    const jump = el("button", "lab-jump-chip", `${tr(`labs.groups.${group}`)} · ${num(list.length)}`);
    jump.type = "button";
    jump.addEventListener("click", () => section.scrollIntoView({ behavior: "smooth", block: "start" }));
    nav.append(jump);
    block.append(section);
  }
  return block;
}

// ——— The files: what was read, how, and a button for the new ones ———
function labFilesCard(data) {
  const reader = data.reader || {};
  const button = el("button", "queue-confirm", tr(reader.running ? "labs.scanning" : "labs.scan"));
  button.type = "button";
  button.disabled = Boolean(reader.running);
  button.addEventListener("click", async () => {
    button.disabled = true;
    button.textContent = tr("labs.scanning");
    try { await postJSON("/api/labs/scan", {}); } catch (_) { /* the state below says what happened */ }
    loadLabs(true);
  });
  let outcome = null;
  if (!reader.running && reader.finished) {
    outcome = reader.problem === "needs_tools" ? tr("labs.needsTools") : reader.problem ? tr("labs.scanFailed")
      : reader.read ? tr("labs.scanDone", { read: num(reader.read), sure: num(reader.sure || 0), queued: num(reader.queued || 0) }) : tr("labs.scanNothing");
  }
  const list = el("ul", "file-list", ...data.files.map((file) => {
    const status = file.status === "read" ? tr("labs.status.read", { sure: num(file.sure || 0), queued: num(file.queued || 0) })
      : tr(`labs.status.${file.status}`);
    const how = (file.how || []).map((key) => tr(`labs.how.${key}`)).join(", ");
    const link = labFileLink({ file: file.name, page: 1 });
    link.textContent = file.name;
    return el("li", null, link, el("small", null, [file.date ? yearDay(file.date) : "", status, how].filter(Boolean).join(" · ")));
  }));
  const fresh = data.files.filter((file) => ["new", "needs_tools", "failed"].includes(file.status)).length;
  return el("article", "card lab-files", el("h2", null, tr("labs.filesTitle")), el("p", "card-detail", tr("labs.filesLede")),
    data.files.length ? list : el("p", "card-detail", tr("records.noFiles")),
    el("div", "lab-scan", button, el("span", "card-detail", fresh ? tr("labs.fresh", { count: fresh }) : "")),
    outcome ? el("p", reader.problem ? "card-detail card-warn" : "card-detail", outcome) : null,
    el("p", "kicker", tr("records.folder")), copyRow("", data.folder, tr("records.copyPath")),
    copyRow(tr("app.terminal"), "python3 -m mealth labs scan"));
}

function renderLabs() {
  const view = $("view-labs");
  const head = sectionHead(tr("nav.labs"), tr("records.labs.title"), tr("records.labs.lede"));
  const data = labsData;
  if (!data) { view.replaceChildren(head, el("p", "card-detail", tr("labs.loading"))); return; }
  const parts = [head];
  const series = labSeries(data.results || []);
  const files = labFilesCard(data);
  const toFiles = el("button", "lab-show-files", tr("labs.showFiles"));
  toFiles.type = "button";
  toFiles.addEventListener("click", () => files.scrollIntoView({ behavior: "smooth", block: "start" }));
  if (!series.length) {
    parts.push(el("div", "record-grid", listCard(tr("records.whatTitle"), trList("records.labs.what")),
      listCard(tr("records.putTitle"), trList("records.labs.put"))));
  } else {
    const latestDay = series.map((s) => s.last.date).sort().pop();
    const latest = series.filter((s) => s.last.date === latestDay);
    const labs = [...new Set(latest.map((s) => s.last.lab).filter(Boolean))];
    parts.push(el("div", "lab-latest-line", el("p", "lab-latest", statIcon("flask"), el("span", null, [tr("labs.latest", { date: fullDay(latestDay) }), ...labs,
      tr("labs.latestCount", { count: latest.length }), tr("labs.latestOutside", { count: latest.filter((s) => labOut(s.last)).length })].join(" · "))),
      toFiles));
  }
  const queue = queueCard(data.queue || []);
  if (queue) parts.push(queue);
  if (series.length) {
    const change = labChangeCard(data, series);
    if (change) parts.push(change);
    const latestDay = series.map((s) => s.last.date).sort().pop(), since = addDays(latestDay, -365);
    const out = series.filter((s) => s.last.date >= since && labOut(s.last));
    if (out.length) {
      parts.push(el("section", "lab-block", el("h2", null, tr("labs.outsideTitle")), el("div", "lab-grid", ...out.map(labTile))));
    }
    const moves = labMoves(series, since).slice(0, 8);
    if (moves.length) {
      parts.push(el("section", "lab-block", el("h2", null, tr("labs.movedTitle")), el("p", "card-detail", tr("labs.movedLede")),
        el("div", "lab-moves", ...moves.map((move) => {
          const link = el("button", "lab-move");
          link.type = "button";
          link.addEventListener("click", () => openLabSeries(move.series));
          link.append(el("span", null, move.series.label), el("strong", null, `${labMain(move.before)} → ${labMain(move.after)}`),
            el("small", null, `${move.ratio > 0 ? "+" : "−"}${whole(Math.abs(move.ratio * 100))}% · ${tr("labs.since", { date: yearDay(move.before.date) })}`));
          return link;
        }))));
    }
    parts.push(labSystems(data, series));
  }
  parts.push(files);
  parts.push(el("p", "record-private", statIcon("folder"), el("span", null, tr("labs.private"))));
  view.replaceChildren(...parts);
}

// ——— «Medical record»: the questionnaire, the entries read from the documents (medical.py), dates and the timeline ———
// Only confirmed entries are in medicalData.entries; the queue is shown apart, as entries waiting for the person.
// A document's words are quoted and labelled as its wording: the page never rewrites them and adds no interpretation.
const MED_TYPES = ["visit", "specialist", "discharge", "imaging", "endoscopy", "prescription", "vaccination", "other"];
const MED_LINES = ["findings", "conclusions", "instructions", "conditions"];
const MED_PROFILE = { conditions: ["name", "since", "note"], surgeries: ["name", "date", "note"], allergies: ["name", "reaction"],
  medicines: ["name", "dose", "schedule", "since"], family: ["relative", "condition"], vaccinations: ["name", "date"],
  doctors: ["name", "specialty", "clinic"], goals: ["text"] };
const medFilter = { type: "", specialty: "" };
let medEditing = false;

function medFileLink(file, page, label) {
  const link = el("a", "lab-file", label || tr("medical.open", { file, page: num(page || 1) }));
  link.href = `/api/medical/file?name=${encodeURIComponent(file)}#page=${page || 1}`;
  link.target = "_blank";
  link.rel = "noopener";
  return link;
}

function medQuote(lines, cls = "med-quote") {
  return el("blockquote", cls, ...lines.map((line) => el("p", null, line)), el("cite", null, tr("medical.asWritten")));
}

function medList(title, lines) {
  return lines && lines.length ? el("div", "med-part", el("h4", null, title), el("ul", null, ...lines.map((line) => el("li", null, line)))) : null;
}

const medLinesText = (lines) => (lines || []).join("\n");
const medSplit = (text) => text.split("\n").map((line) => line.trim()).filter(Boolean);

function medQueueItem(item) {
  const start = item.proposal || {};
  const form = el("form", "queue-form med-form");
  const inputs = {};
  const field = (key, input) => { inputs[key] = input; input.name = key; return el("label", `queue-field med-${key}`, el("span", null, tr(`medical.field.${key}`)), input); };
  const text = (key, value, type = "text") => { const input = el("input"); input.type = type; input.value = value || ""; return field(key, input); };
  const area = (key, value) => { const input = el("textarea"); input.rows = Math.max(2, (value || "").split("\n").length); input.value = value || "";
    input.placeholder = tr("medical.lineHint"); return field(key, input); };
  const kind = el("select");
  for (const type of MED_TYPES) kind.append(Object.assign(el("option", null, tr(`medical.types.${type}`)), { value: type }));
  kind.value = start.type || "other";
  const dateField = text("date", start.date, "date");
  inputs.date.max = today;
  form.append(dateField, field("type", kind), text("title", start.title), text("specialty", start.specialty), text("clinic", start.clinic),
    text("doctor", start.doctor));
  for (const key of MED_LINES) form.append(area(key, medLinesText(start[key])));
  form.append(area("medicines", (start.medicines || []).map((m) => [m.name, m.dose].filter(Boolean).join(" — ")).join("\n")),
    area("vaccinations", (start.vaccinations || []).map((v) => [v.name, v.date].filter(Boolean).join(" | ")).join("\n")),
    area("followups", (start.followups || []).map((f) => [f.what, f.due].filter(Boolean).join(" | ")).join("\n")));
  for (const input of Object.values(inputs)) input.dataset.start = input.value;
  const confirm = el("button", "queue-confirm", tr("medical.confirm"));
  confirm.type = "submit";
  const skip = el("button", "queue-skip", tr("medical.skip"));
  skip.type = "button";
  const note = el("p", "card-detail queue-note");
  const ready = () => { confirm.disabled = !(inputs.title.value.trim() && inputs.date.value); };
  form.addEventListener("input", ready);
  ready();
  const send = async (action, values) => {
    confirm.disabled = skip.disabled = true;
    note.textContent = tr("medical.saving");
    try {
      await postJSON("/api/medical/review", { id: item.id, action, values });
      await loadMedical(true);
    } catch (_) {
      note.textContent = tr("medical.notSaved");
      confirm.disabled = skip.disabled = false;
    }
  };
  const pairs = (key, sep, names) => medSplit(inputs[key].value).map((line) => {
    const [first, second] = line.split(sep).map((part) => part.trim());
    return { [names[0]]: first, ...(second ? { [names[1]]: second } : {}) };
  });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const changed = Object.values(inputs).some((input) => input.value !== input.dataset.start);
    if (!changed) { send("confirm", null); return; }
    const values = { date: inputs.date.value, type: inputs.type.value };
    for (const key of ["title", "specialty", "clinic", "doctor"]) values[key] = inputs[key].value.trim();
    for (const key of MED_LINES) values[key] = medSplit(inputs[key].value);
    values.medicines = pairs("medicines", " — ", ["name", "dose"]);
    values.vaccinations = pairs("vaccinations", "|", ["name", "date"]);
    values.followups = pairs("followups", "|", ["what", "due"]);
    send("fix", values);
  });
  skip.addEventListener("click", () => send("skip"));
  form.append(el("div", "queue-actions", confirm, skip));
  const reasons = el("div", "queue-reasons", ...(item.reasons || []).map((reason) => el("span", "tag partial", tr(`medical.reasons.${reason}`))));
  const missing = (item.unquoted || []).length ? el("div", "med-unquoted", el("p", null, tr("medical.unquoted")),
    el("ul", null, ...item.unquoted.map((line) => el("li", null, line)))) : null;
  const page = item.page_text ? el("details", "med-page-text", el("summary", null, tr("medical.pageText")), el("pre", null, item.page_text)) : null;
  return el("article", "queue-item", el("div", "queue-head", medFileLink(item.file, item.page), reasons),
    el("p", "queue-source", tr("medical.proposed")), missing, form, page, note);
}

function medSource(item) {
  if (item.source === "questionnaire") return el("small", "med-source", tr("medical.fromAnswers"));
  const link = el("a", "med-source", tr("medical.fromDocument", { date: yearDay(item.date) }));
  link.href = `#medical/entry-${item.entry}`;
  return link;
}

function medFacts(title, items, line) {
  return el("article", "card med-facts", el("h2", null, title),
    items.length ? el("ul", "med-fact-list", ...items.map((item) => el("li", null, el("span", null, line(item)), medSource(item))))
      : el("p", "card-detail", tr("medical.noneYet")));
}

function medEntryCard(entry) {
  const card = el("article", "med-entry");
  card.id = `entry-${entry.id}`;
  card.append(el("p", "med-entry-head", el("time", null, fullDay(entry.date)),
    el("span", null, [tr(`medical.types.${entry.type}`), entry.specialty, entry.clinic].filter(Boolean).join(" · "))),
  el("h3", null, entry.title));
  if (entry.conclusions && entry.conclusions.length) card.append(medQuote(entry.conclusions));
  const more = [medList(tr("medical.findings"), entry.findings), medList(tr("medical.instructions"), entry.instructions),
    medList(tr("medical.followups"), (entry.followups || []).map((f) => [f.what, f.due ? fullDay(f.due) : ""].filter(Boolean).join(" · "))),
    medList(tr("medical.conditions"), entry.conditions),
    medList(tr("medical.medicines"), (entry.medicines || []).map((m) => [m.name, m.dose].filter(Boolean).join(" — "))),
    medList(tr("medical.vaccines"), (entry.vaccinations || []).map((v) => [v.name, v.date ? fullDay(v.date) : ""].filter(Boolean).join(" · "))),
    entry.doctor ? el("p", "card-detail", tr("medical.doctor", { name: entry.doctor })) : null].filter(Boolean);
  if (more.length) card.append(el("details", "med-more", el("summary", null, tr("medical.more")), el("p", "med-wording", tr("medical.asWritten")), ...more));
  const marks = [entry.fixed ? tr("medical.fixed") : "", (entry.unquoted || []).length ? tr("medical.notInText") : ""].filter(Boolean);
  card.append(el("p", "med-entry-links", medFileLink(entry.file, entry.page), marks.length ? el("small", "med-mark", marks.join(" · ")) : null));
  return card;
}

function medProfileView(profile) {
  const sections = Object.keys(MED_PROFILE).filter((key) => (profile[key] || []).length);
  if (!sections.length) return el("p", "card-detail", tr("medical.profileEmpty"));
  return el("dl", "med-answers", ...sections.flatMap((key) => [el("dt", null, tr(`medical.profile.${key}`)),
    el("dd", null, ...profile[key].map((item) => el("span", "med-answer", MED_PROFILE[key].map((f) => item[f]).filter(Boolean).join(" · "))))]));
}

function medProfileForm(profile, done) {
  const form = el("form", "med-profile-form");
  const groups = {};
  const row = (key, item = {}) => {
    const line = el("div", "med-profile-row");
    for (const name of MED_PROFILE[key]) {
      const input = el("input");
      input.name = name;
      input.value = item[name] || "";
      input.placeholder = tr(`medical.profileField.${name}`);
      input.setAttribute("aria-label", `${tr(`medical.profile.${key}`)}: ${tr(`medical.profileField.${name}`)}`);
      line.append(input);
    }
    const remove = el("button", "med-remove", "×");
    remove.type = "button";
    remove.title = tr("medical.remove");
    remove.setAttribute("aria-label", tr("medical.remove"));
    remove.addEventListener("click", () => line.remove());
    line.append(remove);
    return line;
  };
  for (const key of Object.keys(MED_PROFILE)) {
    const rows = el("div", "med-profile-rows", ...(profile[key] || []).map((item) => row(key, item)));
    const add = el("button", "med-add", tr("medical.add"));
    add.type = "button";
    add.addEventListener("click", () => rows.append(row(key)));
    groups[key] = rows;
    form.append(el("fieldset", `med-profile-group med-cols-${MED_PROFILE[key].length}`, el("legend", null, tr(`medical.profile.${key}`)), rows, add));
  }
  const save = el("button", "queue-confirm", tr("medical.save"));
  save.type = "submit";
  const cancel = el("button", "queue-skip", tr("medical.cancel"));
  cancel.type = "button";
  cancel.addEventListener("click", () => done(false));
  const note = el("p", "card-detail queue-note");
  form.append(el("div", "queue-actions", save, cancel), note);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const values = {};
    for (const [key, rows] of Object.entries(groups)) {
      values[key] = [...rows.querySelectorAll(".med-profile-row")].map((line) =>
        Object.fromEntries([...line.querySelectorAll("input")].map((input) => [input.name, input.value.trim()])));
    }
    save.disabled = true;
    note.textContent = tr("medical.saving");
    try {
      await postJSON("/api/medical/profile", { profile: values });
      done(true);
    } catch (_) {
      note.textContent = tr("medical.notSaved");
      save.disabled = false;
    }
  });
  return form;
}

function medProfileCard(data) {
  const card = el("article", "card med-profile");
  card.id = "profile";
  const draw = () => {
    const edit = el("button", "med-edit", tr("medical.edit"));
    edit.type = "button";
    edit.addEventListener("click", () => { medEditing = true; draw(); });
    card.replaceChildren(el("div", "card-head", el("h2", null, tr("medical.profileTitle")), medEditing ? null : edit),
      el("p", "card-detail", [tr("medical.profileLede"), data.profile_updated ? tr("medical.profileUpdated", { date: yearDay(data.profile_updated.slice(0, 10)) }) : ""].filter(Boolean).join(" ")),
      medEditing ? medProfileForm(data.profile || {}, (saved) => { medEditing = false; if (saved) loadMedical(true); else draw(); }) : medProfileView(data.profile || {}));
  };
  draw();
  return card;
}

function medFilesCard(data) {
  const reader = data.reader || {};
  const button = el("button", "queue-confirm", tr(reader.running ? "medical.scanning" : "medical.scan"));
  button.type = "button";
  button.disabled = Boolean(reader.running);
  button.addEventListener("click", async () => {
    button.disabled = true;
    button.textContent = tr("medical.scanning");
    try { await postJSON("/api/medical/scan", {}); } catch (_) { /* the state below says what happened */ }
    loadMedical(true);
  });
  const list = el("ul", "file-list", ...data.files.map((file) => el("li", null, medFileLink(file.name, 1, file.name),
    el("small", null, [tr(`medical.status.${file.status}`), file.entries ? tr("medical.fileEntries", { count: file.entries }) : "",
      file.waiting ? tr("medical.fileWaiting", { count: file.waiting }) : ""].filter(Boolean).join(" · ")))));
  return el("article", "card lab-files", el("h2", null, tr("medical.filesTitle")), el("p", "card-detail", tr("medical.filesLede")),
    data.files.length ? list : el("p", "card-detail", tr("records.noFiles")), el("div", "lab-scan", button),
    el("p", "kicker", tr("records.folder")), copyRow("", data.folder, tr("records.copyPath")),
    copyRow(tr("app.terminal"), "python3 -m mealth medical scan"));
}

// A document's own date and title for a card: «Abdominal ultrasound, 15 Aug 2026».
function medCardText(card) {
  const p = card.params || {};
  if (card.key === "ask") {
    const names = (p.series || []).map((s) => tr(`labs.analytes.${s}`)).join(", ");
    return tr("medical.cards.ask", { group: tr(`labs.groups.${p.group}`), question: tr(`labs.questions.${p.state}`, { names }) });
  }
  if (card.key === "staleLab") return tr("medical.cards.staleLab", { name: p.series ? tr(`labs.analytes.${p.series}`) : p.name, date: yearDay(p.date) });
  return tr(`medical.cards.${card.kind}`, { title: p.title, date: yearDay(p.date), what: p.what, due: fullDay(p.due) });
}

const medTopicName = (id) => tr(`medical.topicNames.${id}`);
const medDigits = (v) => (Math.abs(v) >= 100 ? 0 : Math.abs(v) >= 10 ? 1 : 2);
const medValue = (v) => num(v, Number.isInteger(v) ? 0 : medDigits(v));

// A test's value, its range flag and its line over the years, inside a card «What matters now».
function medMini(mini) {
  if (!mini) return null;
  const out = mini.status === "high" || mini.status === "low";
  const points = mini.points.map((p) => ({ t: Date.parse(p.date), v: p.v, cls: p.out ? "out" : "" }));
  return el("a", "med-mini", Object.assign(el("span", "med-mini-name", mini.series ? tr(`labs.analytes.${mini.series}`) : mini.name)),
    el("span", "med-mini-value", el("strong", null, medValue(mini.value)), el("small", null, mini.unit || ""),
      out ? el("span", "med-pill status-open", tr(`labs.${mini.status}`)) : null),
    points.length > 1 ? ovPlot({ points, line: true, band: { low: mini.low, high: mini.high }, height: 38, bare: true }) : null,
    el("small", "med-mini-meta", tr("medical.miniCount", { count: mini.points.length, year: mini.since })));
}

function medNowCard(card, mini, agent) {
  const link = Object.assign(el("a", "med-now-topic", tr("medical.openTopic", { topic: medTopicName(card.topic) })), { href: `#medical/topic-${card.topic}` });
  const text = agent ? card.text : medCardText(card);
  const mini_ = medMini(mini);
  if (mini_) mini_.href = "#labs";
  return el("article", `med-now kind-${card.kind}`, el("span", `med-tag tag-${card.kind}`, tr(`medical.kinds.${card.kind}`)),
    el("p", "med-now-text", text), mini_, link);
}

// One small bar per year, coloured by what happened that year in the topic.
function medStrip(topic, first, last) {
  const strip = el("div", "med-strip");
  const byYear = Object.fromEntries(topic.strip.map((s) => [s.year, s]));
  for (let year = first; year <= last; year += 1) {
    const s = byYear[year] || { kind: null, kinds: [] };
    const bar = el("span", `med-strip-bar${s.kind ? " kind-" + s.kind : ""}`);
    bar.title = s.kind ? tr("medical.stripYear", { year, what: s.kinds.map((k) => tr(`medical.events.${k}`)).join(", ") }) : tr("medical.stripNone", { year });
    strip.append(bar);
  }
  return el("div", "med-strip-row", strip, el("span", "med-strip-years", el("small", null, String(first)), el("small", null, String(last))));
}

function medStatusPick(topic) {
  const select = el("select", `med-status status-${topic.status}`);
  select.setAttribute("aria-label", tr("medical.statusLabel", { topic: medTopicName(topic.id) }));
  select.append(Object.assign(el("option", null, tr("medical.statusAuto")), { value: "" }),
    ...["open", "watch", "calm", "past"].map((s) => Object.assign(el("option", null, tr(`medical.statuses.${s}`)), { value: s })));
  select.value = topic.status_by === "person" ? topic.status : "";
  if (topic.status_by !== "person") select.options[0].textContent = tr(`medical.statuses.${topic.status}`);
  select.addEventListener("click", (event) => event.stopPropagation());
  select.addEventListener("change", async () => {
    select.disabled = true;
    try {
      await postJSON("/api/medical/topic", { topic: topic.id, status: select.value || null });
      await loadMedical(true);
    } catch (_) { select.disabled = false; }
  });
  return select;
}

function medTopicCard(topic, data, entriesById) {
  const card = el("article", `med-topic status-${topic.status}`);
  const quote = topic.summary ? el("p", "med-topic-summary", topic.summary.text)
    : topic.quote ? medQuote(topic.quote.lines, "med-quote med-topic-quote") : null;
  const meta = [topic.entries.length ? tr("medical.topicMeta", { count: topic.entries.length, year: topic.since }) : tr("medical.topicLabsOnly", { year: topic.since }),
    topic.last_exam ? tr("medical.lastExam", { date: yearDay(topic.last_exam) }) : "", topic.last_lab ? tr("medical.lastLab", { date: yearDay(topic.last_lab) }) : ""];
  const open = Object.assign(el("a", "med-topic-open", el("h3", null, medTopicName(topic.id))), { href: `#medical/topic-${topic.id}` });
  card.append(...[el("div", "med-topic-head", open, el("span", `med-pill status-${topic.status}`, tr(`medical.statuses.${topic.status}`))),
    quote, medStrip(topic, data.first_year, Number(today.slice(0, 4))),
    el("p", "med-topic-meta", meta.filter(Boolean).join(" · ")),
    el("div", "med-topic-foot", el("small", null, tr(`medical.statusBy.${topic.status_by}`)), medStatusPick(topic))].filter(Boolean));
  card.addEventListener("click", (event) => { if (!event.target.closest("a, select")) location.hash = `#medical/topic-${topic.id}`; });
  return card;
}

function medTopicDetail(topic, entriesById) {
  const entries = topic.entries.map((id) => entriesById[id]).filter(Boolean).reverse();
  const close = Object.assign(el("a", "med-close", tr("medical.close")), { href: "#medical" });
  const block = el("section", "lab-block med-topic-detail", el("div", "med-timeline-head", el("h2", null, tr("medical.topicEntries", { topic: medTopicName(topic.id) })), close),
    entries.length ? el("div", "med-year-entries", ...entries.map(medEntryCard)) : el("p", "card-detail", tr("medical.noTopicEntries")));
  block.id = `topic-${topic.id}`;
  return block;
}

// «Timeline»: compact chips «date · title» by year; findings and treatment outlined. A chip opens its entry above.
function medTimeline(data) {
  const block = el("section", "lab-block med-timeline");
  const pick = (key, options, all) => {
    const select = el("select");
    select.setAttribute("aria-label", all);
    select.append(Object.assign(el("option", null, all), { value: "" }), ...options.map(([value, label]) => Object.assign(el("option", null, label), { value })));
    select.value = options.some(([value]) => value === medFilter[key]) ? medFilter[key] : "";
    select.addEventListener("change", () => { medFilter[key] = select.value; block.replaceWith(medTimeline(data)); });
    return select;
  };
  const filters = el("div", "med-filters", pick("type", data.types.map((type) => [type, tr(`medical.types.${type}`)]), tr("medical.allTypes")),
    data.specialties.length ? pick("specialty", data.specialties.map((s) => [s, s]), tr("medical.allSpecialists")) : null);
  const shown = data.entries.filter((e) => (!medFilter.type || e.type === medFilter.type) && (!medFilter.specialty || e.specialty === medFilter.specialty));
  const years = [];
  for (const entry of shown) {
    const year = entry.date.slice(0, 4);
    if (!years.length || years[years.length - 1].year !== year) years.push({ year, entries: [] });
    years[years.length - 1].entries.push(entry);
  }
  const opened = routeDetail && routeDetail.startsWith("entry-") ? data.entries.find((e) => `entry-${e.id}` === routeDetail) : null;
  const chip = (entry) => {
    const a = el("a", `med-chip event-${entry.event}${opened === entry ? " on" : ""}`, el("time", null, shortDay(entry.date)), el("span", null, entry.title));
    a.href = `#medical/entry-${entry.id}`;
    a.title = [tr(`medical.types.${entry.type}`), medTopicName(entry.topic), tr(`medical.events.${entry.event}`)].join(" · ");
    return a;
  };
  block.append(el("div", "med-timeline-head", el("div", null, el("h2", null, tr("medical.timelineTitle")), el("p", "card-detail", tr("medical.timelineLede"))), filters));
  if (opened) block.append(el("div", "med-opened", medEntryCard(opened), Object.assign(el("a", "med-close", tr("medical.close")), { href: "#medical" })));
  block.append(shown.length ? el("div", "med-chip-years", ...years.map((y) => el("div", "med-chip-year", el("strong", "med-year-label", y.year),
    el("div", "med-chips", ...y.entries.map(chip))))) : el("p", "card-detail", tr("medical.nothingFound")));
  return block;
}

function renderMedical() {
  const view = $("view-medical");
  const head = sectionHead(tr("nav.medical"), tr("records.medical.title"), tr("records.medical.lede"));
  const data = medicalData;
  if (!data) { view.replaceChildren(head, el("p", "card-detail", tr("medical.loading"))); return; }
  const parts = [head];
  const files = medFilesCard(data);
  const toFiles = el("button", "lab-show-files", tr("medical.showFiles"));
  toFiles.type = "button";
  toFiles.addEventListener("click", () => files.scrollIntoView({ behavior: "smooth", block: "start" }));
  const first = data.entries.length ? data.entries[data.entries.length - 1].date.slice(0, 4) : null;
  const updated = data.updated ? yearDay(String(data.updated).slice(0, 10)) : "—";
  if (data.entries.length) {
    parts.push(el("p", "med-retold", data.agent ? tr("medical.agentLine", { model: data.agent.model, date: yearDay(zoneDay(data.agent.written)), updated })
      : tr("medical.rulesLine", { updated })));
  }
  parts.push(el("div", "lab-latest-line", el("p", "lab-latest", statIcon("pill"), el("span", null, [tr("medical.entries", { count: data.entries.length }),
    first ? tr("medical.since", { year: first }) : "", tr("medical.documents", { count: data.files.length }),
    data.queue.length ? tr("medical.waitingCount", { count: data.queue.length }) : ""].filter(Boolean).join(" · "))), toFiles));
  if (data.queue.length) {
    parts.push(el("article", "card lab-queue med-queue", el("h2", null, tr("medical.queueTitle"), el("span", "lab-count", num(data.queue.length))),
      el("p", "card-detail", tr("medical.queueLede")), ...data.queue.map(medQueueItem)));
  }
  if (!data.entries.length && !data.files.length && !Object.keys(data.profile || {}).length) {
    parts.push(el("div", "record-grid", listCard(tr("records.whatTitle"), trList("records.medical.what")),
      listCard(tr("records.putTitle"), trList("records.medical.put"))));
  }
  const agentCards = data.agent_actions || [];
  const cards = agentCards.length ? agentCards : data.actions || [];
  const minis = data.labs_mini || {};
  if (data.entries.length || cards.length) {
    parts.push(el("section", "lab-block", el("h2", null, tr("medical.nowTitle")), el("p", "card-detail", tr("medical.nowLede")),
      cards.length ? el("div", "med-now-grid", ...cards.map((card) => medNowCard(card, minis[card.lab], agentCards.length > 0)))
        : el("p", "card-detail", tr("medical.noNow"))));
  }
  const entriesById = Object.fromEntries(data.entries.map((e) => [e.id, e]));
  if ((data.topics || []).length) {
    parts.push(el("section", "lab-block", el("h2", null, tr("medical.topicsTitle")), el("p", "card-detail", tr("medical.topicsLede")),
      el("div", "med-topic-grid", ...data.topics.map((t) => medTopicCard(t, data, entriesById)))));
    const chosen = routeDetail && routeDetail.startsWith("topic-") ? data.topics.find((t) => `topic-${t.id}` === routeDetail) : null;
    if (chosen) parts.push(medTopicDetail(chosen, entriesById));
  }
  parts.push(el("div", "med-facts-grid",
    medFacts(tr("medical.conditionsTitle"), data.conditions, (c) => [c.name, c.since].filter(Boolean).join(" · ")),
    medFacts(tr("medical.medicinesTitle"), data.medicines, (m) => [m.name, m.dose, m.schedule].filter(Boolean).join(" · ")),
    medFacts(tr("medical.allergiesTitle"), data.allergies.map((a) => ({ ...a, source: "questionnaire" })), (a) => [a.name, a.reaction].filter(Boolean).join(" · ")),
    medFacts(tr("medical.vaccinationsTitle"), data.vaccinations, (v) => [v.name, v.date && v.date.length === 10 ? yearDay(v.date) : v.date].filter(Boolean).join(" · "))));
  if (data.entries.length) parts.push(medTimeline(data));
  parts.push(medProfileCard(data), files);
  parts.push(el("p", "record-private", statIcon("folder"), el("span", null, tr("medical.private"))));
  view.replaceChildren(...parts);
  if (routeDetail) {
    const target = document.getElementById(routeDetail);
    if (target) {
      target.classList.add("focus");
      requestAnimationFrame(() => target.scrollIntoView({ block: routeDetail.startsWith("topic-") ? "start" : "center" }));
    }
  }
}

// ——— «Overview»: the agent's short state of things (overview.py), or the facts the page computes without a model ———
function ovRef(ref, info) {
  const [kind, ...rest] = ref.split(":");
  const key = rest.join(":");
  const label = info[ref] && info[ref].label;
  const link = (text, href) => Object.assign(el("a", "ov-ref", text), { href });
  if (kind === "entry") return link(label || tr("overview.refMedical"), `#medical/entry-${key}`);
  if (kind === "lab") return link(label ? (info[ref].series ? tr(`labs.analytes.${info[ref].series}`) : label) : tr("overview.refLabs"), "#labs");
  if (kind === "labday") return link(tr("overview.refLabday", { date: yearDay(key) }), "#labs");
  if (kind === "file") {
    const [folder, ...name] = key.split("/");
    const a = link(name.join("/"), `/api/${folder === "labs" ? "labs" : "medical"}/file?name=${encodeURIComponent(name.join("/"))}`);
    a.target = "_blank";
    a.rel = "noopener";
    return a;
  }
  if (kind === "device") return link(key, "#charts");
  if (kind === "metric") return link(tr(`metrics.${key}`), "#charts");
  if (kind === "profile") return link(tr("overview.refProfile"), "#medical/profile");
  if (kind === "folder") return link(tr(key === "labs" ? "overview.refLabs" : "overview.refMedical"), `#${key === "labs" ? "labs" : "medical"}`);
  return link(tr("overview.refAgent"), "#agent");
}

function ovDigits(value) { return Math.abs(value) >= 100 ? 0 : 1; }

function ovFactText(fact) {
  const p = fact.params || {};
  const names = (series) => series.map((s) => (s.series ? tr(`labs.analytes.${s.series}`) : s.name)).join(", ");
  switch (fact.key) {
    case "labDay": return tr("overview.facts.labDay", { ...p, date: fullDay(p.date), tests: num(p.tests), outside: num(p.outside), further: num(p.further), closer: num(p.closer) });
    case "entry": return tr("overview.facts.entry", { type: tr(`medical.types.${p.type}`), title: p.title, date: yearDay(p.date) });
    case "week": return tr("overview.facts.week", { label: tr(`metrics.${p.metric}`), source: p.source,
      now: unitText(p.now, p.unit, ovDigits(p.now)), before: unitText(p.before, p.unit, ovDigits(p.before)) });
    case "profile": return tr("overview.facts.profile", { date: yearDay(p.date) });
    case "followup": case "followupPassed": case "followupTopic": return tr(`overview.facts.${fact.key}`, { what: p.what, due: fullDay(p.due), title: p.title });
    case "noRepeat": return tr("overview.facts.noRepeat", { name: p.series ? tr(`labs.analytes.${p.series}`) : p.name, date: yearDay(p.date) });
    case "labTopic": return tr("overview.facts.labTopic", { group: tr(`labs.groups.${p.group}`), question: tr(`labs.questions.${p.state}`, { names: names(p.series || []) }) });
    case "oldLabs": return tr("overview.facts.oldLabs", { date: fullDay(p.date) });
    case "deviceOld": return tr("overview.facts.deviceOld", { source: p.source, date: yearDay(p.date) });
    default: return tr(`overview.facts.${fact.key}`, p);
  }
}

function ovLine(text, refs, info) {
  return el("li", "ov-line", el("p", null, text), el("span", "ov-refs", ...refs.map((ref) => ovRef(ref, info))));
}

function ovSections(sections, line) {
  return el("div", "ov-grid", ...["changed", "due", "topics", "missing"].map((key) => el("article", `card ov-card ov-${key}`,
    el("h2", null, tr(`overview.sections.${key}`)),
    (sections[key] || []).length ? el("ul", "ov-lines", ...sections[key].map(line)) : el("p", "card-detail", tr(`overview.empty.${key}`)))));
}

// A small chart on a time scale. The lines are SVG stretched to the box; dots, marks and labels are HTML, so they stay round.
// o: {points: [{t, v, cls?, title?, href?}], line, dots, extra: [{points, cls}], band: {low, high}, from, to, height, bare, axis, unit}
function ovPlot(o) {
  const box = el("div", `ov-plot${o.bare ? " bare" : ""}`);
  const area = el("div", "ov-plot-area");
  area.style.height = `${o.height || 120}px`;
  box.append(area);
  const all = [o.points, ...(o.extra || []).map((s) => s.points)].flat();
  if (!all.length) return box;
  const from = o.from !== undefined ? o.from : Math.min(...all.map((p) => p.t)), to = o.to !== undefined ? o.to : Math.max(...all.map((p) => p.t));
  const band = o.band && (Number.isFinite(o.band.low) || Number.isFinite(o.band.high)) ? o.band : null;
  const values = all.map((p) => p.v).concat(band ? [band.low, band.high] : []).filter(Number.isFinite);
  let low = Math.min(...values), high = Math.max(...values);
  if (low === high) { low -= 1; high += 1; }
  const pad = (high - low) * 0.12;
  low -= pad; high += pad;
  const x = (t) => ((t - from) / (to - from || 1)) * 100, y = (v) => (1 - (v - low) / (high - low)) * 100;
  const graph = svg("svg", { viewBox: "0 0 100 100", preserveAspectRatio: "none", class: "ov-plot-svg", "aria-hidden": "true" });
  if (band) {
    const top = Number.isFinite(band.high) ? y(band.high) : 0, bottom = Number.isFinite(band.low) ? y(band.low) : 100;
    graph.append(svg("rect", { x: 0, y: top.toFixed(2), width: 100, height: Math.max(0.3, bottom - top).toFixed(2), class: "ov-band" }));
  }
  if (o.axis) {
    for (const tick of ovTicks(from, to, o.axis)) graph.append(svg("line", { x1: x(tick.t).toFixed(2), x2: x(tick.t).toFixed(2), y1: 0, y2: 100, class: "ov-gridline" }));
  }
  const draw = (points, cls) => graph.append(svg("polyline", { points: points.map((p) => `${x(p.t).toFixed(2)},${y(p.v).toFixed(2)}`).join(" "),
    class: `ov-line ${cls || ""}`, "vector-effect": "non-scaling-stroke" }));
  if (o.line && o.points.length > 1) draw(o.points, o.lineClass);
  for (const s of o.extra || []) if (s.points.length > 1) draw(s.points, s.cls);
  area.append(graph);
  if (o.dots !== false) {
    for (const p of o.points) {
      const dot = el(p.href ? "a" : "span", `ov-dot ${p.cls || ""} ${o.dotClass || ""}`);
      dot.style.left = `${x(p.t)}%`;
      dot.style.top = `${y(p.v)}%`;
      if (p.title) dot.title = p.title;
      if (p.href) dot.href = p.href;
      area.append(dot);
    }
  }
  if (!o.bare) {
    const fmt = o.format || ((v) => num(v, medDigits(v)));
    area.append(el("span", "ov-ylab ov-ylab-top", fmt(high - pad)), el("span", "ov-ylab ov-ylab-bottom", fmt(low + pad)));
  }
  if (o.marks && o.marks.length) {
    const row = el("div", "ov-marks");
    for (const m of o.marks) {
      const mark = el("a", `ov-mark ${m.cls || ""}`);
      mark.style.left = `${x(m.t)}%`;
      mark.title = m.title || "";
      if (m.href) mark.href = m.href;
      row.append(mark);
    }
    box.append(row);
  }
  if (o.axis) box.append(ovAxis(from, to, o.axis));
  return box;
}

// Year (or month) ticks between two moments, labelled in the middle of their span.
function ovTicks(from, to, kind) {
  const out = [];
  const start = new Date(from);
  let year = start.getUTCFullYear(), month = kind === "months" ? start.getUTCMonth() + 1 : 0;
  for (;;) {
    if (kind === "months" && month > 11) { year += 1; month = 0; }
    const t = Date.UTC(year, month, 1);
    if (t > to) break;
    if (t >= from) out.push({ t, year, month });
    if (kind === "months") month += 1; else year += 1;
  }
  return out;
}

function ovAxis(from, to, kind) {
  const axis = el("div", "ov-axis");
  const ticks = ovTicks(from, to, kind);
  const edges = [from, ...ticks.map((t) => t.t), to];
  const every = kind === "years" ? Math.max(1, Math.ceil(ticks.length / 10)) : 2;
  edges.slice(0, -1).forEach((start, n) => {
    const end = edges[n + 1];
    if (end - start < (kind === "years" ? 120 : 10) * dayMs) return;
    const d = new Date(start);
    if (n % every && kind === "months") return;
    const label = el("span", null, kind === "years" ? String(d.getUTCFullYear()) : dateText(new Date(start).toISOString().slice(0, 10), { month: "short" }));
    label.style.left = `${(((start + end) / 2 - from) / (to - from)) * 100}%`;
    axis.append(label);
  });
  return axis;
}

const ovYearSpan = (h) => [Date.UTC(h.first_year, 0, 1), Date.UTC(Number(h.today.slice(0, 4)) + 1, 0, 1)];

function ovKpiCard(k) {
  const label = k.basis === "lab" ? tr(`labs.analytes.${k.key}`) : tr(`metrics.${k.key}`);
  const digits = k.basis === "lab" ? medDigits(k.last.v) : 1;
  const when = k.first.year ? String(k.first.year) : dateText(`${k.first.month}-01`, { month: "short", year: "numeric" });
  const arrow = k.delta > 0 ? "↑" : k.delta < 0 ? "↓" : "→";
  const points = k.points.map((p) => ({ t: Date.parse(p.date), v: p.v, cls: p.out ? "out" : "" }));
  return el("article", "card ov-kpi", el("p", "ov-kpi-label", label),
    el("p", "ov-kpi-value", el("strong", null, num(k.last.v, digits)), el("small", null, k.unit), k.flag ? el("span", "med-pill status-open", tr("overview.outside")) : null),
    el("p", "ov-kpi-delta", `${arrow}${num(Math.abs(k.delta), digits)} · ${tr("overview.wasIn", { value: num(k.first.v, digits), when })}`),
    ovPlot({ points, line: true, dots: k.basis === "lab", height: 40, bare: true }));
}

function ovLanes(h) {
  const [from, to] = ovYearSpan(h);
  const block = el("section", "lab-block ov-lanes", el("h2", null, tr("overview.lanesTitle")), el("p", "card-detail", tr("overview.lanesLede")));
  const rows = el("div", "ov-lane-rows");
  const pos = (day) => `${((Date.parse(day) - from) / (to - from)) * 100}%`;
  for (const lane of h.lanes) {
    const track = el("div", "ov-lane-track");
    for (const tick of ovTicks(from, to, "years")) {
      const line = el("span", "ov-lane-tick");
      line.style.left = `${((tick.t - from) / (to - from)) * 100}%`;
      track.append(line);
    }
    for (const lab of lane.labs) {
      const sq = Object.assign(el("a", `ov-lane-lab${lab.out ? " out" : ""}`), { href: "#labs", title: `${yearDay(lab.date)} · ${tr(`medical.events.${lab.out ? "lab_out" : "lab_in"}`)}` });
      sq.style.left = pos(lab.date);
      track.append(sq);
    }
    for (const e of lane.events) {
      const mark = Object.assign(el("a", `ov-lane-event kind-${e.kind}`), { href: `#medical/entry-${e.entry}`,
        title: `${yearDay(e.date)} · ${e.title} · ${tr(`medical.events.${e.kind}`)}` });
      mark.style.left = pos(e.date);
      track.append(mark);
    }
    rows.append(el("div", "ov-lane", el("a", "ov-lane-name", Object.assign(el("span", null, medTopicName(lane.topic))),
      el("span", `med-pill status-${lane.status}`, tr(`medical.statuses.${lane.status}`))), track));
    rows.lastChild.firstChild.href = `#medical/topic-${lane.topic}`;
  }
  const legend = el("p", "ov-legend", ...["finding", "treatment", "exam", "resolved", "lab_in", "lab_out"].map((k) =>
    el("span", null, el("i", `ov-key kind-${k}`), tr(`medical.events.${k}`))));
  block.append(rows, el("div", "ov-lane", el("span"), ovAxis(from, to, "years")), legend);
  return block;
}

function ovWeight(h) {
  const [from, to] = ovYearSpan(h);
  const w = h.weight;
  const marks = w.marks.map((m) => ({ t: Date.parse(m.date), cls: `kind-${m.kind}`, title: `${yearDay(m.date)} · ${m.title}`, href: `#medical/entry-${m.entry}` }));
  const parts = [el("h2", null, tr("overview.weightTitle")), el("p", "card-detail", tr("overview.weightLede"))];
  parts.push(el("p", "ov-chart-title", tr("metrics.weight")), ovPlot({ points: w.weight.map((p) => ({ t: Date.parse(`${p.month}-15`), v: p.v,
    title: `${dateText(`${p.month}-01`, { month: "long", year: "numeric" })} · ${unitText(p.v, "kg", 1)}` })), line: true, dotClass: "small", from, to, height: 170, axis: "years", marks }));
  if (w.fat.length > 1) parts.push(el("p", "ov-chart-title", tr("overview.fatTitle")), ovPlot({ points: w.fat.map((p) => ({ t: Date.parse(`${p.month}-15`), v: p.v,
    title: `${dateText(`${p.month}-01`, { month: "long", year: "numeric" })} · ${num(p.v, 1)} %` })), line: true, lineClass: "fat", dotClass: "small fat", from, to, height: 100, axis: "years" }));
  if (w.years.length) parts.push(el("p", "ov-chart-title", tr("overview.yearMedians")), el("div", "ov-year-medians",
    ...w.years.map((y) => el("span", null, el("small", null, String(y.year)), el("strong", null, unitText(y.v, "kg", 1))))));
  return el("section", "lab-block ov-weight", ...parts);
}

function ovLabs(h) {
  const [from, to] = ovYearSpan(h);
  return el("section", "lab-block", el("h2", null, tr("overview.labsTitle")), el("p", "card-detail", tr("overview.labsLede")),
    el("div", "ov-lab-grid", ...h.labs.map((lab) => el("article", "card ov-lab", el("p", "ov-kpi-label", tr(`labs.analytes.${lab.key}`), el("small", null, lab.unit)),
      ovPlot({ points: lab.points.map((p) => ({ t: Date.parse(p.date), v: p.v, cls: p.out ? "out" : "", title: `${yearDay(p.date)} · ${num(p.v, medDigits(p.v))} ${lab.unit}`, href: "#labs" })),
        line: true, band: { low: lab.low, high: lab.high }, from, to, height: 90, axis: "years" }),
      el("p", "ov-lab-meta", tr("overview.labsOutside", { out: num(lab.outside), count: num(lab.count), year: lab.since }))))));
}

function ovDevices(h) {
  const source = [...new Set(h.devices.map((d) => d.source))].join(", ");
  const from = Date.parse(addDays(h.today, -365)), to = Date.parse(h.today);
  return el("section", "lab-block", el("h2", null, tr("overview.devicesTitle", { source })), el("p", "card-detail", tr("overview.devicesLede")),
    el("div", "ov-lab-grid ov-device-grid", ...h.devices.map((d) => {
      const unit = d.metric === "sleep_minutes" ? "min" : d.metric === "steps" ? "steps" : d.metric.startsWith("hrv") ? "ms" : "bpm";
      const last = d.average[d.average.length - 1];
      const fmt = (v) => (unit === "min" ? hoursText(v) : num(v, 0));
      return el("article", "card ov-lab", el("p", "ov-kpi-label", tr(`metrics.${d.metric}`)),
        el("p", "ov-kpi-value", el("strong", null, fmt(last.v)), el("small", null, unit === "min" ? "" : unitParts(1, unit)[1])),
        ovPlot({ points: d.points.map((p) => ({ t: Date.parse(p.date), v: p.v })), dotClass: "faint", from, to, height: 90, axis: "months", format: fmt,
          extra: [{ points: d.average.map((p) => ({ t: Date.parse(p.date), v: p.v })), cls: "average" }] }));
    })));
}

function ovYears(h) {
  return el("section", "lab-block", el("h2", null, tr("overview.byYearTitle")), el("div", "ov-years", ...h.years.map((y) => el("div", "ov-year",
    el("strong", "med-year-label", String(y.year)),
    el("div", null, el("p", "ov-year-line", [tr("overview.yearLine", { entries: num(y.entries), labs: num(y.lab_dates) }),
      y.weight ? tr("overview.yearWeight", { weight: unitText(y.weight, "kg", 1) }) : ""].filter(Boolean).join(" · ")),
    y.events.length ? el("ul", "ov-year-events", ...y.events.map((e) => el("li", null, Object.assign(el("a", `med-chip event-${e.event}`,
      el("time", null, shortDay(e.date)), el("span", null, e.title)), { href: `#medical/entry-${e.entry}` }),
      el("small", null, [tr(`medical.types.${e.type}`), medTopicName(e.topic)].join(" · "))))) : null)))));
}

function renderOverview() {
  const view = $("view-overview");
  const data = overviewData;
  const h = data && data.history;
  const counts = h && h.counts;
  const any = counts && (counts.entries || counts.lab_dates || counts.weigh_ins);
  const head = any ? sectionHead(tr("nav.overview"), tr("overview.historyTitle", { year: h.first_year }),
    tr("overview.historyLine", { entries: num(counts.entries), labs: num(counts.lab_dates), weighins: num(counts.weigh_ins) }))
    : sectionHead(tr("nav.overview"), tr("overview.title"), tr("overview.lede"));
  if (!data) { view.replaceChildren(head, el("p", "card-detail", tr("labs.loading"))); return; }
  const info = data.refs || {};
  const parts = [head];
  const agent = data.agent;
  const daily = data.daily || {};
  const dailyLine = daily.checked ? tr(daily.last === "quiet" ? "overview.dailyQuiet" : "overview.dailyChanged", { date: yearDay(zoneDay(daily.checked)) })
    : tr("overview.dailyNever");
  if (h && h.kpis.length) parts.push(el("div", "ov-kpis", ...h.kpis.map(ovKpiCard)));
  parts.push(el("div", "ov-status", el("h2", null, tr("overview.agentTitle")), el("p", "lab-latest", statIcon("calendar"), el("span", null, agent
    ? tr("overview.byAgent", { date: `${yearDay(zoneDay(agent.written))} ${fmtTime(agent.written)}`, model: agent.model }) : tr("overview.factsOnly"))),
  el("p", "card-detail", dailyLine), agent && agent.language && agent.language !== lang ? el("p", "card-detail", tr("overview.otherLanguage")) : null));
  const factLine = (fact) => ovLine(ovFactText(fact), fact.refs || [], info);
  if (agent) {
    parts.push(ovSections(agent.sections || {}, (item) => ovLine(item.text, item.refs || [], info)));
    parts.push(el("details", "ov-facts", el("summary", null, tr("overview.factsTitle")), ovSections(data.facts || {}, factLine)));
  } else {
    parts.push(ovSections(data.facts || {}, factLine));
  }
  if (h && h.lanes.length) parts.push(ovLanes(h));
  if (h && h.weight.weight.length > 1) parts.push(ovWeight(h));
  if (h && h.labs.length) parts.push(ovLabs(h));
  if (h && h.devices.length) parts.push(ovDevices(h));
  if (h && h.years.length) parts.push(ovYears(h));
  else parts.push(el("p", "card-detail", tr("overview.noHistory")));
  const now = recordsNowCard();
  if (now) parts.push(el("div", "record-grid ov-now", now));
  parts.push(el("p", "record-private", statIcon("folder"), el("span", null, tr("records.private"))));
  view.replaceChildren(...parts);
}
