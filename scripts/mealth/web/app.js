// MEALTH page, part 5 of 5: «Charts» (the day at a glance, the day journal with the food field, the live pulse,
// calories with their explanation, «From your own data», then chart groups over a chosen period), «Agent» (where each
// source stands, what the person does next, values to copy into vendor forms), loading, the language and the routes.
// The rule of the page: a number without its source and date is never drawn. Every word comes from web/lang.
"use strict";

const VIEWS = ["about", "overview", "body", "charts", "medical", "labs", "agent"];
const LEGACY = { today: "charts", connect: "agent" };

let summaryData = null, energyData = null, insightData = null, journalData = null, recordsData = null;
let todayJSON = "", connectJSON = "", recordsJSON = "", currentView = null;
let serverLanguage = null; // the language kept in mealth.json, as /api/summary last said

function fmtValue(card, value) {
  if (card.metric === "sleep_minutes" || card.metric === "sleep_need") return hoursText(value);
  if (card.unit === "clock") return clock(value);
  return unitText(value, card.unit, card.decimals);
}

function provenance(row) {
  if (!row.source || !row.day) return null;
  // A bedtime belongs to the morning it ends on, but its clock time is the evening before: name the time's own date.
  const at = row.time ? new Date(row.time).toLocaleDateString("en-CA", { timeZone: zone }) : row.day;
  const when = relDay(at === row.day ? row.day : at) + (row.time ? ", " + fmtTime(row.time) : "");
  const line = el("p", "prov", el("b", null, row.source), ` · ${when}`);
  if (row.via && row.via !== row.source) line.append(` · ${tr("app.via", { via: row.via })}`);
  return line;
}

// ——— The day at a glance: four tiles ———
// Each tile is a number over a line of the person's own usual range: the middle half (25th to 75th percentile) of the
// four weeks before that day, once there are at least seven of them. Everything is drawn in the page's one accent;
// a vendor's zones are named in words only, and only food over its target takes the flag colour.
function usualRange(card, day, days = 28) {
  const from = addDays(day, -days);
  const list = (card && card.spark || []).filter((p) => p.day >= from && p.day < day && Number.isFinite(p.value))
    .map((p) => p.value).sort((a, b) => a - b);
  if (list.length < 7) return null;
  const at = (share) => {
    const position = (list.length - 1) * share, low = Math.floor(position), high = Math.min(low + 1, list.length - 1);
    return list[low] + (list[high] - list[low]) * (position - low);
  };
  return { low: at(0.25), mid: at(0.5), high: at(0.75) };
}
const fresh = (card, days = 3) => card && card.day >= addDays(today, -days);
const stale = (card) => card.day !== today;

// Each vendor's own bands for its morning score (Oura: support.ouraring.com «Readiness Score»). Garmin's were not
// verified, so no zone is named for Body Battery.
const SCALES = {
  recovery_score: { vendor: "WHOOP", bands: [[67, "green"], [34, "yellow"], [0, "red"]] },
  readiness_score: { vendor: "Oura", bands: [[85, "optimal"], [70, "good"], [60, "fair"], [0, "attention"]] },
  body_battery: { vendor: "Garmin", bands: null },
};

function lineSleep(value, gap) {
  const shown = hoursText(value);
  if (gap === null) return tr("today.lineSleep", { value: shown });
  if (Math.abs(gap) < 20) return tr("today.lineSleepUsual", { value: shown });
  return tr(gap > 0 ? "today.lineSleepMore" : "today.lineSleepLess", { value: shown, gap: gapText(Math.abs(gap)) });
}

function todayModel(cards, energy) {
  const tiles = [], lines = [];
  const ready = ["recovery_score", "readiness_score", "body_battery"].map((key) => cards[key]).find((card) => fresh(card));
  if (ready) {
    const scale = SCALES[ready.metric], hit = scale.bands && scale.bands.find(([from]) => ready.value >= from);
    const band = hit ? hit[1] : null, value = whole(ready.value) + (ready.unit === "%" ? "%" : "");
    tiles.push({ name: ready.label, value, detail: band ? tr(`today.zone.${band}`) : tr("today.byVendor", { vendor: scale.vendor }), row: ready,
      now: ready.value, max: 100, usual: usualRange(ready, ready.day), old: stale(ready) });
    if (!stale(ready)) lines.push(band ? tr(`today.lineZone.${band}`) : tr("today.lineScore", { name: ready.label, value, vendor: scale.vendor }));
  }

  const minutes = cards.sleep_minutes, score = cards.sleep_score, need = cards.sleep_need;
  if (fresh(minutes)) {
    const range = usualRange(minutes, minutes.day);
    const detail = need && need.day === minutes.day && need.value > 0 ? tr("today.ofNeed", { share: whole(minutes.value / need.value * 100) })
      : score && score.day === minutes.day ? tr("today.sleepScore", { value: whole(score.value) })
        : range ? tr("today.usually", { value: hoursText(range.mid) }) : tr("today.night");
    tiles.push({ name: tr("today.tileSleep"), value: hoursText(minutes.value), detail, row: minutes, now: minutes.value, usual: range,
      max: Math.max(600, Math.ceil(Math.max(minutes.value, range ? range.high : 0) * 1.1 / 60) * 60), old: stale(minutes) });
    lines.push(lineSleep(minutes.value, range ? minutes.value - range.mid : null));
  } else if (fresh(score)) {
    tiles.push({ name: tr("today.tileSleep"), value: whole(score.value), detail: tr("today.sleepScoreWord"), row: score, now: score.value, max: 100,
      usual: usualRange(score, score.day), old: stale(score) });
  }

  // Load: WHOOP strain on its own 0–21 scale; without WHOOP, the steps every phone and watch count, then active calories.
  const strain = cards.strain, steps = cards.steps;
  if (fresh(strain)) {
    const range = usualRange(strain, strain.day);
    tiles.push({ name: tr("today.tileLoad"), value: num(strain.value, 1), detail: range ? tr("today.usually", { value: num(range.mid, 1) }) : tr("today.of21"),
      row: strain, now: strain.value, max: 21, usual: range, old: stale(strain), partial: strain.day === today });
    if (strain.day === today) lines.push(range ? tr("today.lineStrainUsual", { value: num(strain.value, 1), usual: num(range.mid, 1) })
      : tr("today.lineStrain", { value: num(strain.value, 1) }));
  } else if (fresh(steps)) {
    const range = usualRange(steps, steps.day);
    tiles.push({ name: tr("today.tileSteps"), value: whole(steps.value), detail: range ? tr("today.usually", { value: whole(range.mid) }) : tr("today.stepsWord"),
      row: steps, now: steps.value, max: Math.max(10000, steps.value, range ? range.high : 0) * 1.15, usual: range, old: stale(steps),
      partial: unfinished(steps) });
    if (steps.day === today) lines.push(range ? tr("today.lineStepsUsual", { value: whole(steps.value), usual: whole(range.mid) })
      : tr("today.lineSteps", { value: whole(steps.value) }));
  } else if (fresh(cards.active_kcal)) {
    const active = cards.active_kcal, range = usualRange(active, active.day);
    tiles.push({ name: active.label, value: whole(active.value), detail: range ? tr("today.usually", { value: kcal(range.mid) }) : tr("today.activeKcal"),
      row: active, now: active.value, max: Math.max(800, active.value, range ? range.high : 0) * 1.15, usual: range, old: stale(active),
      partial: unfinished(active) });
    if (active.day === today) lines.push(range ? tr("today.lineActiveUsual", { value: kcal(active.value), usual: kcal(range.mid) })
      : tr("today.lineActive", { value: kcal(active.value) }));
  }

  const eaten = cards.eaten_kcal;
  if (fresh(eaten, 7)) {
    const target = fresh(cards.target_kcal, 7) ? { value: cards.target_kcal.value, formula: false }
      : energy && energy.formula && energy.formula.ready ? { value: energy.formula.kcal, formula: true } : null;
    if (eaten.day === today) {
      tiles.push({ name: tr("today.tileFood"), value: whole(eaten.value), row: eaten, partial: eaten.note !== "final",
        detail: target ? tr(target.formula ? "today.eatenOfFormula" : "today.eatenOf", { target: kcal(target.value) }) : tr("today.eatenOnly"),
        now: eaten.value, target: target ? target.value : null,
        max: Math.max(target ? target.value : 0, eaten.value) * 1.15 || 1, over: Boolean(target) && eaten.value > target.value });
      if (target) {
        lines.push(target.formula ? tr("today.lineFoodSpent", { eaten: kcal(eaten.value), spent: kcal(target.value) })
          : eaten.value <= target.value ? tr("today.lineFoodLeft", { value: kcal(target.value - eaten.value) })
            : tr("today.lineFoodOver", { value: kcal(eaten.value - target.value) }));
      }
    } else {
      tiles.push({ name: tr("today.tileFood"), value: "—", detail: tr("today.noFoodToday"), row: eaten, last: true, now: null, max: 1 });
    }
  }
  return { tiles, line: lines.join(" ") };
}

