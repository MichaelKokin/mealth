// MEALTH page. Every number is drawn with its source and date; a card without them is not drawn at all.
"use strict";

const TEXT = {
  ru: {
    motto: "Данные лежат на этом Маке. У каждой цифры — источник и дата.",
    sources: "Источники", via: "через", today: "сегодня, день не закончен", also: "ещё",
    empty: "Пока нет данных. Подключи источник: python3 -m mealth sync или import-apple.",
    demo: "Демо-данные: это не измерения, а пример для показа.",
    fine: "MEALTH ничего не отправляет из этого Мака. Расчёты помечены как расчёты, оценки устройств подписаны их именами. Это не медицинский прибор.",
    day: "День", value: "Значение", source: "Источник", rows: "записей", last: "последняя дата", fetched: "получено",
    energyTitle: "Расход по балансу энергии",
    energyNeed: (f) => `Нужно ≥${f.need_food_days || 7} полных дней дневника (есть ${f.food_days || 0})` +
      (f.weigh_days !== undefined ? `, ≥${f.need_weigh_days || 6} дней взвешиваний (есть ${f.weigh_days})` : "") +
      (f.fat === false ? " и доля жира с весов" : "") + ".",
    energyLine: (f) => `${num(f.eaten)} съедено ` + (f.stores <= 0 ? `+ ${num(-f.stores)} из запасов тела` : `− ${num(f.stores)} ушло в запасы`) +
      ` = ${num(f.kcal)} ккал/день ± ${num(f.range)}`,
    energyProv: (s, f) => `Расчёт MEALTH: дневник (${s.food.join(", ") || "—"}) и весы (${s.scale || "—"}), ${fmtDay(f.from)}–${fmtDay(f.to)}; правило Форбса, Hall 2008.`,
    live: "сейчас", hours: "ч", minutes: "мин", computed: "расчёт",
  },
  en: {
    motto: "Data stays on this Mac. Every number shows its source and date.",
    sources: "Sources", via: "via", today: "today, day not over", also: "also",
    empty: "No data yet. Connect a source: python3 -m mealth sync or import-apple.",
    demo: "Demo data: an example for show, not measurements.",
    fine: "MEALTH sends nothing off this Mac. Calculations are labelled as such, device estimates carry the device name. Not a medical device.",
    day: "Day", value: "Value", source: "Source", rows: "rows", last: "last day", fetched: "fetched",
    energyTitle: "Energy spent by balance",
    energyNeed: (f) => `Needs ≥${f.need_food_days || 7} complete diary days (have ${f.food_days || 0})` +
      (f.weigh_days !== undefined ? `, ≥${f.need_weigh_days || 6} weigh-in days (have ${f.weigh_days})` : "") +
      (f.fat === false ? " and body fat from the scale" : "") + ".",
    energyLine: (f) => `${num(f.eaten)} eaten ` + (f.stores <= 0 ? `+ ${num(-f.stores)} from body stores` : `− ${num(f.stores)} into body stores`) +
      ` = ${num(f.kcal)} kcal/day ± ${num(f.range)}`,
    energyProv: (s, f) => `MEALTH calculation: diary (${s.food.join(", ") || "—"}) and scale (${s.scale || "—"}), ${fmtDay(f.from)}–${fmtDay(f.to)}; Forbes rule, Hall 2008.`,
    live: "now", hours: "h", minutes: "min", computed: "calculated",
  },
};
let lang = "ru";
let zone; // the person's time zone from mealth.json: days and times are shown in it, not in the browser's
const num = (n) => Number(n).toLocaleString(lang === "en" ? "en-GB" : "ru-RU");
const UNIT_RU = { kg: "кг", kcal: "ккал", min: "мин", bpm: "уд/мин", cm: "см", g: "г", ms: "мс", "/min": "/мин" };
const t = () => TEXT[lang];
const $ = (id) => document.getElementById(id);

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === "class") node.className = value; else node.setAttribute(key, value);
  }
  for (const child of children) if (child !== null && child !== undefined) node.append(child);
  return node;
}

function fmtDay(day) {
  if (!day) return "";
  const [y, m, d] = day.split("-");
  return lang === "en" ? new Date(Number(y), Number(m) - 1, Number(d)).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : `${d}.${m}.${y}`;
}

function fmtTime(iso) {
  if (!iso) return "";
  return new Date(iso).toLocaleTimeString(lang === "en" ? "en-GB" : "ru-RU", { hour: "2-digit", minute: "2-digit", timeZone: zone });
}

function fmtValue(card, value) {
  if (card.metric === "sleep_minutes") {
    const h = Math.floor(value / 60), m = Math.round(value % 60);
    return [`${h} ${t().hours} ${m}`, t().minutes];
  }
  const number = Number(value).toLocaleString(lang === "en" ? "en-GB" : "ru-RU",
    { minimumFractionDigits: card.decimals, maximumFractionDigits: card.decimals });
  const unit = card.unit === "score" || card.unit === "steps" || card.unit === "strain" ? "" : card.unit;
  return [number, lang === "ru" ? (UNIT_RU[unit] || unit) : unit];
}

