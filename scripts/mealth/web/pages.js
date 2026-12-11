// MEALTH page, part 4 of 5: «About me», «Body» and the three record pages («Overview», «Medical record», «Labs»).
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

// ——— «About me»: the figure on the left, one glass card of current numbers on the right ———
function renderAbout() {
  const data = summaryData, view = $("view-about");
  if (!data) return;
  const cards = cardsByMetric(), profile = data.profile || {};
  const { frame, measured } = Figure.view(cards, (key) => { location.hash = `body/${key}`; });
  const stage = el("div", "about-stage", el("div", "figure-view", frame),
    el("p", "figure-note", measured.length ? tr("about.figureNote") : tr("about.figureEmpty")));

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
  const tapeItems = ["chest", "waist", "hips", "neck", "upper_arm", "thigh", "calf"]
    .map((key) => cardStat(cards[key], "tape", `#body/${key}`, { spark: null, note: null }));

  // Today, live: the pulse beats at its own rate; the day's totals say they are not final.
  const live = pulseState.live;
  const resting = cards.resting_hr || cards.lowest_hr_night;
  const fresh = (c) => c && c.day >= addDays(today, -1);
  const morning = ["recovery_score", "readiness_score", "body_battery"].map((key) => cards[key]).find(fresh);
  const liveItems = [
    live ? { label: tr("about.pulseNow"), icon: "heart", tone: "heart", beat: pulseState.bpm, id: "about-pulse",
      parts: [[whole(pulseState.bpm), tr("units.bpmWord")]], href: "#charts/heart", title: `${pulseState.source} · ${tr("app.now")}` } : null,
    resting ? cardStat(resting, "beats", "#charts/heart", { tone: live ? null : "heart", beat: live ? 0 : resting.value }) : null,
    fresh(cards.steps) ? cardStat(cards.steps, "steps", "#charts/activity") : null,
    fresh(cards.active_kcal) ? cardStat(cards.active_kcal, "flame", "#charts/activity") : null,
    fresh(cards.eaten_kcal) ? cardStat(cards.eaten_kcal, "plate", "#charts/calories") : null,
    morning ? cardStat(morning, "gauge", "#charts") : null,
  ].filter(Boolean).slice(0, 6);

  const sleep = cards.sleep_minutes;
  const week = sleep ? sleep.spark.filter((p) => p.day > addDays(today, -8)).map((p) => p.value) : [];
  const sleepItems = [
    sleep ? { ...cardStat(sleep, "moon", "#charts/sleep"), label: tr("about.lastNight") } : null,
    week.length >= 3 ? { label: tr("about.week"), icon: "moon", href: "#charts/sleep",
      parts: valueParts(sleep, week.reduce((a, b) => a + b, 0) / week.length) } : null,
    cardStat(cards.sleep_score, "gauge", "#charts/sleep"),
    cardStat(cards.hrv_rmssd || cards.hrv_night, "beats", "#charts/heart"),
  ];

  card.append(...[statSection(tr("about.sections.body"), bodyItems), statSection(tr("about.sections.tape"), tapeItems, "tape-stats"),
    statSection(tr("about.sections.live"), liveItems, "tri-stats"), statSection(tr("about.sections.sleep"), sleepItems)].filter(Boolean));

  const fetched = (data.sources || []).map((s) => s.fetched_at).filter(Boolean).sort().pop();
  const foot = el("div", "about-foot");
  if (fetched) foot.append(el("span", "stats-updated", tr("about.updated", { time: `${relDay(new Date(fetched).toLocaleDateString("en-CA", { timeZone: zone }))}, ${fmtTime(fetched)}` })));
  const links = el("nav", "about-links");
  for (const [href, key] of [["#charts", "about.linkCharts"], ["#body", "about.linkBody"], ["#agent", "about.linkAgent"]]) {
    const link = el("a", "corner-link", tr(key), " →");
    link.href = href;
    links.append(link);
  }
  card.append(foot, links);
  view.replaceChildren(el("section", "about", stage, card));
}

// Only the beating number changes every two seconds; the rest of the card stays as it is.
function updateAboutPulse() {
  const item = $("about-pulse");
  if (!item || !pulseState.live) return;
  item.style.setProperty("--bpm", String(pulseState.bpm));
  item.querySelector(".stat-number").textContent = whole(pulseState.bpm);
}

// ——— «Body»: measurement cards beside the history of the chosen one ———
const BODY_CARDS = ["height", "weight", "body_fat", "bmi", "chest", "waist", "hips", "neck", "upper_arm", "thigh", "calf"];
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
  const shown = BODY_CARDS.filter((key) => cards[key] || Figure.STATIONS.includes(key));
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
  const command = `python3 -m mealth body add --day ${today} --waist 84 --source "tape measure"`;
  parts.push(el("article", "card body-add", el("h2", null, tr("body.addTitle")), el("p", "card-detail", tr("body.addText")), copyRow(tr("app.terminal"), command)));
  view.replaceChildren(...parts);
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

function renderRecords(kind) {
  const view = $(`view-${kind}`);
  const records = recordsData || {};
  const head = sectionHead(tr(`nav.${kind}`), tr(`records.${kind}.title`), tr(`records.${kind}.lede`));
  const parts = [head];
  if (kind === "overview") {
    const sources = (summaryData && summaryData.sources) || [];
    const first = sources.map((s) => s.first_day).filter(Boolean).sort()[0];
    const span = first ? Math.round((Date.parse(today) - Date.parse(first)) / dayMs) + 1 : 0;
    const count = (info) => tr("records.files", { count: info && info.files ? info.files.length : 0 });
    // Apple Health: the daily files when they come, else the last export, and a pointer to fresh data when it is old.
    const apple = (summaryData && summaryData.apple) || {};
    const appleLine = apple.live ? nowLine("calendar", tr("records.overview.appleLive", { day: relDay(apple.live) }), "#agent")
      : apple.export ? nowLine("calendar", tr(apple.export < addDays(today, -3) ? "records.overview.appleOld"
        : "records.overview.appleExport", { date: fullDay(apple.export) }), "#agent") : null;
    const now = el("article", "card record-card record-status", el("h2", null, tr("records.nowTitle")),
      nowLine("beats", first ? tr("records.overview.devices", { days: tr("units.days", { count: span }), date: fullDay(first) }) : tr("records.overview.noDevices"), "#charts"),
      appleLine,
      nowLine("pill", tr("records.overview.medical", { files: count(records.medical) }), "#medical"),
      nowLine("flask", tr("records.overview.labs", { files: count(records.labs) }), "#labs"));
    parts.push(el("div", "record-grid", listCard(tr("records.whatTitle"), trList("records.overview.what")),
      listCard(tr("records.putTitle"), trList("records.overview.put")), now));
  } else {
    parts.push(el("div", "record-grid", listCard(tr("records.whatTitle"), trList(`records.${kind}.what`)),
      listCard(tr("records.putTitle"), trList(`records.${kind}.put`), folderPart(records[kind]))));
  }
  parts.push(el("p", "record-private", statIcon("folder"), el("span", null, tr("records.private"))));
  view.replaceChildren(...parts);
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