// The usual range as a soft band, the food target as a tick, the day's value as a dot (hollow for an earlier day).
// Positions are set through the style object, which the page's Content-Security-Policy allows.
function rangeLine(item) {
  const line = el("span", "today-scale");
  line.setAttribute("aria-hidden", "true");
  if (item.usual) {
    const band = el("span", "today-band");
    band.style.left = percent(item.usual.low, item.max);
    band.style.width = `calc(${percent(item.usual.high, item.max)} - ${percent(item.usual.low, item.max)})`;
    line.append(band);
  }
  if (item.target) {
    const tick = el("span", "today-target");
    tick.style.left = percent(item.target, item.max);
    line.append(tick);
  }
  if (item.now !== null && item.now !== undefined) {
    const dot = el("span", item.over ? "today-dot over" : item.old ? "today-dot old" : "today-dot");
    dot.style.left = percent(item.now, item.max);
    line.append(dot);
  }
  return line;
}

function tile(item) {
  const row = item.row;
  const meta = el("span", "today-meta", row.source + " · " + (item.last ? shortDay(row.day) : relDay(row.day)) + (item.partial ? ` · ${tr("app.partial")}` : ""));
  const node = el("button", "today-tile", el("span", "today-name", item.name), el("strong", "today-value", item.value),
    el("span", "today-detail", item.detail), rangeLine(item), meta);
  node.type = "button";
  node.setAttribute("aria-label", `${item.name}: ${item.value}, ${item.detail}. ${meta.textContent}`);
  node.addEventListener("click", () => openDetail(row));
  return node;
}

// `notes`: «From your own data», what this morning had and how such mornings went before (morningNotes, below).
function todayCard(model, notes = []) {
  if (!model.tiles.length) return null;
  const node = el("article", "card today-card wide", el("div", "card-head", el("h2", null, tr("today.title")), el("p", "card-source", longDay(today))));
  node.append(el("div", "today-tiles", ...model.tiles.map(tile)));
  if (model.line) node.append(el("p", "today-line", model.line));
  if (notes.length) node.append(el("div", "today-facts", el("span", "today-name", tr("insights.facts")),
    el("ul", "insight-list", ...notes.map((line) => el("li", null, line)))));
  node.append(el("p", "insight-note", tr(model.tiles.some((item) => item.target) ? "today.tileNoteTarget" : "today.tileNote")));
  return node;
}

// ——— The day journal and the food field. A tap goes to /api/journal (journal.py) and from there into «What goes
// with …». A day is kept once anything is marked, «None of these» included; an empty day is unknown, not «no habit».
// The food field writes the same rows as `food add` (POST /api/food): the chosen day's calories, or diary lines.
const NEED_DAYS = 10;
let journalDay = null, focusKey = null, foodDraft = "", foodStatus = null;

// Mornings are for the evening before: until 15:00 in the person's own time zone the journal opens on yesterday.
function defaultDay(day, hour) {
  return hour < 15 ? addDays(day, -1) : day;
}
const hourNow = () => Number(new Intl.DateTimeFormat("en-GB", { hour: "numeric", hourCycle: "h23", timeZone: zone }).format(new Date()));

function journalModel(journal, day) {
  const days = (journal && journal.days) || {}, now = journal && journal.today;
  const entry = days[day] || { marks: [], none: false };
  const since = now ? addDays(now, -29) : null;
  const recent = Object.keys(days).filter((key) => since && key >= since && key <= now).length;
  return { day, today: now, yesterday: now ? addDays(now, -1) : null, none: Boolean(entry.none),
    habits: ((journal && journal.habits) || []).map((key) => ({ key, on: entry.marks.includes(key) })),
    kept: Boolean(entry.none) || entry.marks.length > 0, recent };
}

function journalStatus(recent) {
  return (recent ? tr("journal.marked", { count: recent }) : tr("journal.noneMarked")) + " " + tr("journal.rule", { need: NEED_DAYS });
}

// After a tap only the journal and the readouts that use it are read again; the page is then drawn in place.
async function journalSaved() {
  const [journal, insights] = await Promise.allSettled([readJSON("/api/journal"), readJSON("/api/insights")]);
  if (journal.status === "fulfilled") journalData = journal.value;
  if (insights.status === "fulfilled") insightData = insights.value;
  renderCharts();
}

function journalCard(insights) {
  const journal = journalData;
  if (!journal || !journal.today) return null;
  if (journalDay !== journal.today && journalDay !== addDays(journal.today, -1)) journalDay = defaultDay(journal.today, hourNow());
  const model = journalModel(journal, journalDay);
  const switcher = el("div", "journal-days");
  switcher.setAttribute("role", "group");
  switcher.setAttribute("aria-label", tr("journal.day"));
  for (const [key, name] of [[model.yesterday, tr("journal.yesterday")], [model.today, tr("journal.today")]]) {
    const button = el("button", null, name);
    button.type = "button";
    button.dataset.focus = `day:${key === model.today ? "today" : "yesterday"}`;
    button.setAttribute("aria-pressed", String(key === model.day));
    button.addEventListener("click", () => { journalDay = key; foodStatus = null; focusKey = button.dataset.focus; renderCharts(); });
    switcher.append(button);
  }
  const title = insights && insights.available ? tr(`insights.influence.${insights.score.metric}`) : null;
  const node = el("article", "card journal-card wide", el("div", "journal-head", el("h2", null, tr("journal.title")), switcher),
    el("p", "card-source", title ? tr("journal.source", { title }) : tr("journal.sourceWait")),
    el("p", "journal-ask", model.day === model.today ? tr("journal.askToday") : tr("journal.askYesterday", { day: dayMonth(model.day) })));
  const chips = el("div", "journal-chips");
  const status = el("p", "insight-note", journalStatus(model.recent));
  status.setAttribute("role", "status");
  const chip = (label, on, values, key) => {
    const button = el("button", on ? "journal-chip on" : "journal-chip", label);
    button.type = "button";
    button.dataset.focus = key;
    button.setAttribute("aria-pressed", String(on));
    button.addEventListener("click", async () => {
      chips.querySelectorAll("button").forEach((item) => { item.disabled = true; });
      try {
        await postJSON("/api/journal", { day: model.day, ...values });
        focusKey = key;
        await journalSaved();
      } catch (_) {
        chips.querySelectorAll("button").forEach((item) => { item.disabled = false; });
        status.textContent = tr("journal.notSaved");
        button.focus();
      }
    });
    return button;
  };
  for (const habit of model.habits) chips.append(chip(tr(`journal.habits.${habit.key}`), habit.on, { habit: habit.key, value: !habit.on }, `habit:${habit.key}`));
  chips.append(chip(tr("journal.none"), model.none, { none: !model.none }, "none"));
  node.append(chips, status);
  if (summaryData && summaryData.food_field) node.append(foodPart(model));
  return node;
}