function spark(points) {
  if (!points || points.length < 2) return null;
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 200 34");
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("class", "spark");
  svg.setAttribute("aria-hidden", "true");
  const values = points.map((p) => p.value);
  const min = Math.min(...values), max = Math.max(...values), span = max - min || 1;
  const xy = points.map((p, i) => [i / (points.length - 1) * 196 + 2, 30 - (p.value - min) / span * 26]);
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", xy.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join(""));
  const dot = document.createElementNS(ns, "circle");
  const [lx, ly] = xy[xy.length - 1];
  dot.setAttribute("cx", lx); dot.setAttribute("cy", ly); dot.setAttribute("r", "2.6");
  svg.append(path, dot);
  return svg;
}

function provenance(row) {
  // The rule of the page: no source or no date, no number.
  if (!row.source || !row.day) return null;
  const when = fmtDay(row.day) + (row.time ? ", " + fmtTime(row.time) : "");
  const line = el("div", { class: "prov" }, el("b", {}, row.source), " · " + when);
  if (row.via && row.via !== row.source) line.append(` · ${t().via} ${row.via}`);
  return line;
}

function card(item) {
  const prov = provenance(item);
  if (!prov) return null;
  const [number, unit] = fmtValue(item, item.value);
  const node = el("button", { class: "card", type: "button" },
    el("div", { class: "label" }, item.label,
      item.kind === "computed" ? el("span", { class: "tag" }, t().computed) : null,
      item.today && item.summed ? el("span", { class: "tag partial" }, t().today) : null),
    el("div", { class: "value" }, number, unit ? el("small", {}, unit) : null),
    prov);
  if (item.others && item.others.length) {
    node.append(el("div", { class: "others" }, `${t().also}: ` + item.others.map((o) => `${o.source}${o.source === item.source ? ` (${o.route})` : ""} ${fmtValue(item, o.value).join(" ")}`).join(" · ")));
  }
  const line = spark(item.spark);
  if (line) node.append(line);
  node.addEventListener("click", () => openDetail(item));
  return node;
}

async function openDetail(item) {
  const reply = await fetch(`/api/series?metric=${encodeURIComponent(item.metric)}&days=120`).then((r) => r.json());
  const body = $("detail-body");
  body.replaceChildren();
  const table = el("table", {}, el("tr", {}, el("th", {}, t().day), el("th", {}, t().value), el("th", {}, t().source)));
  for (const row of reply.rows.slice().reverse()) {
    if (!row.source || !row.day) continue;
    table.append(el("tr", {},
      el("td", {}, fmtDay(row.day) + (row.time ? " " + fmtTime(row.time) : "")),
      el("td", {}, fmtValue(item, row.value).join(" ")),
      el("td", {}, row.source + (row.via ? ` · ${row.via}` : "") + (row.note ? ` · ${row.note}` : ""))));
  }
  body.append(table);
  $("detail-title").textContent = item.label;
  $("detail").hidden = false;
}

function energyCard(reply) {
  const f = reply.formula || {};
  const node = el("div", { class: "card energy" }, el("div", { class: "label" }, t().energyTitle, el("span", { class: "tag" }, t().computed)));
  if (f.ready) {
    node.append(el("div", { class: "sum" }, t().energyLine(f)), el("div", { class: "prov" }, t().energyProv(reply.sources, f)));
  } else {
    node.append(el("div", { class: "need" }, t().energyNeed(f)));
  }
  return node;
}

async function loadPulse() {
  try {
    const p = await fetch("/api/pulse").then((r) => r.json());
    $("pulse").hidden = !p.live;
    if (p.live) {
      $("pulse-bpm").textContent = p.bpm;
      $("pulse-src").textContent = `${p.source} · ${t().live}`;
    }
  } catch (_) { $("pulse").hidden = true; }
}

async function load() {
  const data = await fetch("/api/summary").then((r) => r.json());
  lang = data.language === "en" ? "en" : "ru";
  zone = data.timezone || undefined;
  document.documentElement.lang = lang;
  $("motto").textContent = t().motto;
  $("fine").textContent = t().fine;
  $("sources-title").textContent = t().sources;
  $("demo").hidden = !data.demo;
  $("demo").textContent = t().demo;
  const main = $("groups");
  main.replaceChildren();
  if (!data.cards.length) main.append(el("p", { class: "empty" }, t().empty));
  for (const group of data.groups) {
    const cards = data.cards.filter((c) => c.group === group.key).map(card).filter(Boolean);
    if (group.key === "food") {
      const reply = await fetch("/api/energy").then((r) => r.json());
      if ((reply.formula && reply.formula.food_days) || cards.length) cards.push(energyCard(reply));
    }
    if (!cards.length) continue;
    main.append(el("section", { class: "group" }, el("h2", {}, group.label), el("div", { class: "cards" }, ...cards)));
  }
  const list = $("sources");
  list.replaceChildren(...data.sources.map((s) => el("li", {},
    el("b", {}, s.source), ` · ${s.via} · ${s.rows} ${t().rows} · ${t().last} ${fmtDay(s.last_day)} · ${t().fetched} ${fmtDay(s.fetched_at.slice(0, 10))}`)));
}

$("detail-close").addEventListener("click", () => { $("detail").hidden = true; });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") $("detail").hidden = true; });
load();
loadPulse();
setInterval(loadPulse, 2000);
setInterval(load, 60000);
