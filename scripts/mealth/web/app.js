// MEALTH page. Two views: «Сегодня» (rings for the day, the live pulse, calories with their explanation, every metric)
// and «Подключение» (where each source stands, what the person does next, values to copy into vendor forms).
// The rule of the page: a number without its source and date is never drawn.
"use strict";

let lang = "ru";
let zone; // the person's time zone from mealth.json: days and times are shown in it, not in the browser's

const locale = () => (lang === "en" ? "en-GB" : "ru-RU");
const num = (n, digits = 0) => Number(n).toLocaleString(locale(), { minimumFractionDigits: digits, maximumFractionDigits: digits });
const whole = (n) => num(Math.round(n));
const plural = (count, one, few, many) => {
  if (lang === "en") return `${whole(count)} ${count === 1 ? one : few}`;
  const tens = count % 100, units = count % 10;
  return `${whole(count)} ${tens > 10 && tens < 20 ? many : units === 1 ? one : units >= 2 && units <= 4 ? few : many}`;
};
const kcal = (n) => `${whole(n)} ${lang === "en" ? "kcal" : "ккал"}`;
const hoursText = (minutes) => {
  const h = Math.floor(minutes / 60), m = Math.round(minutes % 60);
  return lang === "en" ? `${h} h ${m} min` : `${h} ч ${m} мин`;
};
const gapText = (minutes) => (minutes >= 60 ? hoursText(minutes) : `${Math.round(minutes)} ${lang === "en" ? "min" : "мин"}`);