function foodSaved(list) {
  return tr("food.saved", { list: list.map((d) => {
    const entry = d.target !== undefined && d.target !== null ? tr("food.savedTarget", { day: dayMonth(d.day), kcal: kcal(d.kcal), target: kcal(d.target) })
      : tr("food.savedDay", { day: dayMonth(d.day), kcal: kcal(d.kcal) });
    return d.final ? entry : tr("food.savedOpen", { entry });
  }).join("; ") });
}

function foodPart(model) {
  const known = energyData && energyData.days && energyData.days[model.day];
  const input = el("input", "journal-food-input");
  Object.assign(input, { type: "text", name: "food", autocomplete: "off", spellcheck: false, placeholder: tr("food.placeholder"), value: foodDraft });
  input.setAttribute("enterkeyhint", "done");
  input.setAttribute("aria-label", tr("food.label"));
  input.dataset.focus = "food";
  input.addEventListener("input", () => { foodDraft = input.value; });
  const save = el("button", "journal-food-save", tr("food.save"));
  save.type = "submit";
  const status = el("p", foodStatus && foodStatus.error ? "insight-note flag" : "insight-note", foodStatus ? foodStatus.text : tr("food.help"));
  status.setAttribute("role", "status");
  const form = el("form", "journal-food-form", input, save);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!input.value.trim()) return;
    input.disabled = save.disabled = true;
    try {
      const reply = await postJSON("/api/food", { text: input.value, day: model.day });
      foodDraft = "";
      foodStatus = { text: foodSaved(reply.saved || []) };
      focusKey = "food";
      todayJSON = "";
      await loadData();
    } catch (error) {
      input.disabled = save.disabled = false;
      const reason = error.reason && ["empty", "unknown", "no_kcal", "date", "window", "limit"].includes(error.reason) ? `food.error.${error.reason}` : "journal.notSaved";
      foodStatus = { text: tr(reason), error: true };
      status.textContent = foodStatus.text;
      status.className = "insight-note flag";
      input.focus();
    }
  });
  const now = known && known.eaten !== undefined && known.eaten !== null
    ? tr(known.food_final ? "food.now" : "food.nowOpen", { value: kcal(known.eaten) }) : tr("food.none");
  return el("section", "journal-food", el("span", "today-name", tr("food.head", { day: dayMonth(model.day) })),
    el("p", "journal-food-now", now), form, status);
}

// ——— Pulse with a beating heart ———
let pulseState = { live: false };

function pulseCard(cards) {
  const live = pulseState.live;
  const resting = cards.resting_hr || cards.lowest_hr_night || cards.hr_night_avg;
  if (!live && !resting) return null;
  const bpm = live ? pulseState.bpm : resting.value;
  const heart = el("span", "heart");
  heart.style.setProperty("--bpm", String(bpm));
  const value = el("strong", "pulse-value", whole(bpm));
  value.id = "pulse-value";
  const prov = live ? el("p", "prov", el("b", null, pulseState.source), ` · ${tr("app.now")} · ${tr("pulse.liveVia")}`) : provenance(resting);
  const node = el("article", "card pulse-card", el("div", "heart-stage", el("span", "heart-glow"), heart),
    el("div", "pulse-text", el("h2", null, live ? tr("pulse.now") : resting.label),
      el("p", "big", value, el("small", null, tr("units.bpmWord"))), prov));
  node.dataset.live = live ? "true" : "false";
  node.id = "pulse-card";
  return node;
}

function updatePulse() {
  const chip = $("pulse-chip");
  chip.hidden = !pulseState.live;
  if (pulseState.live) {
    $("chip-bpm").textContent = whole(pulseState.bpm);
    $("chip-unit").textContent = tr("units.bpmWord");
    $("chip-heart").style.setProperty("--bpm", String(pulseState.bpm));
    chip.title = `${pulseState.source} · ${tr("app.now")}`;
  }
  const card = $("pulse-card");
  if (card && card.dataset.live === "true" && pulseState.live) {
    $("pulse-value").textContent = whole(pulseState.bpm);
    card.querySelector(".heart").style.setProperty("--bpm", String(pulseState.bpm));
  }
  updateAboutPulse();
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
  return el("div", "bar-row", el("span", "bar-name", el("i", `dot ${kind}`), name), el("span", "bar-amount", tr("energy.perDay", { value: kcal(value) })),
    el("span", "bar-track", fill));
}

function energySource(sources, ready) {
  const food = sources.food && sources.food.length ? sources.food.join(", ") : tr("energy.foodDiary");
  const spent = ready ? (sources.device ? tr("energy.spentFormulaDevice", { device: sources.device }) : tr("energy.spentFormula"))
    : sources.device ? tr("energy.spentDevice", { device: sources.device }) : tr("energy.spentUnknown");
  return tr("energy.source", { food, spent });
}

function energyNoDays(sum) {
  const parts = [tr("energy.noDays")];
  if (sum && sum.noFood) parts.push(tr("energy.noFood", { days: tr("units.days", { count: sum.noFood }) }));
  if (sum && sum.openFood) parts.push(tr("energy.openFood", { days: tr("units.days", { count: sum.openFood }) }));
  if (sum && sum.noDevice) parts.push(tr("energy.noDevice", { days: tr("units.days", { count: sum.noDevice }) }));
  return parts.join(" ");
}

function formulaLines(f, sum, device) {
  if (!f.ready) {
    const wait = (f.food_days || 0) < (f.need_food_days || 7)
      ? tr("energy.waitFood", { need: tr("units.days", { count: f.need_food_days || 7 }), have: num(f.food_days || 0) })
      : f.fat === false ? tr("energy.waitFat")
        : tr("energy.waitWeigh", { need: tr("energy.weighIns", { count: f.need_weigh_days || 6 }), have: num(f.weigh_days || 0) });
    return [wait, device ? tr("energy.device", { device }) : tr("energy.noDeviceYet")];
  }
  const range = f.settled ? tr("energy.range", { kcal: kcal(f.kcal), low: whole(f.low), high: kcal(f.high) })
    : tr("energy.rangeSettling", { kcal: kcal(f.kcal), low: whole(f.low), high: kcal(f.high),
      days: tr("units.days", { count: f.food_days }), weighs: tr("energy.weighIns", { count: f.weigh_days }) });
  const stores = tr(f.stores <= 0 ? "energy.howFromStores" : "energy.howToStores", { eaten: kcal(f.eaten), stores: kcal(Math.abs(f.stores)) });
  const change = f.kg_per_week ? tr("energy.perWeek", { value: (f.kg_per_week > 0 ? "+" : "−") + unitText(Math.abs(f.kg_per_week), "kg", 1) }) : tr("energy.noChange");
  const weight = tr("energy.howWeight", { from: shortDay(f.from), to: shortDay(f.to), change });
  const kg = tr("energy.howKg", { kcal: kcal(f.kcal_per_kg), fat: unitText(f.fat_mass, "kg", 1), share: whole(f.fat_share * 100) });
  const lines = [range, `${stores} ${weight} ${kg}`];
  if (sum && sum.factor && device && Math.abs(sum.factor - 1) > 0.005) lines.push(tr("energy.factor", { device, own: kcal(sum.device), factor: num(sum.factor, 2) }));
  return lines;
}

