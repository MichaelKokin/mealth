// MEALTH page, part 1 of 6: words, numbers, dates and small DOM helpers shared by the other scripts.
// Every word on the page comes from a language dictionary (/lang/<code>.json); English fills in any key a
// translation lacks. Numbers, dates and units are formatted with Intl in the chosen language.
"use strict";

let lang = "en";
let words = {}, english = {}, localeTag = "en-GB";
let zone; // the person's time zone from mealth.json: days and times are shown in it, not in the browser's
let today = new Date().toISOString().slice(0, 10);

// ——— Dictionaries ———
const PLURAL_KEYS = new Set(["zero", "one", "two", "few", "many", "other"]);
const isPlural = (value) => Boolean(value) && typeof value === "object" && !Array.isArray(value) && "other" in value &&
  Object.keys(value).every((key) => PLURAL_KEYS.has(key));

function lookup(tree, key) {
  let node = tree;
  for (const part of key.split(".")) {
    if (node === null || node === undefined || typeof node !== "object" || !(part in node)) return undefined;
    node = node[part];
  }
  return node;
}

// tr("journal.marked", {count: 3}): the text for the key with {placeholders} filled in. A plural value is chosen by
// «count» with the language's own plural rules; {count} itself is written as a number of that language.
function tr(key, params = {}) {
  let value = lookup(words, key);
  if (value === undefined) value = lookup(english, key);
  if (value === undefined) return key;
  if (isPlural(value)) value = value[new Intl.PluralRules(localeTag).select(Number(params.count) || 0)] || value.other;
  if (typeof value !== "string") return value;
  const shown = typeof params.count === "number" ? { ...params, count: num(params.count) } : params;
  return value.replace(/\{(\w+)\}/g, (match, name) => (name in shown ? String(shown[name]) : match));
}
const trList = (key) => { const value = tr(key); return Array.isArray(value) ? value : []; };

async function loadWords(code) {
  const own = await readJSON(`/lang/${encodeURIComponent(code)}.json`);
  english = code === "en" ? own : english.app ? english : await readJSON("/lang/en.json");
  words = own;
  lang = code;
  localeTag = (own._meta && own._meta.locale) || code;
  document.documentElement.lang = code;
}