const TEXT = {
  ru: {
    navToday: "Сегодня", navConnect: "Подключение",
    motto: "Данные лежат на этом Маке. У каждой цифры — источник и дата.",
    demo: "Демо-данные: это пример для показа, а не измерения.",
    emptyTitle: "Пока здесь нет ни одной твоей цифры",
    emptyText: "Первые цифры появятся после экспорта из «Здоровья» на iPhone: это около 4 минут твоего времени. Агент проведёт по шагам, а на странице «Подключение» видно, где ты сейчас.",
    emptyButton: "Открыть «Подключение»",
    sources: "Источники", via: "через", partial: "день не закончен", also: "ещё", computed: "расчёт",
    fine: "MEALTH ничего не отправляет с этого Мака. Расчёты подписаны как расчёты, оценки устройств — именами устройств. Это не медицинский прибор.",
    day: "День", value: "Значение", source: "Источник", rows: "записей", last: "последняя дата", fetched: "получено",
    today: "сегодня", yesterday: "вчера", now: "сейчас",
    bpm: "уд/мин",
    todayCard: "Главное за день",
    ringSleep: "Сон", ringSteps: "Шаги", ringFood: "Еда",
    sleepScore: "оценка сна", usual: "обычно", of8: "из 8 ч", steps: "шагов",
    zone: { good: "оптимально", ok: "хорошо", low: "стоит поберечься", green: "зелёная зона", yellow: "жёлтая зона", red: "красная зона" },
    eatenOf: (target, why) => `из ${kcal(target)}${why ? " " + why : ""}`, eatenOnly: "ккал съедено", byFormula: "расхода",
    noFoodToday: "сегодня ещё нет итога",
    lineSleep: (v, gap) => `Сон ${hoursText(v)}` + (gap == null ? "." : Math.abs(gap) < 20 ? " — как обычно." : ` — на ${gapText(Math.abs(gap))} ${gap > 0 ? "больше" : "меньше"} обычного.`),
    lineReady: (name, v, zoneName, source) => `${name} ${whole(v)} — по ${source} «${zoneName}».`,
    lineSteps: (v, usual) => `Шагов пока ${whole(v)}` + (usual ? ` при обычных ${whole(usual)}.` : "."),
    lineFood: (eaten, target) => (eaten <= target ? `До ориентира по еде ${kcal(target - eaten)}.` : `Ориентир по еде превышен на ${kcal(eaten - target)}.`),
    lineFoodSpent: (eaten, spent) => `Съедено пока ${kcal(eaten)} при расходе по формуле около ${kcal(spent)} в день.`,
    pulseNow: "Пульс сейчас", pulseLiveVia: "по Bluetooth, обновляется каждые 2 секунды",
    energyTitle: "Калории: съедено и потрачено",
    energySource: (s, ready) => `Съедено — ${s.food && s.food.length ? s.food.join(", ") : "дневник питания"} · потрачено — ` +
      (ready ? `по формуле баланса из дневника и весов${s.device ? ", по дням — по " + s.device : ""}` : s.device ? `${s.device} за весь день` : "ещё неизвестно"),
    deficit: "Дефицит", surplus: "Профицит",
    energyAvg: (sum) => `в среднем за день за 30 дней · ${plural(sum.days, "полный день", "полных дня", "полных дней")}, всего ${(Math.round(sum.total) > 0 ? "+" : Math.round(sum.total) < 0 ? "−" : "")}${kcal(Math.abs(sum.total))}`,
    burnedRow: "Потрачено", eatenRow: "Съедено", perDay: "в день",
    energyNoDays: (sum) => "За 30 дней нет ни одного дня, где известны и еда, и расход." +
      (sum ? [sum.noFood && ` Без итога питания: ${plural(sum.noFood, "день", "дня", "дней")}.`, sum.openFood && ` С итогом, прочитанным до конца дня: ${plural(sum.openFood, "день", "дня", "дней")}.`, sum.noDevice && ` Без данных о расходе: ${plural(sum.noDevice, "день", "дня", "дней")}.`].filter(Boolean).join("") : ""),
    howTitle: "Как это посчитано",
    formulaWait: (f) => "Расход по формуле ещё не посчитан: " + ((f.food_days || 0) < (f.need_food_days || 7)
      ? `нужно хотя бы ${plural(f.need_food_days || 7, "день", "дня", "дней")} с полным итогом питания, сейчас ${f.food_days || 0}.`
      : f.fat === false ? "весы не дали доли жира за эти дни."
        : `нужно хотя бы ${plural(f.need_weigh_days || 6, "взвешивание", "взвешивания", "взвешиваний")} за эти дни, сейчас ${f.weigh_days || 0}.`),
    formulaDevice: (device) => `Пока потрачено — как насчитал ${device}, без поправки по весам.`,
    formulaNoDevice: "Пока расход не известен: нет ни формулы, ни устройства, которое его считает.",
    formulaRange: (f) => `Расход по формуле — ${kcal(f.kcal)} в день, вероятно от ${whole(f.low)} до ${kcal(f.high)}` +
      (f.settled ? "." : ` — уточняется: ${plural(f.food_days, "день", "дня", "дней")} дневника и ${plural(f.weigh_days, "взвешивание", "взвешивания", "взвешиваний")}; через 3–4 недели диапазон сузится.`),
    formulaHow: (f) => `Съедено в среднем ${kcal(f.eaten)} в день ${f.stores <= 0 ? "+" : "−"} ${kcal(Math.abs(f.stores))}, которые тело ${f.stores <= 0 ? "взяло из запасов" : "отложило"}. ` +
      `Вес по линии через все взвешивания ${shortDay(f.from)} – ${shortDay(f.to)}: ${f.kg_per_week ? (f.kg_per_week > 0 ? "+" : "−") + num(Math.abs(f.kg_per_week), 1) + " кг в неделю" : "без изменений"}. ` +
      `Килограмм веса сейчас ≈ ${kcal(f.kcal_per_kg)}: при ${num(f.fat_mass, 1)} кг жира около ${Math.round(f.fat_share * 100)}% потерянного веса — жир (правило Форбса, Hall 2008).`,
    formulaFactor: (device, own, factor) => `По дням расход распределён по ${device}: само устройство насчитало ${kcal(own)} в день, поэтому каждый его день умножен на ${num(factor, 2)}.`,
    close: "Закрыть",
    // Connect
    connectKicker: "Подключение источников",
    connectTitle: (done, total) => (total && done === total ? "Всё подключено" : `Подключено ${done} из ${total}`),
    connectLeft: (m) => (m ? `Твоего времени осталось около ${m} мин. ` : ""),
    connectLede: "Агент ведёт тебя в чате по одному шагу. Здесь видно, где ты сейчас, и всё, что нужно скопировать в формы производителей.",
    status: { connected: "Подключено", waiting: "Ждёт тебя", agent: "Ход агента", error: "Ошибка", off: "Не в плане" },
    stepOf: (i, n) => `Шаг ${i} из ${n}`, you: "ты", agentWho: "агент", minutes: (m) => `~${m} мин`, current: "сейчас",
    open: "Открыть страницу", copy: "Скопировать", copied: "Скопировано ✓",
    adds: "Что даёт", needs: "Что нужно",
    pitfalls: (n) => `Подводные камни — агент проверяет их до тебя (${n})`,
    howConnected: "Как подключали — шаги",
    dataFrom: (day, rows) => `Последние данные ${day}` + (rows ? ` · ${plural(rows, "запись", "записи", "записей")}` : ""),
    exportFrom: (day) => `экспорт от ${day}`,
    foundIn: "В экспорте нашлись:",
    fixTitle: "Что случилось и как исправить",
    formsTitle: "Адреса для форм производителей",
    formsText: "Эти адреса ведут на твой Мак. Производитель только запоминает их, данные на них не уходят.",
    redirect: "Адрес возврата (Redirect URI)", redirectHttps: "Запасной адрес возврата, если форма просит https", privacy: "Privacy Policy и Terms", home: "Сайт (Website)",
    othersTitle: "Другие источники",
    othersText: "Не в плане. Чтобы добавить, скажи агенту в чате — фраза ниже.",
    askAgent: (name) => `Подключи ${name} в MEALTH`, copyAsk: "Скопировать фразу",
    personTime: (m, w) => `~${m} мин твоего времени${w ? ` + ~${w} мин ожидания` : ""}`,
    macTitle: "Мак: что агент проверяет до тебя",
  },
  en: {
    navToday: "Today", navConnect: "Connect",
    motto: "Data stays on this Mac. Every number shows its source and date.",
    demo: "Demo data: an example for show, not measurements.",
    emptyTitle: "No numbers of yours yet",
    emptyText: "The first numbers appear after the Health export on your iPhone: about 4 minutes of your time. The agent walks you through it, and the Connect page shows where you are.",
    emptyButton: "Open Connect",
    sources: "Sources", via: "via", partial: "day not over", also: "also", computed: "calculated",
    fine: "MEALTH sends nothing off this Mac. Calculations are labelled as such, device estimates carry the device name. Not a medical device.",
    day: "Day", value: "Value", source: "Source", rows: "rows", last: "last day", fetched: "fetched",
    today: "today", yesterday: "yesterday", now: "now",
    bpm: "bpm",
    todayCard: "The day at a glance",
    ringSleep: "Sleep", ringSteps: "Steps", ringFood: "Food",
    sleepScore: "sleep score", usual: "usually", of8: "of 8 h", steps: "steps",
    zone: { good: "optimal", ok: "good", low: "take it easy", green: "green zone", yellow: "yellow zone", red: "red zone" },
    eatenOf: (target, why) => `of ${kcal(target)}${why ? " " + why : ""}`, eatenOnly: "kcal eaten", byFormula: "spent",
    noFoodToday: "no total for today yet",
    lineSleep: (v, gap) => `Sleep ${hoursText(v)}` + (gap == null ? "." : Math.abs(gap) < 20 ? ", as usual." : `, ${gapText(Math.abs(gap))} ${gap > 0 ? "more" : "less"} than usual.`),
    lineReady: (name, v, zoneName, source) => `${name} ${whole(v)}: “${zoneName}” by ${source}.`,
    lineSteps: (v, usual) => `${whole(v)} steps so far` + (usual ? `, usually ${whole(usual)}.` : "."),
    lineFood: (eaten, target) => (eaten <= target ? `${kcal(target - eaten)} left to the food target.` : `Food target passed by ${kcal(eaten - target)}.`),
    lineFoodSpent: (eaten, spent) => `${kcal(eaten)} eaten so far; the formula puts spending at about ${kcal(spent)} a day.`,
    pulseNow: "Pulse now", pulseLiveVia: "over Bluetooth, every 2 seconds",
    energyTitle: "Calories: eaten and spent",
    energySource: (s, ready) => `Eaten — ${s.food && s.food.length ? s.food.join(", ") : "food diary"} · spent — ` +
      (ready ? `by the balance formula from diary and scale${s.device ? ", spread over days by " + s.device : ""}` : s.device ? `${s.device} for the whole day` : "not known yet"),
    deficit: "Deficit", surplus: "Surplus",
    energyAvg: (sum) => `daily average over 30 days · ${plural(sum.days, "complete day", "complete days")}, ${(Math.round(sum.total) > 0 ? "+" : Math.round(sum.total) < 0 ? "−" : "")}${kcal(Math.abs(sum.total))} in all`,
    burnedRow: "Spent", eatenRow: "Eaten", perDay: "a day",
    energyNoDays: (sum) => "No day in the last 30 has both food and energy spent." +
      (sum ? [sum.noFood && ` Days without a food total: ${sum.noFood}.`, sum.openFood && ` Totals read before the day ended: ${sum.openFood}.`, sum.noDevice && ` Days without energy spent: ${sum.noDevice}.`].filter(Boolean).join("") : ""),
    howTitle: "How this is calculated",
    formulaWait: (f) => "The formula has not run yet: " + ((f.food_days || 0) < (f.need_food_days || 7)
      ? `it needs at least ${f.need_food_days || 7} days with a complete food total, there are ${f.food_days || 0}.`
      : f.fat === false ? "the scale gave no body fat for those days."
        : `it needs at least ${f.need_weigh_days || 6} weigh-ins in those days, there are ${f.weigh_days || 0}.`),
    formulaDevice: (device) => `Until then, spent is what ${device} counted, not corrected by the scale.`,
    formulaNoDevice: "Energy spent is not known yet: no formula and no device that counts it.",
    formulaRange: (f) => `Spent by the formula: ${kcal(f.kcal)} a day, likely ${whole(f.low)} to ${kcal(f.high)}` +
      (f.settled ? "." : `, still settling: ${f.food_days} diary days and ${f.weigh_days} weigh-ins; the range narrows in 3–4 weeks.`),
    formulaHow: (f) => `Eaten on average ${kcal(f.eaten)} a day ${f.stores <= 0 ? "+" : "−"} ${kcal(Math.abs(f.stores))} the body ${f.stores <= 0 ? "took from its stores" : "put away"}. ` +
      `Weight on the line through all weigh-ins ${shortDay(f.from)} – ${shortDay(f.to)}: ${f.kg_per_week ? (f.kg_per_week > 0 ? "+" : "−") + num(Math.abs(f.kg_per_week), 1) + " kg a week" : "no change"}. ` +
      `A kilogram of weight is now ≈ ${kcal(f.kcal_per_kg)}: with ${num(f.fat_mass, 1)} kg of fat about ${Math.round(f.fat_share * 100)}% of weight lost is fat (Forbes rule, Hall 2008).`,
    formulaFactor: (device, own, factor) => `Spread over days by ${device}: the device itself counted ${kcal(own)} a day, so each of its days is multiplied by ${num(factor, 2)}.`,
    close: "Close",
    connectKicker: "Connecting sources",
    connectTitle: (done, total) => (total && done === total ? "All connected" : `${done} of ${total} connected`),
    connectLeft: (m) => (m ? `About ${m} min of your time left. ` : ""),
    connectLede: "The agent leads you in the chat, one step at a time. This page shows where you are and everything to copy into vendor forms.",
    status: { connected: "Connected", waiting: "Your turn", agent: "Agent's turn", error: "Error", off: "Not planned" },
    stepOf: (i, n) => `Step ${i} of ${n}`, you: "you", agentWho: "agent", minutes: (m) => `~${m} min`, current: "now",
    open: "Open the page", copy: "Copy", copied: "Copied ✓",
    adds: "Adds", needs: "Needs",
    pitfalls: (n) => `Pitfalls the agent checks before asking you (${n})`,
    howConnected: "How it was connected — steps",
    dataFrom: (day, rows) => `Latest data ${day}` + (rows ? ` · ${whole(rows)} rows` : ""),
    exportFrom: (day) => `export of ${day}`,
    foundIn: "Found in the export:",
    fixTitle: "What happened and how to fix it",
    formsTitle: "Addresses for vendor forms",
    formsText: "These addresses point at your Mac. The vendor only stores them; no data goes there.",
    redirect: "Redirect URI", redirectHttps: "Fallback redirect, if the form wants https", privacy: "Privacy Policy and Terms", home: "Website",
    othersTitle: "Other sources",
    othersText: "Not in the plan. To add one, tell the agent in the chat — the phrase is below.",
    askAgent: (name) => `Connect ${name} to MEALTH`, copyAsk: "Copy the phrase",
    personTime: (m, w) => `~${m} min of your time${w ? ` + ~${w} min waiting` : ""}`,
    macTitle: "Mac: what the agent checks before you",
  },
};
const t = () => TEXT[lang];
const $ = (id) => document.getElementById(id);
const UNIT_RU = { kg: "кг", kcal: "ккал", min: "мин", bpm: "уд/мин", cm: "см", g: "г", ms: "мс", "/min": "/мин" };

