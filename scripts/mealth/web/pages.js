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