// ——— Numbers and units ———
const num = (n, digits = 0) => new Intl.NumberFormat(localeTag, { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(n);
const whole = (n) => num(Math.round(n));
const fixed = (value, digits) => num(Math.abs(value), digits);
const signed = (value, digits) => (value > 0 ? "+" : value < 0 ? "−" : "") + fixed(value, digits);
const kcal = (n) => tr("units.kcal", { value: whole(n) });
const bpmText = (n) => tr("units.bpm", { value: whole(n) });
const percent = (value, max) => `${(Math.max(0, Math.min(value / max, 1)) * 100).toFixed(1)}%`;

// Units Intl knows are written by Intl; the rest come from the dictionary.
const INTL_UNITS = { kg: "kilogram", cm: "centimeter", g: "gram", ms: "millisecond", "%": "percent", "°C": "celsius", km: "kilometer" };
const BARE_UNITS = new Set(["", "score", "steps", "strain", "kg/m²", "clock"]);
function unitParts(value, unit, digits = 0) {
  if (INTL_UNITS[unit]) {
    const parts = new Intl.NumberFormat(localeTag, { style: "unit", unit: INTL_UNITS[unit], unitDisplay: "short",
      minimumFractionDigits: digits, maximumFractionDigits: digits }).formatToParts(value);
    return [parts.filter((p) => p.type !== "unit" && p.type !== "literal").map((p) => p.value).join("").trim(),
      parts.filter((p) => p.type === "unit").map((p) => p.value).join("")];
  }
  if (BARE_UNITS.has(unit)) return [num(value, digits), ""];
  const word = { kcal: "units.kcalWord", bpm: "units.bpmWord", "/min": "units.perMinWord" }[unit];
  if (unit === "min") return [num(value, digits), tr("units.spanMinutes", { m: "" }).trim()];
  return [num(value, digits), word ? tr(word) : unit];
}
function unitText(value, unit, digits = 0) {
  if (INTL_UNITS[unit]) return new Intl.NumberFormat(localeTag, { style: "unit", unit: INTL_UNITS[unit], unitDisplay: "short",
    minimumFractionDigits: digits, maximumFractionDigits: digits }).format(value);
  return unitParts(value, unit, digits).filter(Boolean).join(" ");
}

// ——— Time spans and clock times ———
const hoursText = (minutes) => tr("units.hm", { h: Math.floor(minutes / 60), m: Math.round(minutes % 60) });
const gapText = (minutes) => (minutes >= 60 ? hoursText(minutes) : tr("units.spanMinutes", { m: Math.round(minutes) }));
function span(minutes) {
  const total = Math.round(Math.abs(minutes)), h = Math.floor(total / 60), m = total % 60;
  if (!h) return tr("units.spanMinutes", { m });
  return m ? tr("units.span", { h, m, mm: String(m).padStart(2, "0") }) : tr("units.spanHours", { h });
}
function clock(hours) {
  const total = Math.round(hours * 60) % (24 * 60);
  return new Intl.DateTimeFormat(localeTag, { hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: "UTC" })
    .format(Date.UTC(2000, 0, 1, Math.floor(total / 60), total % 60));
}

// ——— Days ———
const dayMs = 86400000;
const addDays = (day, n) => new Date(Date.parse(day) + n * dayMs).toISOString().slice(0, 10);
const dateText = (day, options) => (day ? new Intl.DateTimeFormat(localeTag, { ...options, timeZone: "UTC" }).format(Date.parse(day)) : "");
const shortDay = (day) => dateText(day, { day: "numeric", month: "short" });
const dayMonth = (day) => dateText(day, { day: "numeric", month: "long" });
const longDay = (day) => dateText(day, { weekday: "long", day: "numeric", month: "long" });
const yearDay = (day) => dateText(day, { day: "numeric", month: "short", year: "numeric" });
const fullDay = (day) => dateText(day, { day: "numeric", month: "long", year: "numeric" });
function fmtTime(iso) {
  return iso ? new Date(iso).toLocaleTimeString(localeTag, { hour: "2-digit", minute: "2-digit", timeZone: zone }) : "";
}
// A total that was still growing: today's, or a day an export or a daily file caught before it ended.
const unfinished = (row) => Boolean(row) && (row.day === today || /(^|; )day not over$/.test(row.note || ""));
// The day of an ISO moment in the person's own zone, as YYYY-MM-DD.
const zoneDay = (iso) => (iso ? new Intl.DateTimeFormat("en-CA", { timeZone: zone, year: "numeric", month: "2-digit",
  day: "2-digit" }).format(new Date(iso)) : "");
function relDay(day) {
  if (day === today) return tr("app.today");
  if (day === addDays(today, -1)) return tr("app.yesterday");
  return shortDay(day);
}

// ——— DOM ———
const $ = (id) => document.getElementById(id);

function el(tag, cls, ...children) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  for (const child of children) if (child !== null && child !== undefined && child !== false) node.append(child);
  return node;
}

function svg(tag, attrs) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attrs || {})) if (value !== null && value !== undefined) node.setAttribute(key, value);
  return node;
}

const readJSON = (path) => fetch(path).then((r) => { if (!r.ok) throw new Error(path); return r.json(); });

async function postJSON(path, body) {
  const response = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const reply = await response.json().catch(() => ({}));
  if (!response.ok) throw Object.assign(new Error(`${path} ${response.status}`), { reason: reply.reason });
  return reply;
}

// The page section heading shared by every view: a small kicker, a large light title, a lede, and room for controls.
function sectionHead(kicker, title, lede, ...extra) {
  return el("section", "section-head", el("div", "section-words", kicker ? el("p", "kicker", kicker) : null, el("h1", null, title),
    lede ? el("p", "lede", lede) : null), ...extra);
}

async function copyText(value, button) {
  try {
    await navigator.clipboard.writeText(value);
  } catch (_) {
    const area = el("textarea", "offscreen", value);
    document.body.append(area);
    area.select();
    document.execCommand("copy");
    area.remove();
  }
  const label = button.textContent;
  button.textContent = tr("app.copied");
  button.classList.add("done");
  setTimeout(() => { button.textContent = label; button.classList.remove("done"); }, 1600);
}

function copyRow(label, value, buttonText) {
  const button = el("button", "copy", buttonText || tr("app.copy"));
  button.type = "button";
  button.addEventListener("click", () => copyText(value, button));
  return el("div", "copy-row", label ? el("span", "copy-label", label) : null, el("code", null, value), button);
}