function energyCard(reply) {
  const f = (reply && reply.formula) || {}, sources = (reply && reply.sources) || {};
  const sum = energyAverages(reply && reply.days, addDays(today, -30), addDays(today, -1));
  if (!sum && !f.food_days && !sources.device) return null;
  const node = el("article", "card energy-card", el("div", "card-head", el("h2", null, tr("energy.title")),
    el("span", "tag", tr("app.computed"))), el("p", "card-source", energySource(sources, f.ready)));
  if (sum && sum.days) {
    const gap = sum.balance, total = Math.round(sum.total);
    node.append(el("p", "big energy-gap", Math.abs(gap) < 0.5 ? null : el("small", null, tr(gap < 0 ? "energy.deficit" : "energy.surplus")), el("span", null, kcal(Math.abs(gap)))),
      el("p", "card-detail", tr("energy.average", { days: tr("energy.completeDays", { count: sum.days }),
        total: (total > 0 ? "+" : total < 0 ? "−" : "") + kcal(Math.abs(sum.total)) })));
    const scale = Math.max(sum.burned, sum.eaten);
    node.append(el("div", "bars", bar("burned", tr("energy.spentRow"), sum.burned, scale), bar("eaten", tr("energy.eatenRow"), sum.eaten, scale)));
  } else {
    node.append(el("p", "card-detail", energyNoDays(sum)));
  }
  node.append(el("div", "explain", el("h3", null, tr("energy.howTitle")), ...formulaLines(f, sum, sources.device).map((line) => el("p", null, line))));
  return node;
}

// ——— Detail: every value of a metric with its source ———
async function openDetail(item) {
  const reply = await readJSON(`/api/series?metric=${encodeURIComponent(item.metric)}&days=120`).catch(() => ({ rows: [] }));
  const table = el("table", null, el("tr", null, el("th", null, tr("app.detailDay")), el("th", null, tr("app.detailValue")), el("th", null, tr("app.detailSource"))));
  for (const row of (reply.rows || []).slice().reverse()) {
    if (!row.source || !row.day) continue;
    table.append(el("tr", null, el("td", null, shortDay(row.day) + (row.time ? " " + fmtTime(row.time) : "")),
      el("td", null, fmtValue(item, row.value)),
      el("td", null, row.source + (row.via ? ` · ${row.via}` : "") + (row.note ? ` · ${row.note}` : ""))));
  }
  $("detail-body").replaceChildren(table);
  $("detail-title").textContent = item.label;
  $("detail-close").setAttribute("aria-label", tr("app.close"));
  $("detail").showModal();
}

// ——— «Charge», «What is different today», «What goes with …». The numbers come from /api/insights (insights.py);
// here they only become sentences and pictures. Every line names its source and dates, calculations say they are
// ours, and nothing claims a cause.
const NIGHTLY = new Set(["bedtime", "respiratory_rate", "temp", "sleep_gap", "sleep"]);

function insightNames(data) {
  const metric = data.score.metric, source = data.score.source, vendor = data.score.vendor, unit = data.load.unit;
  return { metric, source, vendor, unit, percent: data.score.unit === "%", value: (v) => `${whole(v)}${data.score.unit}`,
    load: (v) => (unit === "strain" ? num(v, 1) : kcal(v)), bare: (v) => (unit === "strain" ? num(v, 1) : whole(v)) };
}

const outOf = (n, of, nights) => tr(nights ? "insights.outOfNights" : "insights.outOfDays", { n: num(n), count: of });
const habitName = (key) => tr(`journal.habits.${key}`).toLowerCase();

// The key a factor or rule is named by: the resting pulse, the load and the temperature each come in two kinds.
function factorKey(f, inputs) {
  if (f.key === "resting") return inputs.resting === "lowest_hr_night" ? "lowest_hr_night" : "resting_hr";
  if (f.key === "load_before") return inputs.load === "strain" ? "load_strain" : "load_kcal";
  if (f.key === "temp") return inputs.temp === "skin_temp_deviation" ? "skin_temp_deviation" : "skin_temp";
  return f.key;
}

function factorLine(f, inputs, vendor) {
  const out = outOf(f.count, f.of, NIGHTLY.has(f.key)), side = f.side === "lower" ? "lower" : "higher";
  if (f.key === "late_workout") {
    const late = f.of - f.count;
    return late ? tr("insights.factor.late_workout", { time: clock(f.value), out: outOf(late, f.of) })
      : tr("insights.factor.late_workout_never", { time: clock(f.value), days: tr("units.days", { count: f.of }) });
  }
  if (f.key === "sleep_gap") {
    const base = { sleep: span(f.sleep), need: span(f.need), vendor, out: outOf(f.count, f.of, true) };
    if (!Math.round(f.value)) return tr(`insights.factor.sleep_gap_exact.${side}`, base);
    const bigger = f.value < 0 ? f.side === "lower" : f.side === "higher";
    return tr(`insights.factor.${f.value < 0 ? "sleep_gap_short" : "sleep_gap_over"}.${bigger ? "higher" : "lower"}`, { ...base, gap: span(f.value) });
  }
  const key = factorKey(f, inputs);
  const value = {
    sleep: () => span(f.value), hrv: () => unitText(f.value, "ms"), resting_hr: () => bpmText(f.value), lowest_hr_night: () => bpmText(f.value),
    load_strain: () => num(f.value, 1), load_kcal: () => kcal(f.value), bedtime: () => clock(f.value),
    respiratory_rate: () => tr("units.perMin", { value: num(f.value, 1) }), skin_temp: () => unitText(f.value, "°C", 1),
    skin_temp_deviation: () => (f.value > 0 ? "+" : f.value < 0 ? "−" : "") + unitText(Math.abs(f.value), "°C", 2),
  }[key];
  return tr(`insights.factor.${key}.${side}`, { value: value ? value() : num(f.value, 1), out });
}

function ruleLine(f, inputs, vendor) {
  const r = f.rule;
  switch (f.key) {
    case "short_sleep":
      if (r.basis === "need") return tr("insights.rule.short_sleep_need", { vendor, span: span(r.minutes) });
      return r.usual ? tr("insights.rule.short_sleep_median", { span: span(r.minutes), median: span(r.usual) }) : tr("insights.rule.short_sleep_usual", { span: span(r.minutes) });
    case "late_workout": return tr("insights.rule.late_workout", { vendor, time: clock(r.hour) });
    case "heavy_day":
      if (inputs.load === "strain") return r.load === null || r.load === undefined ? tr("insights.rule.heavy_strain") : tr("insights.rule.heavy_strain_value", { value: num(r.load, 1) });
      return r.load === null || r.load === undefined ? tr("insights.rule.heavy_kcal") : tr("insights.rule.heavy_kcal_value", { value: kcal(r.load) });
    case "late_bed":
      return r.usual === null || r.usual === undefined ? tr("insights.rule.late_bed") : tr("insights.rule.late_bed_value", { time: clock(r.usual + r.hours), usual: clock(r.usual) });
    case "ate_over": return tr(r.basis === "target" ? "insights.rule.ate_over_target" : "insights.rule.ate_over_spent");
    case "habit": return tr("insights.rule.habit", { habit: habitName(r.habit) });
    default: return f.key;
  }
}

function morningLine(f, inputs, vendor) {
  const r = f.rule;
  switch (f.key) {
    case "short_sleep": return tr(r.basis === "need" ? "insights.morning.short_sleep_need" : "insights.morning.short_sleep_usual", { span: span(r.minutes), vendor });
    case "late_workout": return tr("insights.morning.late_workout", { time: clock(r.hour) });
    case "heavy_day": return tr(inputs.load === "strain" ? "insights.morning.heavy_strain" : "insights.morning.heavy_kcal");
    case "late_bed": return tr("insights.morning.late_bed", { span: span(r.hours * 60) });
    case "ate_over": return tr(r.basis === "target" ? "insights.morning.ate_over_target" : "insights.morning.ate_over_spent");
    case "habit": return tr("insights.morning.habit", { habit: habitName(r.habit) });
    default: return f.key;
  }
}

const ppWord = (isPercent) => tr(isPercent ? "insights.ppPercent" : "insights.ppPoints");

// «From your own data»: the factors this morning comes after, only where the person's own comparison shows a clear
// difference, said as facts about their own days. An unclear or too-small comparison says nothing here.
function morningNotes(data) {
  if (!data || !data.available || !data.influences) return [];
  const n = insightNames(data), unit = n.percent ? "%" : "";
  return (data.influences.factors || []).filter((f) => f.today === true && (f.verdict === "lower" || f.verdict === "higher"))
    .map((f) => {
      const digits = f.digits || 1;
      return tr(f.verdict === "lower" ? "insights.noteLower" : "insights.noteHigher", { head: morningLine(f, data.inputs, n.vendor),
        poss: tr(`insights.poss.${n.metric}`), value: fixed(f.diff, digits), pp: ppWord(n.percent),
        a: fixed(f.with.mean, digits) + unit, b: fixed(f.without.mean, digits) + unit });
    });
}