function el(tag, cls, ...children) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  for (const child of children) if (child !== null && child !== undefined && child !== false) node.append(child);
  return node;
}

function svg(tag, attrs) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attrs || {})) node.setAttribute(key, value);
  return node;
}

const dayMs = 86400000;
const addDays = (day, n) => new Date(Date.parse(day) + n * dayMs).toISOString().slice(0, 10);
function shortDay(day) {
  return day ? new Intl.DateTimeFormat(locale(), { day: "numeric", month: "short", timeZone: "UTC" }).format(Date.parse(day)) : "";
}
function longDay(day) {
  return new Intl.DateTimeFormat(locale(), { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" }).format(Date.parse(day));
}
function fmtTime(iso) {
  return iso ? new Date(iso).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit", timeZone: zone }) : "";
}
let today = new Date().toISOString().slice(0, 10);
function relDay(day) {
  if (day === today) return t().today;
  if (day === addDays(today, -1)) return t().yesterday;
  return shortDay(day);
}

function fmtValue(card, value) {
  if (card.metric === "sleep_minutes") return [hoursText(value), ""];
  const unit = ["score", "steps", "strain"].includes(card.unit) ? "" : card.unit;
  return [num(value, card.decimals), lang === "ru" ? (UNIT_RU[unit] || unit) : unit];
}

// ——— Sparkline and provenance ———
function spark(points) {
  if (!points || points.length < 2) return null;
  const graph = svg("svg", { viewBox: "0 0 200 40", preserveAspectRatio: "none", class: "spark", "aria-hidden": "true" });
  const values = points.map((p) => p.value);
  const min = Math.min(...values), max = Math.max(...values), span = max - min || 1;
  const xy = points.map((p, i) => [i / (points.length - 1) * 196 + 2, 34 - (p.value - min) / span * 28]);
  const line = xy.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join("");
  const [lx, ly] = xy[xy.length - 1];
  graph.append(svg("path", { d: `${line}L${lx.toFixed(1)},40L2,40Z`, class: "spark-fill" }),
    svg("path", { d: line, class: "spark-line" }), svg("circle", { cx: lx, cy: ly, r: "3" }));
  return graph;
}

function provenance(row) {
  if (!row.source || !row.day) return null;
  const when = relDay(row.day) + (row.time ? ", " + fmtTime(row.time) : "");
  const line = el("p", "prov", el("b", null, row.source), ` · ${when}`);
  if (row.via && row.via !== row.source) line.append(` · ${t().via} ${row.via}`);
  return line;
}

// ——— «Сегодня»: rings ———
function median(list) {
  const sorted = list.slice().sort((a, b) => a - b), middle = sorted.length >> 1;
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}
function usualOf(card, day) {
  const from = addDays(day, -28);
  const list = (card && card.spark || []).filter((p) => p.day >= from && p.day < day).map((p) => p.value);
  return list.length >= 7 ? median(list) : null;
}
const fresh = (card, days = 3) => card && card.day >= addDays(today, -days);

const ZONES = {
  readiness_score: [[85, "#2f9e44", "good"], [70, "#4c9a2a", "ok"], [0, "#e8590c", "low"]],
  recovery_score: [[67, "#2f9e44", "green"], [34, "#f59f00", "yellow"], [0, "#e03131", "red"]],
};

function todayModel(cards, energy) {
  const T = t(), rings = [], lines = [];
  const score = cards.sleep_score, minutes = cards.sleep_minutes;
  if (fresh(score)) {
    rings.push({ name: T.ringSleep, value: whole(score.value), fraction: score.value / 100, color: "var(--sleep)",
      detail: minutes && minutes.day === score.day ? hoursText(minutes.value) : T.sleepScore, row: score });
  } else if (fresh(minutes)) {
    const usual = usualOf(minutes, minutes.day);
    rings.push({ name: T.ringSleep, value: hoursText(minutes.value), fraction: minutes.value / (usual || 480), color: "var(--sleep)",
      detail: usual ? `${T.usual} ${hoursText(usual)}` : T.of8, row: minutes });
  }
  if (fresh(minutes)) {
    const usual = usualOf(minutes, minutes.day);
    lines.push(T.lineSleep(minutes.value, usual == null ? null : minutes.value - usual));
  }
  const ready = fresh(cards.readiness_score) ? cards.readiness_score : fresh(cards.recovery_score) ? cards.recovery_score : null;
  if (ready) {
    const [, color, key] = ZONES[ready.metric].find(([from]) => ready.value >= from);
    const device = ready.source.replace(/ \(demo\)$/, "");
    rings.push({ name: ready.label, value: whole(ready.value) + (ready.unit === "%" ? "%" : ""), fraction: ready.value / 100, color,
      detail: T.zone[key], row: ready });
    lines.push(T.lineReady(ready.label, ready.value, T.zone[key], device));
  }
  const steps = cards.steps;
  if (fresh(steps)) {
    const usual = usualOf(steps, steps.day);
    rings.push({ name: T.ringSteps, value: whole(steps.value), fraction: usual ? steps.value / usual : 0, color: "var(--move)",
      detail: usual ? `${T.usual} ${whole(usual)}` : T.steps, row: steps, partial: steps.day === today });
    if (steps.day === today) lines.push(T.lineSteps(steps.value, usual));
  }
  const eaten = cards.eaten_kcal;
  if (fresh(eaten, 7)) {
    const target = fresh(cards.target_kcal, 7) ? { value: cards.target_kcal.value, why: "" }
      : energy && energy.formula && energy.formula.ready ? { value: energy.formula.kcal, why: T.byFormula } : null;
    if (eaten.day === today) {
      rings.push({ name: T.ringFood, value: whole(eaten.value), row: eaten, partial: eaten.note !== "final",
        fraction: target ? eaten.value / target.value : 0, color: target && eaten.value > target.value ? "var(--warn)" : "var(--food)",
        detail: target ? T.eatenOf(target.value, target.why) : T.eatenOnly });
      if (target) lines.push(target.why ? T.lineFoodSpent(eaten.value, target.value) : T.lineFood(eaten.value, target.value));
    } else {
      rings.push({ name: T.ringFood, value: "—", fraction: 0, detail: T.noFoodToday, row: eaten, last: true });
    }
  }
  return { rings, line: lines.join(" ") };
}

function ring(item, delay) {
  const box = el("div", "ring");
  const graph = svg("svg", { viewBox: "0 0 100 100", "aria-hidden": "true" });
  const length = 2 * Math.PI * 42, share = Math.max(0, Math.min(item.fraction || 0, 1));
  const arc = svg("circle", { cx: 50, cy: 50, r: 42, class: "ring-arc", "stroke-dasharray": `0 ${length.toFixed(1)}` });
  arc.style.stroke = item.color || "transparent";
  arc.style.transitionDelay = `${delay * 90}ms`;
  if (!share) arc.style.strokeLinecap = "butt";
  graph.append(svg("circle", { cx: 50, cy: 50, r: 42, class: "ring-track" }), arc);
  // Draw the arc a moment later so it sweeps in (rAF would wait forever in a hidden tab).
  setTimeout(() => { arc.style.strokeDasharray = `${(length * share).toFixed(1)} ${length.toFixed(1)}`; }, 40);
  const dial = el("div", "ring-dial", graph, el("strong", item.value.length > 6 ? "ring-value long" : "ring-value", item.value));
  const row = item.row;
  const meta = el("span", "ring-meta", row.source + " · " + (item.last ? shortDay(row.day) : relDay(row.day)) + (item.partial ? ` · ${t().partial}` : ""));
  box.append(dial, el("span", "ring-name", item.name), el("span", "ring-detail", item.detail), meta);
  box.setAttribute("aria-label", `${item.name}: ${item.value}, ${item.detail}. ${meta.textContent}`);
  return box;
}

function todayCard(model) {
  if (!model.rings.length) return null;
  const node = el("article", "card today-card", el("div", "card-head", el("h2", null, t().todayCard), el("p", "card-source", longDay(today))));
  node.append(el("div", "rings", ...model.rings.map(ring)));
  if (model.line) node.append(el("p", "today-line", model.line));
  return node;
}

// ——— Pulse with a beating heart ———
let pulseState = { live: false };

function pulseCard(cards) {
  const T = t(), live = pulseState.live;
  const resting = cards.resting_hr || cards.lowest_hr_night || cards.hr_night_avg;
  if (!live && !resting) return null;
  const bpm = live ? pulseState.bpm : resting.value;
  const heart = el("span", "heart");
  heart.style.setProperty("--bpm", String(bpm));
  const value = el("strong", "pulse-value", whole(bpm));
  value.id = "pulse-value";
  const prov = live ? el("p", "prov", el("b", null, pulseState.source), ` · ${T.now} · ${T.pulseLiveVia}`) : provenance(resting);
  const node = el("article", "card pulse-card", el("div", "heart-stage", el("span", "heart-glow"), heart),
    el("div", "pulse-text", el("h2", null, live ? T.pulseNow : resting.label),
      el("p", "big", value, el("small", null, T.bpm)), prov));
  node.dataset.live = live ? "true" : "false";
  node.id = "pulse-card";
  return node;
}

function updatePulse() {
  const chip = $("pulse-chip");
  chip.hidden = !pulseState.live;
  if (pulseState.live) {
    $("chip-bpm").textContent = whole(pulseState.bpm);
    $("chip-unit").textContent = t().bpm;
    $("chip-heart").style.setProperty("--bpm", String(pulseState.bpm));
    chip.title = `${pulseState.source} · ${t().now}`;
  }
  const card = $("pulse-card");
  if (card && card.dataset.live === "true" && pulseState.live) {
    $("pulse-value").textContent = whole(pulseState.bpm);
    card.querySelector(".heart").style.setProperty("--bpm", String(pulseState.bpm));
  }
}

// ——— Calories with the explanation ———
function energyAverages(days, from, until) {
  const inside = Object.entries(days || {}).filter(([day]) => day >= from && day <= until);
  const rows = inside.filter(([, row]) => Number.isFinite(row.balance));
  const started = Object.keys(days || {}).filter((day) => Number.isFinite(days[day].eaten)).sort()[0];
  const noFood = inside.filter(([day, row]) => started && day >= started && Number.isFinite(row.burned) && !Number.isFinite(row.eaten)).length;
  const openFood = inside.filter(([, row]) => Number.isFinite(row.burned) && Number.isFinite(row.eaten) && !row.food_final).length;
  const noDevice = inside.filter(([, row]) => row.food_final && !Number.isFinite(row.burned)).length;
  if (!rows.length) return noFood || openFood || noDevice ? { days: 0, noFood, openFood, noDevice } : null;
  const mean = (key) => rows.reduce((total, [, row]) => total + (row[key] || 0), 0) / rows.length;
  const both = rows.filter(([, row]) => Number.isFinite(row.device) && row.device > 0);
  return { days: rows.length, noFood, openFood, noDevice, eaten: mean("eaten"), burned: mean("burned"), balance: mean("balance"),
    total: rows.reduce((total, [, row]) => total + row.balance, 0),
    device: both.length ? both.reduce((total, [, row]) => total + row.device, 0) / both.length : null,
    factor: both.length ? both[both.length - 1][1].burned / both[both.length - 1][1].device : null };
}

function bar(kind, name, value, scale) {
  const fill = el("span", `bar-fill ${kind}`);
  fill.style.width = `${Math.max(0, Math.min(value / scale, 1)) * 100}%`;
  return el("div", "bar-row", el("span", "bar-name", el("i", `dot ${kind}`), name), el("span", "bar-amount", `${kcal(value)} ${t().perDay}`),
    el("span", "bar-track", fill));
}

function energyCard(reply) {
  const T = t(), f = (reply && reply.formula) || {}, sources = (reply && reply.sources) || {};
  const sum = energyAverages(reply && reply.days, addDays(today, -30), addDays(today, -1));
  if (!sum && !f.food_days && !sources.device) return null;
  const node = el("article", "card energy-card", el("div", "card-head", el("h2", null, T.energyTitle),
    el("span", "tag", T.computed)), el("p", "card-source", T.energySource(sources, f.ready)));
  if (sum && sum.days) {
    const gap = sum.balance;
    node.append(el("p", "big energy-gap", Math.abs(gap) < 0.5 ? null : el("small", null, gap < 0 ? T.deficit : T.surplus), el("span", null, kcal(Math.abs(gap)))),
      el("p", "card-detail", T.energyAvg(sum)));
    const scale = Math.max(sum.burned, sum.eaten);
    node.append(el("div", "bars", bar("burned", T.burnedRow, sum.burned, scale), bar("eaten", T.eatenRow, sum.eaten, scale)));
  } else {
    node.append(el("p", "card-detail", T.energyNoDays(sum)));
  }
  const lines = f.ready ? [T.formulaRange(f), T.formulaHow(f), sum && sum.factor && sources.device && Math.abs(sum.factor - 1) > 0.005 ? T.formulaFactor(sources.device, sum.device, sum.factor) : null]
    : [T.formulaWait(f), sources.device ? T.formulaDevice(sources.device) : T.formulaNoDevice];
  node.append(el("div", "explain", el("h3", null, T.howTitle), ...lines.filter(Boolean).map((line) => el("p", null, line))));
  return node;
}

// ——— Metric cards ———
function metricCard(item) {
  const prov = provenance(item);
  if (!prov) return null;
  const [number, unit] = fmtValue(item, item.value);
  const node = el("button", "card metric",
    el("span", "label", item.label,
      item.kind === "computed" ? el("span", "tag", t().computed) : null,
      item.day === today && item.summed ? el("span", "tag partial", t().partial) : null),
    el("span", "value", number, unit ? el("small", null, unit) : null), prov);
  node.type = "button";
  if (item.others && item.others.length) {
    node.append(el("p", "others", `${t().also}: ` + item.others.map((o) => `${o.source}${o.source === item.source ? ` (${o.route})` : ""} ${fmtValue(item, o.value).join(" ").trim()}`).join(" · ")));
  }
  const line = spark(item.spark);
  if (line) node.append(line);
  node.addEventListener("click", () => openDetail(item));
  return node;
}

async function openDetail(item) {
  const reply = await fetch(`/api/series?metric=${encodeURIComponent(item.metric)}&days=120`).then((r) => r.json());
  const table = el("table", null, el("tr", null, el("th", null, t().day), el("th", null, t().value), el("th", null, t().source)));
  for (const row of reply.rows.slice().reverse()) {
    if (!row.source || !row.day) continue;
    table.append(el("tr", null, el("td", null, shortDay(row.day) + (row.time ? " " + fmtTime(row.time) : "")),
      el("td", null, fmtValue(item, row.value).join(" ").trim()),
      el("td", null, row.source + (row.via ? ` · ${row.via}` : "") + (row.note ? ` · ${row.note}` : ""))));
  }
  $("detail-body").replaceChildren(table);
  $("detail-title").textContent = item.label;
  $("detail-close").setAttribute("aria-label", t().close);
  $("detail").showModal();
}

// ——— Render «Сегодня» ———
let summaryData = null, energyData = null, todayJSON = "";

function renderToday() {
  const T = t(), data = summaryData, view = $("view-today");
  if (!data) return;
  const cards = Object.fromEntries(data.cards.map((c) => [c.metric, c]));
  const head = el("section", "head", el("p", "kicker", longDay(today)), el("h1", null, T.navToday), el("p", "lede", T.motto));
  const parts = [head];
  if (!data.cards.length) {
    const go = el("a", "button", T.emptyButton);
    go.href = "#connect";
    parts.push(el("article", "card empty", el("span", "heart still"), el("h2", null, T.emptyTitle), el("p", null, T.emptyText), go));
  } else {
    const rings = todayCard(todayModel(cards, energyData));
    if (rings) parts.push(rings);
    const pulse = pulseCard(cards), energy = energyCard(energyData);
    if (pulse || energy) parts.push(el("div", pulse && energy ? "hero two" : "hero", pulse, energy));
    for (const group of data.groups) {
      const list = data.cards.filter((c) => c.group === group.key).map(metricCard).filter(Boolean);
      if (list.length) parts.push(el("section", "group", el("h2", null, group.label), el("div", "metrics", ...list)));
    }
  }
  view.replaceChildren(...parts);
  $("sources").replaceChildren(...data.sources.map((s) => el("li", null, el("b", null, s.source),
    ` · ${s.via} · ${whole(s.rows)} ${T.rows} · ${T.last} ${shortDay(s.last_day)} · ${T.fetched} ${shortDay(s.fetched_at.slice(0, 10))}`)));
  updatePulse();
}

// ——— «Подключение» ———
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
  button.textContent = t().copied;
  button.classList.add("done");
  setTimeout(() => { button.textContent = label; button.classList.remove("done"); }, 1600);
}

function copyRow(label, value, buttonText) {
  const button = el("button", "copy", buttonText || t().copy);
  button.type = "button";
  button.addEventListener("click", () => copyText(value, button));
  return el("div", "copy-row", el("span", "copy-label", label), el("code", null, value), button);
}

function linkButton(url, text) {
  const link = el("a", "button", text || t().open, el("span", "arrow", " ↗"));
  link.href = url;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  return link;
}

function stepItem(step, index, count, state) {
  const T = t();
  const node = el("li", `step ${state}`,
    el("div", "step-head", el("span", "step-no", state === "done" ? "✓" : String(index + 1)),
      el("span", "step-of", T.stepOf(index + 1, count)),
      el("span", `who ${step.who}`, step.who === "person" ? T.you : T.agentWho),
      el("span", "step-min", T.minutes(step.minutes)),
      state === "current" ? el("span", "now-badge", T.current) : null),
    el("p", "do", step.do));
  if (step.why) node.append(el("p", "why", step.why));
  if (step.wait) node.append(el("p", "wait", step.wait));
  if (step.url) node.append(linkButton(step.url));
  for (const item of step.copy || []) node.append(copyRow(item.label, item.value));
  return node;
}

function sourceCard(name, info) {
  const T = t(), count = info.steps.length;
  const status = info.status;
  const node = el("article", "card source-card");
  node.dataset.status = status;
  node.dataset.key = name;
  const left = info.steps.slice(info.step).filter((s) => s.who === "person").reduce((sum, s) => sum + s.minutes, 0);
  const progress = status === "connected" ? T.stepOf(count, count) : `${T.stepOf(Math.min(info.step + 1, count), count)}${left ? " · " + T.minutes(left) : ""}`;
  node.append(el("header", "source-head",
    el("div", null, el("h2", null, info.name), el("p", "devices", info.devices)),
    el("div", "source-status", el("span", `pill ${status}`, T.status[status]), el("span", "source-progress", progress))));
  if (status === "connected") {
    const bits = [info.last_ok ? T.dataFrom(relDay(info.last_ok.slice(0, 10)), info.rows) : null,
      info.exported_at ? T.exportFrom(shortDay(info.exported_at.slice(0, 10))) : null].filter(Boolean);
    if (bits.length) node.append(el("p", "card-detail", bits.join(" · ")));
    if (info.found_sources && info.found_sources.length) node.append(el("p", "card-detail", `${T.foundIn} ${info.found_sources.join(", ")}`));
  }
  node.append(el("div", "facts", el("p", null, el("b", null, T.adds + ". "), info.adds),
    info.needs ? el("p", null, el("b", null, T.needs + ". "), info.needs) : null));
  if (status === "error") {
    const fix = el("div", "fix", el("h3", null, T.fixTitle), el("p", null, info.fix));
    if (info.fix_command) fix.append(copyRow("Terminal", info.fix_command));
    node.append(fix);
  }
  const steps = el("ol", "steps", ...info.steps.map((step, i) => stepItem(step, i, count,
    status === "connected" || i < info.step ? "done" : i === info.step ? "current" : "next")));
  if (status === "connected") {
    const fold = el("details", "fold", el("summary", null, T.howConnected), steps);
    fold.dataset.key = `${name}-steps`;
    node.append(fold);
  } else {
    node.append(steps);
  }
  if (info.pitfalls && info.pitfalls.length) {
    const fold = el("details", "fold pitfalls", el("summary", null, T.pitfalls(info.pitfalls.length)), el("ul", null, ...info.pitfalls.map((p) => el("li", null, p))));
    fold.dataset.key = `${name}-pitfalls`;
    node.append(fold);
  }
  return node;
}

function otherCard(name, info) {
  const T = t();
  return el("article", "card other-card", el("h3", null, info.name), el("p", "devices", info.devices), el("p", "card-detail", info.adds),
    el("p", "card-detail", T.personTime(info.person_minutes, info.wait_minutes)), copyRow("", T.askAgent(info.name), T.copyAsk));
}

let connectData = null, connectJSON = "";

function renderConnect() {
  const T = t(), c = connectData, view = $("view-connect");
  if (!c) return;
  const open = new Set([...view.querySelectorAll("details[open]")].map((d) => d.dataset.key));
  const bar = el("div", "progress");
  for (const name of c.plan) {
    const piece = el("span", `progress-piece ${c.sources[name].status}`);
    piece.title = `${c.sources[name].name}: ${T.status[c.sources[name].status]}`;
    bar.append(piece);
  }
  const parts = [el("section", "head", el("p", "kicker", T.connectKicker), el("h1", null, T.connectTitle(c.done, c.total)),
    el("p", "lede", T.connectLeft(c.person_minutes_left) + T.connectLede), bar)];
  parts.push(el("div", "source-list", ...c.plan.map((name) => sourceCard(name, c.sources[name]))));
  const v = c.values;
  parts.push(el("article", "card forms", el("h2", null, T.formsTitle), el("p", "card-detail", T.formsText),
    copyRow(T.redirect, v.redirect), copyRow(T.redirectHttps, v.redirect_https), copyRow(T.privacy, v.privacy), copyRow(T.home, v.home)));
  const others = c.order.filter((name) => !c.plan.includes(name));
  if (others.length) {
    parts.push(el("section", "group", el("h2", null, T.othersTitle), el("p", "lede", T.othersText),
      el("div", "others-grid", ...others.map((name) => otherCard(name, c.sources[name])))));
  }
  const mac = el("details", "fold card mac", el("summary", null, T.macTitle), el("ul", null, ...c.pitfalls.map((p) => el("li", null, p))));
  mac.dataset.key = "mac";
  parts.push(mac);
  view.replaceChildren(...parts);
  for (const fold of view.querySelectorAll("details")) if (open.has(fold.dataset.key)) fold.open = true;
}

// ——— Loading and routing ———
function applyLanguage(language) {
  lang = language === "en" ? "en" : "ru";
  document.documentElement.lang = lang;
  $("nav-today").textContent = t().navToday;
  $("nav-connect").textContent = t().navConnect;
  $("nav").setAttribute("aria-label", "MEALTH");
  $("fine").textContent = t().fine;
  $("sources-title").textContent = t().sources;
  $("demo").textContent = t().demo;
}

async function loadToday() {
  const [data, energy] = await Promise.all([fetch("/api/summary").then((r) => r.json()), fetch("/api/energy").then((r) => r.json()).catch(() => null)]);
  const text = JSON.stringify([data.cards, data.sources, data.today, energy]);
  if (text === todayJSON) return;
  todayJSON = text;
  summaryData = data;
  energyData = energy;
  zone = data.timezone || undefined;
  today = data.today || today;
  applyLanguage(data.language);
  $("demo").hidden = !data.demo;
  renderToday();
}

async function loadConnect() {
  const text = await fetch("/api/connect").then((r) => r.text());
  if (text === connectJSON) return;
  connectJSON = text;
  connectData = JSON.parse(text);
  renderConnect();
}

async function loadPulse() {
  try {
    const p = await fetch("/api/pulse").then((r) => r.json());
    const changed = Boolean(p.live) !== pulseState.live;
    pulseState = p.live ? p : { live: false };
    if (changed) renderToday(); else updatePulse();
  } catch (_) {
    pulseState = { live: false };
    updatePulse();
  }
}

function route() {
  const view = location.hash === "#connect" ? "connect" : "today";
  document.body.dataset.view = view;
  $("view-today").hidden = view !== "today";
  $("view-connect").hidden = view !== "connect";
  for (const name of ["today", "connect"]) {
    if (name === view) $(`nav-${name}`).setAttribute("aria-current", "page"); else $(`nav-${name}`).removeAttribute("aria-current");
  }
  if (view === "connect") loadConnect();
  window.scrollTo(0, 0);
}

$("detail-close").addEventListener("click", () => $("detail").close());
$("detail").addEventListener("click", (event) => { if (event.target === $("detail")) $("detail").close(); });
window.addEventListener("hashchange", route);
loadToday().then(() => { route(); loadPulse(); });
setInterval(loadPulse, 2000);
setInterval(loadToday, 60000);
setInterval(() => { if (document.body.dataset.view === "connect") loadConnect(); }, 4000);