// The battery and the load line are drawn in the page accent; the vendor zone is named only in words.
function battery(value) {
  const box = svg("svg", { viewBox: "0 0 132 60", class: "charge-battery", "aria-hidden": "true" });
  const width = Math.max(0, Math.min(value, 100)) / 100 * 112;
  box.append(svg("rect", { x: 2, y: 2, width: 120, height: 56, rx: 13, class: "charge-shell" }),
    svg("rect", { x: 124, y: 20, width: 6, height: 20, rx: 3, class: "charge-nub" }),
    svg("rect", { x: 6, y: 6, width: width.toFixed(1), height: 48, rx: 9, class: "charge-fill" }));
  return box;
}

// Today's load over the usual final load of comparable days (the middle half, a tick at the median).
function loadBar(charge) {
  const box = svg("svg", { viewBox: "0 0 210 22", class: "charge-strain", "aria-hidden": "true", preserveAspectRatio: "none" });
  const x = (value) => Math.max(0, Math.min(value, charge.scale)) / charge.scale * 196 + 7;
  box.append(svg("rect", { x: 2, y: 8, width: 206, height: 6, rx: 3, class: "charge-track" }));
  if (charge.typical) {
    box.append(svg("rect", { x: x(charge.typical.low).toFixed(1), y: 5, width: Math.max(1, x(charge.typical.high) - x(charge.typical.low)).toFixed(1),
      height: 12, rx: 6, class: "charge-usual" }),
    svg("line", { x1: x(charge.typical.mid).toFixed(1), x2: x(charge.typical.mid).toFixed(1), y1: 3, y2: 19, class: "charge-mid" }));
  }
  if (charge.load !== null && charge.load !== undefined) box.append(svg("circle", { cx: x(charge.load).toFixed(1), cy: 11, r: 6, class: "charge-now" }));
  return box;
}

function chargeLines(data, n, c) {
  const lines = [tr(c.zone ? "insights.chargeMorningBand" : "insights.chargeMorning", { value: n.value(c.morning), name: tr(`insights.score.${n.metric}`),
    vendor: n.vendor, band: c.zone ? tr(`insights.band.${c.zone}`) : "" })];
  if (!c.typical) return [...lines, tr("insights.chargeFew")];
  const among = tr(c.matched ? "insights.amongMatched" : "insights.among", { count: c.days });
  if (c.load === null || c.load === undefined) lines.push(tr("insights.chargeNoLoad", { vendor: n.vendor, what: tr(`insights.loadAcc.${n.unit}`) }));
  else {
    const key = c.passed === 0 ? "insights.chargeNone" : c.passed === c.days ? "insights.chargeAll" : "insights.chargeSome";
    lines.push(tr(key, { Load: tr(`insights.Load.${n.unit}`), now: n.load(c.load), passed: num(c.passed), among, since: shortDay(c.since), until: shortDay(c.until) }));
  }
  const range = `${n.bare(c.typical.low)}–${n.load(c.typical.high)}`, mid = n.load(c.typical.mid);
  if (c.matched) lines.push(tr("insights.chargeTypicalMatched", { range, mid }));
  else lines.push(tr("insights.chargeTypicalWhy", { range, mid, why: data.score.bands ? tr("insights.noMatch") : tr("insights.noBands", { vendor: n.vendor }) }));
  return lines;
}

function insightCard(data) {
  if (!data || !data.available) return null;
  const n = insightNames(data), c = data.charge, w = data.why;
  const left = el("section", "insight-part", el("div", "card-head", el("h2", null, tr("insights.charge")), el("span", "tag", tr("app.computed"))),
    el("p", "card-source", tr("insights.chargeSource", { score: tr(`insights.score.${n.metric}`), load: tr(`insights.load.${n.unit}`), source: n.source })));
  if (!c.ready) left.append(el("p", "insight-line", tr("insights.chargeWait", { vendor: n.vendor })));
  else {
    left.append(el("div", "charge-meter", battery(c.morning),
      el("div", "charge-figure", el("strong", "charge-value", n.value(c.morning)), el("span", "card-detail", tr("insights.morningWord")))));
    if (c.scale && (c.typical || (c.load !== null && c.load !== undefined))) {
      left.append(el("div", "charge-scale", loadBar(c), el("span", "card-detail",
        n.unit === "strain" ? tr("insights.scaleStrain", { max: num(c.scale) }) : tr("insights.scaleKcal", { max: kcal(c.scale) }))));
    }
    left.append(...chargeLines(data, n, c).map((line) => el("p", "insight-line", line)));
  }

  const right = el("section", "insight-part", el("div", "card-head", el("h2", null, tr("insights.why")), el("span", "tag", tr("app.computed"))),
    el("p", "card-source", tr("insights.whySource", { source: n.source })));
  if (!w.ready) right.append(el("p", "insight-line", w.need_days ? tr("insights.whyNeed", { need: num(w.need_days), days: num(w.days), vendor: n.vendor })
    : tr("insights.whyWait", { vendor: n.vendor })));
  else {
    const usualDay = w.count / w.of < 0.6;
    right.append(el("p", "insight-headline", tr(usualDay ? "insights.whyUsual" : w.side === "lower" ? "insights.whyLower" : "insights.whyHigher", {
      Score: tr(`insights.Score.${n.metric}`), value: n.value(w.score), out: outOf(w.count, w.of), median: n.value(w.median),
      since: shortDay(w.since), until: shortDay(w.until) })));
    const lines = w.factors.map((f) => factorLine(f, data.inputs, n.vendor));
    const name = (key) => tr(`insights.names.${factorKey({ key }, data.inputs)}`);
    const usual = w.compared.filter((key) => !w.factors.some((f) => f.key === key)).map(name);
    if (!w.compared.length) lines.push(tr("insights.noCompared"));
    else if (w.unusual > w.factors.length) lines.push(tr("insights.moreUnusual", { count: w.unusual }));
    else if (usual.length) lines.push(tr(w.factors.length > 0 ? "insights.usualRest" : "insights.usualAll", { list: usual.join(", ") }));
    right.append(el("ul", "insight-list", ...lines.map((line) => el("li", null, line))), el("p", "insight-note", tr("insights.whyNote")));
  }
  return el("article", "card insight-card wide", left, right);
}

function forest(row, scale) {
  const box = svg("svg", { viewBox: "0 0 200 20", class: "influence-plot", "aria-hidden": "true", preserveAspectRatio: "none" });
  const x = (value) => (100 + value / scale * 94).toFixed(1);
  box.append(svg("line", { x1: 100, x2: 100, y1: 1, y2: 19, class: "influence-zero" }));
  if (row.verdict !== "few") {
    box.append(svg("line", { x1: x(row.low), x2: x(row.high), y1: 10, y2: 10, class: `influence-range ${row.verdict}` }),
      svg("circle", { cx: x(row.diff), cy: 10, r: 4.5, class: `influence-dot ${row.verdict}` }));
  }
  return box;
}

function influenceCard(data) {
  if (!data || !data.available) return null;
  const n = insightNames(data), inf = data.influences;
  const source = data.food_basis ? tr("insights.influenceSourceFood", { source: n.source }) : tr("insights.influenceSource", { source: n.source });
  const period = inf.since ? tr("insights.period", { since: yearDay(inf.since), until: yearDay(inf.until), days: tr("units.days", { count: inf.days }) }) : null;
  const node = el("article", "card influence-card wide", el("div", "card-head", el("h2", null, tr(`insights.influence.${n.metric}`)), el("span", "tag", tr("app.computed"))),
    el("p", "card-source", period ? `${source} · ${period}` : source));
  if (!inf.factors.length) {
    node.append(el("p", "insight-line", tr("insights.noMornings", { vendor: n.vendor })));
    return node;
  }
  const rows = inf.factors.map((f) => {
    const label = ruleLine(f, data.inputs, n.vendor);
    if (f.verdict === "few") return { f, label, text: tr("insights.few", { with: num(f.with.days), without: num(f.without.days) }) };
    const digits = f.digits || 1, unit = n.percent ? "%" : "";
    const range = f.spread ? tr(f.verdict === "unclear" ? "insights.rangeZero" : "insights.range", { low: signed(f.low, digits), high: signed(f.high, digits) }) : tr("insights.noSpread");
    const head = f.verdict === "unclear" ? tr("insights.unclear")
      : tr(f.verdict === "lower" ? "insights.diffLower" : "insights.diffHigher", { value: fixed(f.diff, digits), pp: ppWord(n.percent) });
    return { f, label, text: tr("insights.row", { head, a: fixed(f.with.mean, digits) + unit, b: fixed(f.without.mean, digits) + unit, range,
      with: num(f.with.days), without: num(f.without.days) }) };
  });
  const spread = Math.max(10, ...rows.filter((row) => row.f.verdict !== "few").flatMap((row) => [Math.abs(row.f.low), Math.abs(row.f.high)]));
  const scale = Math.ceil(spread / 5) * 5;
  node.append(el("div", "influence-list", ...rows.map((row) => el("div", "influence-row",
    el("div", "influence-words", el("strong", null, row.label), el("span", "influence-text", row.text)), forest(row.f, scale)))),
  el("div", "influence-axis", el("span", null, `−${num(scale)}`), el("span", null, tr("insights.axis")), el("span", null, `+${num(scale)}`)));
  if (!(inf.journal_days > 0)) node.append(el("p", "insight-note", tr("insights.journalNone")));
  node.append(el("p", "insight-note", tr(n.percent ? "insights.influenceNotePercent" : "insights.influenceNotePoints", { score: tr(`insights.score.${n.metric}`), vendor: n.vendor })));
  for (const skip of data.skipped || []) {
    const key = skip.key === "late_workout" && skip.reason === "no_intensity" ? "late_workout_intensity" : skip.key;
    node.append(el("p", "insight-note", tr(`insights.skipped.${key}`)));
  }
  return node;
}

// ——— «Charts»: groups of chart cards over a chosen period, with the day at a glance on top ———
const CHART_GROUPS = {
  main: ["recovery_score", "readiness_score", "body_battery", "sleep_minutes", "resting_hr", "hrv_rmssd", "steps", "weight"],
  sleep: ["sleep_minutes", "sleep_score", "sleep_performance", "sleep_need", "bedtime", "respiratory_rate", "hrv_night", "lowest_hr_night",
    "hr_night_avg", "skin_temp_deviation", "skin_temp", "spo2"],
  heart: ["resting_hr", "lowest_hr_night", "hr_avg", "hrv_rmssd", "hrv_sdnn", "hrv_night", "spo2", "recovery_score", "readiness_score", "body_battery"],
  activity: ["steps", "active_kcal", "strain", "workout_strain", "activity_score", "total_kcal"],
  calories: ["eaten_kcal", "total_kcal", "active_kcal", "basal_kcal", "target_kcal", "protein_g", "fat_g", "fiber_g"],
};
const PERIODS = [7, 30, 90, 365, 0];
const chartState = { group: "main", days: 30, chosen: {} };
const seriesCache = new Map();

function seriesFor(metric, days) {
  const key = `${metric}:${days}`;
  if (!seriesCache.has(key)) {
    seriesCache.set(key, readJSON(`/api/series?metric=${encodeURIComponent(metric)}&days=${days || 3650}`).catch(() => ({ rows: [] })));
  }
  return seriesCache.get(key);
}

// Axis labels stay short: sleep in hours, bedtime as a clock time, the rest as plain numbers.
function axisFormat(card) {
  if (card.metric === "sleep_minutes" || card.metric === "sleep_need") return (v) => tr("units.spanHours", { h: num(v / 60, v % 60 ? 1 : 0) });
  if (card.unit === "clock") return clock;
  return undefined;
}

function chartCard(card, rows, from, until) {
  const node = el("article", "card chart");
  node.dataset.metric = card.metric;
  const points = rows.filter((row) => row.day >= from && row.day <= until && Number.isFinite(row.value) && row.source)
    .map((row) => ({ t: Date.parse(row.day), v: row.value, day: row.day, source: row.source,
      open: unfinished(row) }));
  const title = el("button", "chart-title", card.label);
  title.type = "button";
  title.addEventListener("click", () => openDetail(card));
  const sourceLine = el("p", "chart-source", card.source);
  node.append(title, sourceLine);
  if (!points.length) {
    node.append(el("p", "chart-detail", tr("charts.noData")));
    return node;
  }
  const value = el("p", "chart-value"), detail = el("p", "chart-detail"), context = el("p", "chart-context");
  const plot = el("div", "chart-plot");
  const dates = el("div", "chart-date", el("span", null, yearDay(from)), el("span", null, yearDay(until)));
  // Totals that grow through the day (steps, calories) leave out an unfinished day: today, or the day an export was taken.
  const counted = card.summed && points.length > 1 ? points.filter((p) => !p.open) : points;
  const leftOut = points.filter((p) => !counted.includes(p));
  const sum = Charts.periodSummary(counted.map((p) => p.v));
  const periodName = tr(`charts.periodName.${chartState.days}`);
  const pick = el("select", "chart-pick");
  pick.append(Object.assign(el("option", null, tr("charts.optAverage", { period: periodName })), { value: "" }));
  for (const p of points.slice().reverse()) pick.append(Object.assign(el("option", null, fullDay(p.day)), { value: p.day }));
  const label = el("label", "chart-show", tr("charts.show"), pick);
  const format = (v) => fmtValue(card, v);
  const show = (day) => {
    const point = day ? points.find((p) => p.day === day) : null;
    chartState.chosen[card.metric] = point ? day : "";
    pick.value = point ? day : "";
    if (!point) {
      sourceLine.textContent = card.source;
      value.textContent = format(sum.value);
      detail.textContent = `${tr("charts.average", { period: periodName })} · ${tr("charts.withData", { count: sum.days })}` +
        (leftOut.length ? `, ${tr(leftOut.every((p) => p.day === today) ? "charts.withoutToday" : "charts.withoutOpen")}` : "");
      context.textContent = sum.days > 1 && sum.low !== sum.high ? tr("charts.fromTo", { low: format(sum.low), high: format(sum.high) }) : "";
    } else {
      sourceLine.textContent = point.source;
      value.textContent = format(point.v);
      detail.textContent = fullDay(point.day);
      context.textContent = "";
    }
    context.hidden = !context.textContent;
    draw(point ? point.t : null);
  };
  const draw = (selected) => Charts.timeChart(plot, { from: Date.parse(from), to: Date.parse(until), selected,
    label: tr("charts.chartLabel", { title: card.label }), yFormat: axisFormat(card),
    series: [{ points, format, maxGap: 4 }], onPoint: (p) => show(p.day === chartState.chosen[card.metric] ? "" : p.day) });
  pick.addEventListener("change", () => show(pick.value));
  node.append(value, detail, context, plot, dates, label);
  node.dataset.pending = chartState.chosen[card.metric] || "";
  node.show = show;
  return node;
}

function groupExtras(group, cards) {
  if (group === "main") {
    const pulse = pulseCard(cards), energy = energyCard(energyData);
    return [todayCard(todayModel(cards, energyData), morningNotes(insightData)), journalCard(insightData),
      pulse || energy ? el("div", pulse && energy ? "hero two wide" : "hero wide", pulse, energy) : null, insightCard(insightData)];
  }
  if (group === "sleep") return [influenceCard(insightData)];
  if (group === "heart") { const pulse = pulseCard(cards); return [pulse ? el("div", "hero wide", pulse) : null]; }
  if (group === "calories") { const energy = energyCard(energyData); return [energy ? el("div", "hero wide", energy) : null]; }
  return [];
}

let chartsDrawing = 0;
async function renderCharts() {
  const data = summaryData, view = $("view-charts");
  if (!data) return;
  const drawing = ++chartsDrawing;
  const cards = cardsByMetric(), group = chartState.group;
  const nav = el("nav", "subnav");
  nav.setAttribute("aria-label", tr("charts.groupsLabel"));
  for (const key of Object.keys(CHART_GROUPS)) {
    const link = el("a", null, tr(`charts.groups.${key}`));
    link.href = key === "main" ? "#charts" : `#charts/${key}`;
    link.setAttribute("aria-current", String(key === group));
    nav.append(link);
  }
  const period = el("div", "period");
  period.setAttribute("role", "group");
  period.setAttribute("aria-label", tr("charts.periodLabel"));
  for (const days of PERIODS) {
    const button = el("button", null, tr(`charts.periods.${days}`));
    button.type = "button";
    button.setAttribute("aria-pressed", String(days === chartState.days));
    button.addEventListener("click", () => { chartState.days = days; chartState.chosen = {}; renderCharts(); });
    period.append(button);
  }
  const head = sectionHead(longDay(today), tr("charts.title"), tr("charts.lede"));
  const controls = el("div", "chart-controls", nav, period);
  const parts = [head, controls];
  if (!data.cards.length) {
    const go = el("a", "button", tr("app.emptyButton"));
    go.href = "#agent";
    parts.push(el("article", "card empty", el("span", "heart still"), el("h2", null, tr("app.emptyTitle")), el("p", null, tr("app.emptyText")), go));
    view.replaceChildren(...parts);
    return;
  }
  const keys = CHART_GROUPS[group].filter((key) => cards[key]);
  const replies = await Promise.all(keys.map((key) => seriesFor(key, chartState.days)));
  if (drawing !== chartsDrawing) return; // a newer drawing started while the series were read
  const until = today;
  let from = chartState.days ? addDays(today, -(chartState.days - 1)) : null;
  if (!from) from = replies.flatMap((reply) => (reply.rows || []).map((row) => row.day)).filter(Boolean).sort()[0] || addDays(today, -29);
  const range = el("p", "range", `${fullDay(from)} — ${fullDay(until)}`);
  const grid = el("div", "charts", ...groupExtras(group, cards).filter(Boolean),
    ...keys.map((key, i) => chartCard(cards[key], replies[i].rows || [], from, until)));
  if (!grid.children.length) grid.append(el("p", "card-detail", tr("charts.emptyGroup")));
  parts.push(range, grid);
  // A redraw (a tap, a save, the minute refresh) keeps the focus where it was: the same chip or the food field.
  const active = document.activeElement;
  const keep = focusKey || (active && view.contains(active) && active.dataset.focus) || null;
  focusKey = null;
  view.replaceChildren(...parts);
  for (const card of grid.querySelectorAll(".chart[data-metric]")) if (card.show) card.show(card.dataset.pending);
  const target = keep && view.querySelector(`[data-focus="${keep}"]`);
  if (target) {
    target.focus({ preventScroll: true });
    if (target.tagName === "INPUT") target.setSelectionRange(target.value.length, target.value.length);
  }
  updatePulse();
}

// ——— «Agent»: the sources the agent connects, one step at a time ———
function linkButton(url, text) {
  const link = el("a", "button", text || tr("app.open"), el("span", "arrow", " ↗"));
  link.href = url;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  return link;
}

function stepItem(step, index, count, state) {
  const node = el("li", `step ${state}`,
    el("div", "step-head", el("span", "step-no", state === "done" ? "✓" : String(index + 1)),
      el("span", "step-of", tr("agent.stepOf", { i: index + 1, n: count })),
      el("span", `who ${step.who}`, step.who === "person" ? tr("agent.you") : tr("agent.agentWho")),
      el("span", "step-min", tr("agent.minutes", { m: step.minutes })),
      state === "current" ? el("span", "now-badge", tr("agent.current")) : null),
    el("p", "do", step.do));
  if (step.why) node.append(el("p", "why", step.why));
  if (step.wait) node.append(el("p", "wait", step.wait));
  if (step.url) node.append(linkButton(step.url));
  for (const item of step.copy || []) node.append(copyRow(item.label, item.value));
  return node;
}

function sourceCard(name, info) {
  const count = info.steps.length, status = info.status;
  const node = el("article", "card source-card");
  node.dataset.status = status;
  node.dataset.key = name;
  const left = info.steps.slice(info.step).filter((s) => s.who === "person").reduce((sum, s) => sum + s.minutes, 0);
  const progress = status === "connected" ? tr("agent.stepOf", { i: count, n: count })
    : tr("agent.stepOf", { i: Math.min(info.step + 1, count), n: count }) + (left ? " · " + tr("agent.minutes", { m: left }) : "");
  node.append(el("header", "source-head",
    el("div", null, el("h2", null, info.name), el("p", "devices", info.devices)),
    el("div", "source-status", el("span", `pill ${status}`, tr(`agent.status.${status}`)), el("span", "source-progress", progress))));
  if (status === "connected") {
    // Daily files say when the last one came; the time of the last read would look like fresh data.
    const bits = [info.last_ok && !info.last_file ? (info.rows ? tr("agent.dataFromRows", { day: relDay(info.last_ok.slice(0, 10)), rows: tr("app.rows", { count: info.rows }) })
      : tr("agent.dataFrom", { day: relDay(info.last_ok.slice(0, 10)) })) : null,
    info.exported_at ? tr("agent.exportFrom", { day: shortDay(info.exported_at.slice(0, 10)) }) : null,
    info.last_file ? tr("agent.liveFrom", { day: `${relDay(zoneDay(info.last_file))}, ${fmtTime(info.last_file)}` }) : null].filter(Boolean);
    if (bits.length) node.append(el("p", "card-detail", bits.join(" · ")));
    if (info.stale) node.append(el("p", "card-detail card-warn", tr("agent.liveStale")));
    if (info.found_sources && info.found_sources.length) node.append(el("p", "card-detail", tr("agent.foundIn", { list: info.found_sources.join(", ") })));
  }
  node.append(el("div", "facts", el("p", null, el("b", null, tr("agent.adds") + ". "), info.adds),
    info.needs ? el("p", null, el("b", null, tr("agent.needs") + ". "), info.needs) : null));
  if (status === "agent" && info.waiting) node.append(el("p", "card-detail", tr("agent.liveWaiting", { count: info.waiting })));
  if (status === "error") {
    const fix = el("div", "fix", el("h3", null, tr("agent.fixTitle")), el("p", null, info.fix));
    if (info.fix_command) fix.append(copyRow(tr("app.terminal"), info.fix_command));
    node.append(fix);
  }
  const steps = el("ol", "steps", ...info.steps.map((step, i) => stepItem(step, i, count,
    status === "connected" || i < info.step ? "done" : i === info.step ? "current" : "next")));
  if (status === "connected") {
    const fold = el("details", "fold", el("summary", null, tr("agent.howConnected")), steps);
    fold.dataset.key = `${name}-steps`;
    node.append(fold);
  } else {
    node.append(steps);
  }
  if (info.pitfalls && info.pitfalls.length) {
    const fold = el("details", "fold pitfalls", el("summary", null, tr("agent.pitfalls", { count: info.pitfalls.length })),
      el("ul", null, ...info.pitfalls.map((p) => el("li", null, p))));
    fold.dataset.key = `${name}-pitfalls`;
    node.append(fold);
  }
  return node;
}

function otherCard(name, info) {
  const time = info.wait_minutes ? tr("agent.personTimeWait", { m: info.person_minutes, w: info.wait_minutes }) : tr("agent.personTime", { m: info.person_minutes });
  return el("article", "card other-card", el("h3", null, info.name), el("p", "devices", info.devices), el("p", "card-detail", info.adds),
    el("p", "card-detail", time), copyRow("", tr("agent.askAgent", { name: info.name }), tr("agent.copyAsk")));
}

let connectData = null;

function renderConnect() {
  const c = connectData, view = $("view-agent");
  if (!c) return;
  const open = new Set([...view.querySelectorAll("details[open]")].map((d) => d.dataset.key));
  const bar = el("div", "progress");
  for (const name of c.plan) {
    const piece = el("span", `progress-piece ${c.sources[name].status}`);
    piece.title = `${c.sources[name].name}: ${tr(`agent.status.${c.sources[name].status}`)}`;
    bar.append(piece);
  }
  const title = c.total && c.done === c.total ? tr("agent.allConnected") : tr("agent.title", { done: c.done, total: c.total });
  const lede = (c.person_minutes_left ? tr("agent.left", { minutes: c.person_minutes_left }) + " " : "") + tr("agent.lede");
  const parts = [sectionHead(tr("agent.kicker"), title, lede, bar)];
  parts.push(el("div", "source-list", ...c.plan.map((name) => sourceCard(name, c.sources[name]))));
  const v = c.values;
  parts.push(el("article", "card forms", el("h2", null, tr("agent.formsTitle")), el("p", "card-detail", tr("agent.formsText")),
    copyRow(tr("agent.redirect"), v.redirect), copyRow(tr("agent.redirectHttps"), v.redirect_https), copyRow(tr("agent.privacy"), v.privacy),
    copyRow(tr("agent.home"), v.home)));
  const others = c.order.filter((name) => !c.plan.includes(name));
  if (others.length) {
    parts.push(el("section", "group", el("h2", null, tr("agent.othersTitle")), el("p", "lede", tr("agent.othersText")),
      el("div", "others-grid", ...others.map((name) => otherCard(name, c.sources[name])))));
  }
  const mac = el("details", "fold card mac", el("summary", null, tr("agent.macTitle")), el("ul", null, ...c.pitfalls.map((p) => el("li", null, p))));
  mac.dataset.key = "mac";
  parts.push(mac);
  view.replaceChildren(...parts);
  for (const fold of view.querySelectorAll("details")) if (open.has(fold.dataset.key)) fold.open = true;
}

// ——— The header, the language and the footer ———
function applyLanguage() {
  const nav = $("nav");
  nav.setAttribute("aria-label", tr("app.sections"));
  nav.replaceChildren(...VIEWS.map((view) => {
    const link = el("a", null, tr(`nav.${view}`));
    link.href = `#${view}`;
    link.id = `nav-${view}`;
    return link;
  }));
  const pick = $("lang-pick");
  const languages = (summaryData && summaryData.languages) || [{ code: lang, name: (words._meta && words._meta.name) || lang }];
  pick.replaceChildren(...languages.map((item) => Object.assign(el("option", null, item.name), { value: item.code })));
  pick.value = lang;
  pick.setAttribute("aria-label", tr("app.language"));
  $("fine").textContent = tr("app.fine");
  $("sources-title").textContent = tr("app.sourcesTitle");
  $("demo").textContent = tr("app.demo");
  $("detail-close").setAttribute("aria-label", tr("app.close"));
  document.title = `MEALTH · ${tr(`nav.${currentView || "about"}`)}`;
}

function renderSources() {
  const data = summaryData;
  if (!data) return;
  // The line comes whole from the dictionary; only the source name inside it is set in bold.
  $("sources").replaceChildren(...data.sources.map((s) => {
    const [before, after] = tr("app.sourceLine", { source: "\u0000", via: s.via, rows: tr("app.rows", { count: s.rows }), last: shortDay(s.last_day),
      fetched: shortDay((s.fetched_at || "").slice(0, 10)) }).split("\u0000");
    return el("li", null, before, el("b", null, s.source), after);
  }));
}

async function chooseLanguage(code) {
  try {
    await postJSON("/api/language", { language: code });
    serverLanguage = code;
  } catch (_) {
    // Not kept on this Mac, but the page still switches for now.
  }
  await loadWords(code);
  todayJSON = connectJSON = recordsJSON = "";
  seriesCache.clear();
  historyCache.clear();
  await loadData();
  route();
}

// ——— Loading and routing ———
async function loadData() {
  const [data, energy, insights, journal] = await Promise.all([readJSON("/api/summary"),
    readJSON("/api/energy").catch(() => null), readJSON("/api/insights").catch(() => null), readJSON("/api/journal").catch(() => null)]);
  const text = JSON.stringify([data.cards, data.sources, data.today, data.food_field, data.profile, data.language, energy, insights, journal]);
  if (text === todayJSON) return false;
  if (todayJSON) { seriesCache.clear(); historyCache.clear(); }
  todayJSON = text;
  summaryData = data;
  energyData = energy;
  insightData = insights;
  journalData = journal;
  zone = data.timezone || undefined;
  today = data.today || today;
  if (!english.app || data.language !== serverLanguage) {
    serverLanguage = data.language;
    await loadWords(data.language);
  }
  applyLanguage();
  $("demo").hidden = !data.demo;
  renderSources();
  if (currentView) renderView(currentView);
  return true;
}

async function loadConnect() {
  const text = await fetch("/api/connect").then((r) => r.text());
  if (text === connectJSON) return;
  connectJSON = text;
  connectData = JSON.parse(text);
  if (currentView === "agent") renderConnect();
}

async function loadRecords() {
  const text = await fetch("/api/records").then((r) => r.text()).catch(() => "");
  if (!text || text === recordsJSON) return;
  recordsJSON = text;
  recordsData = JSON.parse(text);
  if (["overview", "medical", "labs"].includes(currentView)) renderRecords(currentView);
}

async function loadPulse() {
  try {
    const p = await readJSON("/api/pulse");
    const changed = Boolean(p.live) !== pulseState.live;
    pulseState = p.live ? { ...p, source: p.source || tr("pulse.sensor") } : { live: false };
    if (changed && (currentView === "charts" || currentView === "about")) renderView(currentView); else updatePulse();
  } catch (_) {
    pulseState = { live: false };
    updatePulse();
  }
}

let routeDetail = null;
function renderView(view) {
  if (view === "about") renderAbout();
  else if (view === "body") renderBody(routeDetail);
  else if (view === "charts") renderCharts();
  else if (view === "agent") renderConnect();
  else renderRecords(view);
}

function route() {
  const [first, second] = location.hash.replace(/^#/, "").split("/");
  let view = LEGACY[first] || first || "about";
  if (!VIEWS.includes(view)) view = "about";
  const changed = view !== currentView;
  currentView = view;
  routeDetail = second ? decodeURIComponent(second) : null;
  if (view === "charts") chartState.group = CHART_GROUPS[routeDetail] ? routeDetail : "main";
  document.body.dataset.view = view;
  for (const name of VIEWS) {
    $(`view-${name}`).hidden = name !== view;
    const link = $(`nav-${name}`);
    if (link) { if (name === view) link.setAttribute("aria-current", "page"); else link.removeAttribute("aria-current"); }
  }
  document.title = `MEALTH · ${tr(`nav.${view}`)}`;
  if (view === "agent") loadConnect();
  if (["overview", "medical", "labs"].includes(view)) loadRecords();
  renderView(view);
  if (changed) window.scrollTo(0, 0);
}

$("detail-close").addEventListener("click", () => $("detail").close());
$("detail").addEventListener("click", (event) => { if (event.target === $("detail")) $("detail").close(); });
$("lang-pick").addEventListener("change", (event) => chooseLanguage(event.target.value));
window.addEventListener("hashchange", route);
loadData().then(() => { route(); loadPulse(); });
setInterval(loadPulse, 2000);
setInterval(loadData, 60000);
setInterval(() => { if (currentView === "agent") loadConnect(); }, 4000);
