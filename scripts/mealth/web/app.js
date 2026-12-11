// MEALTH page, part 6 of 6: «Charts» (the day at a glance, the day journal with the food field, the live pulse,
// calories with their explanation, «From your own data», then chart groups over a chosen period), «Agent» (where each
// source stands, what the person does next, values to copy into vendor forms), loading, the language and the routes.
// The rule of the page: a number without its source and date is never drawn. Every word comes from web/lang.
"use strict";

const VIEWS = ["about", "overview", "body", "charts", "medical", "labs", "agent"];
const LEGACY = { today: "charts", connect: "agent" };

let summaryData = null, energyData = null, insightData = null, journalData = null, recordsData = null, storyData = null;
let labsData = null, labsJSON = "";
let medicalData = null, medicalJSON = "", overviewData = null, overviewJSON = "";
let todayJSON = "", connectJSON = "", recordsJSON = "", currentView = null;
let serverLanguage = null; // the language kept in mealth.json, as /api/summary last said

function fmtValue(card, value) {
  if (card.metric === "sleep_minutes" || card.metric === "sleep_need") return hoursText(value);
  if (card.unit === "clock") return clock(value);
  if (card.unit === "min") return span(value);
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
  // Workouts are a part of spent only where the same device recorded them; days without any count as none.
  const moved = rows.some(([, row]) => Number.isFinite(row.workouts));
  return { days: rows.length, noFood, openFood, noDevice, eaten: mean("eaten"), burned: mean("burned"), balance: mean("balance"),
    workouts: moved ? mean("workouts") : null,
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
    if (sum.workouts >= 1) {
      node.append(el("p", "card-detail", tr("energy.workoutsPart", { value: kcal(sum.workouts), rest: kcal(Math.max(sum.burned - sum.workouts, 0)),
        device: sources.device || "" })));
    }
  } else {
    node.append(el("p", "card-detail", energyNoDays(sum)));
  }
  node.append(el("div", "explain", el("h3", null, tr("energy.howTitle")), ...formulaLines(f, sum, sources.device).map((line) => el("p", null, line))));
  return node;
}

// ——— Detail: one metric over a longer stretch (a larger chart, its average, median, lowest and highest, every value
// with its source), and one day: every number of that day beside the person's own median of the four weeks before ———
function detailStats(rows, from, until, summed) {
  const inside = rows.filter((row) => row.day >= from && row.day <= until && Number.isFinite(row.value) && row.source);
  const counted = summed && inside.length > 1 ? inside.filter((row) => !unfinished(row)) : inside;
  if (!counted.length) return null;
  const values = counted.map((row) => row.value);
  const pick = (better) => counted.reduce((best, row) => (better(row.value, best.value) ? row : best));
  const last = inside[inside.length - 1];
  return { days: counted.length, leftOut: inside.length - counted.length, mean: values.reduce((a, b) => a + b, 0) / values.length,
    median: Charts.median(values), low: pick((a, b) => a < b), high: pick((a, b) => a > b), last };
}

// The median of the same source's 28 days before `day`, once seven of them have data.
function usualBefore(rows, day, source) {
  const from = addDays(day, -28);
  const values = rows.filter((row) => row.day >= from && row.day < day && row.source === source && Number.isFinite(row.value) && !unfinished(row))
    .map((row) => row.value);
  return values.length >= 7 ? { value: Charts.median(values), days: values.length } : null;
}

function statCell(name, value, when) {
  return el("div", "detail-stat", el("span", "today-name", name), el("strong", null, value), when ? el("span", "card-detail", when) : null);
}

function dayButton(day, text) {
  const button = el("button", "linkish", text || fullDay(day));
  button.type = "button";
  button.addEventListener("click", () => openDay(day));
  return button;
}

function showDialog(title, ...parts) {
  $("detail-title").textContent = title;
  $("detail-close").setAttribute("aria-label", tr("app.close"));
  $("detail-body").replaceChildren(...parts);
  const box = $("detail");
  if (!box.open) box.showModal();
  box.scrollTop = 0;
}

async function openDetail(item, focusDay) {
  const days = chartState.days === 0 ? 0 : Math.max(chartState.days, 90);
  const reply = await readJSON(`/api/series?metric=${encodeURIComponent(item.metric)}&days=${days || 3650}`).catch(() => ({ rows: [] }));
  const rows = (reply.rows || []).filter((row) => row.source && row.day && Number.isFinite(row.value));
  const until = today, from = days ? addDays(today, -(days - 1)) : (rows[0] ? rows[0].day : today);
  const format = (v) => fmtValue(item, v);
  const head = el("p", "card-source", tr("detail.lede", { period: fullDay(from) + " — " + fullDay(until) }));
  const stats = detailStats(rows, from, until, item.summed);
  if (!stats) { showDialog(item.label, head, el("p", "card-detail", tr("charts.noData"))); return; }
  const grid = el("div", "detail-stats",
    statCell(tr("detail.average"), format(stats.mean), tr("charts.withData", { count: stats.days })),
    statCell(tr("detail.median"), format(stats.median)),
    statCell(tr("detail.lowest"), format(stats.low.value), shortDay(stats.low.day)),
    statCell(tr("detail.highest"), format(stats.high.value), shortDay(stats.high.day)),
    statCell(tr("detail.latest"), format(stats.last.value), `${stats.last.source} · ${relDay(stats.last.day)}`));
  const plot = el("div", "chart-plot detail-plot");
  const points = rows.filter((row) => row.day >= from).map((row) => ({ t: Date.parse(row.day), v: row.value, day: row.day, label: row.source }));
  const table = el("table", null, el("tr", null, el("th", null, tr("app.detailDay")), el("th", null, tr("app.detailValue")),
    el("th", null, tr("detail.usual")), el("th", null, tr("app.detailSource"))));
  for (const row of rows.filter((r) => r.day >= from).slice().reverse()) {
    const usual = usualBefore(rows, row.day, row.source);
    const line = el("tr", row.day === focusDay ? "chosen" : null, el("td", null, dayButton(row.day, shortDay(row.day) + (row.time ? " " + fmtTime(row.time) : ""))),
      el("td", null, format(row.value) + (item.summed && unfinished(row) ? ` · ${tr("app.partial")}` : "")),
      el("td", null, usual ? format(usual.value) : "—"),
      el("td", null, row.source + (row.via ? ` · ${row.via}` : "") + (row.note && row.note !== "final" ? ` · ${row.note}` : "")));
    table.append(line);
  }
  showDialog(item.label, head, grid, plot, el("p", "insight-note", tr("detail.hint")), el("div", "detail-table", table));
  requestAnimationFrame(() => Charts.timeChart(plot, { from: Date.parse(from), to: Date.parse(until), height: 230,
    label: tr("charts.chartLabel", { title: item.label }), yFormat: axisFormat(item), selected: focusDay ? Date.parse(focusDay) : null,
    average: { value: stats.mean, label: tr("detail.averageLine", { value: format(stats.mean) }) },
    series: [{ points, format, maxGap: 4 }], onPoint: (p) => openDay(p.day), onOpen: (p) => openDay(p.day) }));
}

async function openDay(day) {
  const reply = await readJSON(`/api/day?day=${encodeURIComponent(day)}`).catch(() => null);
  const nav = el("div", "detail-days");
  for (const [shift, key] of [[-1, "day.before"], [1, "day.after"]]) {
    const button = el("button", "ghost", tr(key));
    button.type = "button";
    button.disabled = shift > 0 && day >= today;
    button.addEventListener("click", () => openDay(addDays(day, shift)));
    nav.append(button);
  }
  const values = (reply && reply.values) || [], sessions = (reply && reply.workouts) || [];
  if (!values.length && !sessions.length) { showDialog(longDay(day), nav, el("p", "card-detail", tr(reply ? "day.none" : "day.notRead"))); return; }
  const parts = [nav, el("p", "card-source", tr("day.lede"))];
  let group = null, list = null;
  for (const item of values) {
    if (item.group !== group) {
      group = item.group;
      list = el("div", "day-list");
      parts.push(el("h3", "day-group", tr(`groups.${group}`)), list);
    }
    const open = el("button", "linkish", item.label);
    open.type = "button";
    open.addEventListener("click", () => openDetail(item, day));
    const usual = item.usual !== null && item.usual !== undefined ? tr("day.usual", { value: fmtValue(item, item.usual) }) : tr("day.noUsual");
    list.append(el("div", "day-row", open, el("strong", null, fmtValue(item, item.value)), el("span", "card-detail", usual),
      el("span", "card-detail", item.source + (item.time ? ` · ${fmtTime(item.time)}` : "") + (item.others ? ` · ${tr("day.others", { count: item.others })}` : ""))));
  }
  if (sessions.length) {
    const list = el("div", "day-list");
    for (const s of sessions) {
      list.append(el("div", "day-row", el("span", null, sportName(s.sport)), el("strong", null, Number.isFinite(s.minutes) ? span(s.minutes) : "—"),
        el("span", "card-detail", workoutLines(s).filter(([name]) => name !== tr("workouts.minutes")).map(([, value]) => value).join(" · ")),
        el("span", "card-detail", `${s.source} · ${fmtTime(s.end)}`)));
    }
    parts.push(el("h3", "day-group", tr("workouts.title")), list);
  }
  showDialog(longDay(day) + (day.slice(0, 4) !== today.slice(0, 4) ? ` ${day.slice(0, 4)}` : ""), ...parts);
}

// ——— «This week against the week before» and «Month by month»: /api/story (story.py) ———
// A change in minutes reads as a span («10 min», «1 h 5 min»), not as a clock-like «0 h 10 min».
const changeText = (row, delta) => `${delta > 0 ? "↑" : "↓"} ${row.unit === "min" ? span(delta) : fmtValue(row, Math.abs(delta))}`;

function weekCard(data) {
  const rows = (data && data.week) || [];
  if (!rows.length) return null;
  const first = rows[0];
  const node = el("article", "card week-card wide", el("div", "card-head", el("h2", null, tr("story.weekTitle")), el("span", "tag", tr("app.computed"))),
    el("p", "card-source", tr("story.weekSource", { now: `${shortDay(first.split)} – ${shortDay(first.until)}`, before: `${shortDay(first.from)} – ${shortDay(addDays(first.split, -1))}` })));
  const list = el("div", "week-list");
  for (const row of rows) {
    const format = (v) => fmtValue(row, v);
    const flat = format(row.now) === format(row.before);
    const change = flat ? tr("story.same") : changeText(row, row.change);
    const open = el("button", "linkish week-name", row.label);
    open.type = "button";
    open.addEventListener("click", () => openDetail(row));
    list.append(el("div", "week-row", open, el("strong", null, format(row.now)), el("span", "week-change", change),
      el("span", "card-detail", tr("story.weekBefore", { value: format(row.before) })),
      el("span", "card-detail", `${row.source} · ${tr("story.weekDays", { now: row.days_now, before: row.days_before })}`)));
  }
  node.append(list, el("p", "insight-note", tr("story.weekNote")));
  return node;
}

const monthName = (month) => dateText(`${month}-15`, { month: "short", year: "numeric" });

function monthsCard(data) {
  const rows = (data && data.months) || [];
  if (!rows.length) return null;
  const node = el("article", "card months-card wide", el("div", "card-head", el("h2", null, tr("story.monthsTitle")), el("span", "tag", tr("app.computed"))),
    el("p", "card-source", tr("story.monthsSource")));
  const tiles = el("div", "months-tiles");
  const charts = [];
  for (const row of rows) {
    const format = (v) => fmtValue(row, v);
    const delta = row.last.value - row.first.value, same = format(Math.abs(delta)) === format(0);
    const plot = el("div", "months-plot");
    const open = el("button", "months-tile", el("span", "today-name", row.label), el("strong", "today-value", format(row.last.value)),
      el("span", "today-detail", `${monthName(row.last.month)}${row.last.open ? ` · ${tr("story.monthOpen")}` : ""}`),
      el("span", "card-detail", same ? tr("story.monthsSame", { month: monthName(row.first.month) })
        : tr("story.monthsFrom", { change: changeText(row, delta), value: format(row.first.value), month: monthName(row.first.month) })),
      plot, el("span", "today-meta", row.source));
    open.type = "button";
    open.addEventListener("click", () => openDetail(row));
    tiles.append(open);
    charts.push([plot, row]);
  }
  node.append(tiles, el("p", "insight-note", tr("story.monthsNote")));
  requestAnimationFrame(() => {
    for (const [plot, row] of charts) {
      const points = row.points.map((p) => ({ t: Date.parse(`${p.month}-15`), v: p.value, date: monthName(p.month), label: tr("story.monthDays", { count: p.days }) }));
      Charts.timeChart(plot, { from: points[0].t - 20 * Charts.DAY, to: points[points.length - 1].t + 20 * Charts.DAY, height: 50, compact: true,
        yAxis: false, series: [{ points, format: (v) => fmtValue(row, v), dots: "all" }], label: row.label });
    }
  });
  return node;
}

// ——— Workouts: /api/workouts (workouts.py) ———
const workoutsCache = new Map();
function workoutsFor(days) {
  const key = String(days || 3650);
  if (!workoutsCache.has(key)) workoutsCache.set(key, readJSON(`/api/workouts?days=${days || 3650}`).catch(() => null));
  return workoutsCache.get(key);
}

function sportName(key) {
  if (!key) return tr("workouts.unnamed");
  const word = tr(`workouts.sports.${key}`);
  return word === `workouts.sports.${key}` ? key.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase()) : word;
}

function workoutLines(session) {
  const lines = [];
  if (Number.isFinite(session.minutes)) lines.push([tr("workouts.minutes"), span(session.minutes)]);
  if (Number.isFinite(session.kcal)) lines.push([tr("workouts.kcal"), kcal(session.kcal)]);
  if (Number.isFinite(session.km)) lines.push([tr("workouts.km"), unitText(session.km, "km", 1)]);
  if (Number.isFinite(session.hr_avg)) lines.push([tr("workouts.hrAvg"), bpmText(session.hr_avg)]);
  if (Number.isFinite(session.hr_max)) lines.push([tr("workouts.hrMax"), bpmText(session.hr_max)]);
  if (Number.isFinite(session.strain)) lines.push([tr("workouts.strain"), num(session.strain, 1)]);
  return lines;
}

function workoutsCard(data) {
  const node = el("article", "card workouts-card wide", el("div", "card-head", el("h2", null, tr("workouts.title"))));
  if (!data || !data.source) {
    node.append(el("p", "card-detail", tr("workouts.none")));
    return node;
  }
  node.append(el("p", "card-source", data.source + (data.others.length ? ` · ${tr("workouts.others", { list: data.others.join(", ") })}` : "")));
  const t = data.totals || { count: 0 };
  const periodName = tr(`charts.periodName.${chartState.days}`);
  node.append(el("p", "big", el("span", null, num(t.count)), el("small", null, tr("workouts.count", { count: t.count }))),
    el("p", "card-detail", [tr("workouts.period", { period: periodName, days: tr("units.days", { count: t.days || 0 }) }),
      Number.isFinite(t.minutes) && t.count ? tr("workouts.totalTime", { value: span(t.minutes) }) : null,
      Number.isFinite(t.kcal) && t.count ? kcal(t.kcal) : null,
      Number.isFinite(t.km) && t.count ? unitText(t.km, "km", 1) : null].filter(Boolean).join(" · ")));
  if (t.sports && t.sports.length) node.append(el("p", "card-detail", t.sports.map(([key, count]) => `${sportName(key)} · ${num(count)}`).join(", ")));
  const weeks = data.weeks || [];
  if (weeks.length >= 2) {
    const byMinutes = weeks.every((w) => w.minutes !== null && w.minutes !== undefined);
    const plot = el("div", "chart-plot");
    node.append(el("h3", "energy-head", tr(byMinutes ? "workouts.weeksMinutes" : "workouts.weeksCount")), plot);
    // Minutes are drawn in hours, so the axis gets whole hours.
    const points = weeks.map((w) => ({ t: Date.parse(w.week) + 3 * Charts.DAY, v: byMinutes ? w.minutes / 60 : w.count, open: w.open,
      date: tr("workouts.weekOf", { day: shortDay(w.week) }), label: tr("workouts.count", { count: w.count }) + (w.open ? ` · ${tr("workouts.weekOpen")}` : "") }));
    requestAnimationFrame(() => Charts.timeChart(plot, { from: points[0].t - 4 * Charts.DAY, to: points[points.length - 1].t + 4 * Charts.DAY, yMin: 0, height: 150,
      label: tr("workouts.title"), yFormat: byMinutes ? (v) => tr("units.spanHours", { h: num(v, v % 1 ? 1 : 0) }) : (v) => num(v),
      series: [{ points, bars: true, format: byMinutes ? (v) => span(v * 60) : (v) => num(v) }] }));
  }
  const sessions = data.sessions || [];
  if (!sessions.length) {
    node.append(el("p", "card-detail", tr("workouts.noneInPeriod")));
    return node;
  }
  const pick = el("select", "chart-pick");
  sessions.forEach((s, i) => pick.append(Object.assign(el("option", null, `${shortDay(s.day)} ${fmtTime(s.end)} · ${sportName(s.sport)}`), { value: String(i) })));
  const stats = el("dl", "session-stats");
  const show = () => {
    const session = sessions[Number(pick.value)];
    stats.replaceChildren(...workoutLines(session).flatMap(([name, value]) => [el("dt", null, name), el("dd", null, value)]));
  };
  pick.addEventListener("change", show);
  node.append(el("label", "chart-show", tr("workouts.pick", { count: sessions.length }), pick), stats);
  show();
  return node;
}

// ——— Eaten and spent by day: /api/energy days, the same numbers as the calories card ———
function energyDaysCard(reply, from, until) {
  const days = Object.entries((reply && reply.days) || {}).filter(([day]) => day >= from && day <= until);
  const eaten = days.filter(([, row]) => Number.isFinite(row.eaten) && row.food_final).map(([day, row]) => ({ t: Date.parse(day), v: row.eaten, day }));
  const burned = days.filter(([day, row]) => Number.isFinite(row.burned) && day < today).map(([day, row]) => ({ t: Date.parse(day), v: row.burned, day }));
  const balance = days.filter(([, row]) => Number.isFinite(row.balance)).map(([day, row]) => ({ t: Date.parse(day), v: row.balance, day }));
  const node = el("article", "card chart energy-days wide", el("h2", "chart-title-text", tr("energy.daysTitle")));
  if (!eaten.length && !burned.length) {
    node.append(el("p", "chart-detail", tr("energy.daysNone")));
    return node;
  }
  node.append(el("p", "chart-source", tr("energy.daysSource")));
  const plot = el("div", "chart-plot");
  const legend = el("p", "chart-legend", el("i", "dot burned"), tr("energy.spentRow"), " ", el("i", "dot eaten"), tr("energy.eatenRow"));
  node.append(legend, plot);
  let balancePlot = null;
  if (balance.length) {
    balancePlot = el("div", "chart-plot");
    const mean = balance.reduce((total, p) => total + p.v, 0) / balance.length;
    node.append(el("h3", "energy-head", tr("energy.balanceTitle")), el("p", "chart-detail", tr("energy.balanceDetail", {
      value: (mean > 0 ? "+" : mean < 0 ? "−" : "") + kcal(Math.abs(mean)), days: tr("energy.completeDays", { count: balance.length }) })), balancePlot);
  } else {
    node.append(el("p", "chart-detail", tr("energy.balanceNone")));
  }
  const signedKcal = (v) => (v > 0 ? "+" : v < 0 ? "−" : "") + kcal(Math.abs(v));
  requestAnimationFrame(() => {
    Charts.timeChart(plot, { from: Date.parse(from), to: Date.parse(until), label: tr("energy.daysTitle"),
      series: [{ name: tr("energy.spentRow"), points: burned, format: kcal, maxGap: 2, area: false },
        { name: tr("energy.eatenRow"), points: eaten, format: kcal, maxGap: 2, area: false, color: "var(--food)" }] });
    if (balancePlot) Charts.timeChart(balancePlot, { from: Date.parse(from), to: Date.parse(until), height: 140, label: tr("energy.balanceTitle"),
      series: [{ points: balance, format: signedKcal, bars: true }] });
  });
  return node;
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
  sleep: ["sleep_minutes", "sleep_score", "sleep_performance", "sleep_need", "sleep_deep", "sleep_rem", "sleep_light", "sleep_awake",
    "sleep_efficiency", "bedtime", "respiratory_rate", "hrv_night", "lowest_hr_night", "hr_night_avg", "skin_temp_deviation", "skin_temp", "spo2"],
  heart: ["resting_hr", "lowest_hr_night", "hr_avg", "hrv_rmssd", "hrv_sdnn", "hrv_night", "spo2", "recovery_score", "readiness_score", "body_battery"],
  activity: ["steps", "active_kcal", "strain", "workout_strain", "activity_score", "total_kcal"],
  calories: ["eaten_kcal", "total_kcal", "active_kcal", "basal_kcal", "target_kcal", "protein_g", "fat_g", "fiber_g"],
};
const PERIODS = [7, 30, 90, 365, 0];
const chartState = { group: "main", days: 30, chosen: {} };
const seriesCache = new Map();

// A period's series comes with the four weeks before it, for the usual median of a chosen day.
function seriesFor(metric, days) {
  const key = `${metric}:${days}`;
  if (!seriesCache.has(key)) {
    seriesCache.set(key, readJSON(`/api/series?metric=${encodeURIComponent(metric)}&days=${days ? days + 28 : 3650}`).catch(() => ({ rows: [] })));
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
  title.addEventListener("click", () => openDetail(card, chartState.chosen[card.metric] || null));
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
      const usual = usualBefore(rows, point.day, point.source);
      context.textContent = usual ? tr("charts.usualBefore", { value: format(usual.value), count: usual.days }) : "";
    }
    context.hidden = !context.textContent;
    draw(point ? point.t : null);
  };
  const draw = (selected) => Charts.timeChart(plot, { from: Date.parse(from), to: Date.parse(until), selected,
    label: tr("charts.chartLabel", { title: card.label }), yFormat: axisFormat(card),
    average: sum.days > 2 ? { value: sum.value, label: tr("charts.averageLine", { value: format(sum.value) }) } : null,
    series: [{ points, format, maxGap: 4 }], onPoint: (p) => show(p.day === chartState.chosen[card.metric] ? "" : p.day),
    onOpen: (p) => openDetail(card, p.day) });
  pick.addEventListener("change", () => show(pick.value));
  const more = el("button", "linkish chart-more", tr("charts.more"));
  more.type = "button";
  more.addEventListener("click", () => openDetail(card, chartState.chosen[card.metric] || null));
  node.append(value, detail, context, plot, dates, el("div", "chart-foot", label, more));
  node.dataset.pending = chartState.chosen[card.metric] || "";
  node.show = show;
  return node;
}

function groupExtras(group, cards, from, until, extra) {
  if (group === "main") {
    const pulse = pulseCard(cards), energy = energyCard(energyData);
    return [todayCard(todayModel(cards, energyData), morningNotes(insightData)), weekCard(storyData), journalCard(insightData),
      pulse || energy ? el("div", pulse && energy ? "hero two wide" : "hero wide", pulse, energy) : null, insightCard(insightData),
      monthsCard(storyData)];
  }
  if (group === "sleep") return [influenceCard(insightData)];
  if (group === "heart") { const pulse = pulseCard(cards); return [pulse ? el("div", "hero wide", pulse) : null]; }
  if (group === "activity") return [workoutsCard(extra)];
  if (group === "calories") {
    const energy = energyCard(energyData);
    return [energy ? el("div", "hero wide", energy) : null, energyDaysCard(energyData, from, until)];
  }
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
  const [extra, ...replies] = await Promise.all([group === "activity" ? workoutsFor(chartState.days) : null,
    ...keys.map((key) => seriesFor(key, chartState.days))]);
  if (drawing !== chartsDrawing) return; // a newer drawing started while the series were read
  const until = today;
  let from = chartState.days ? addDays(today, -(chartState.days - 1)) : null;
  if (!from) from = replies.flatMap((reply) => (reply.rows || []).map((row) => row.day)).filter(Boolean).sort()[0] || addDays(today, -29);
  const range = el("p", "range", `${fullDay(from)} — ${fullDay(until)}`);
  const grid = el("div", "charts", ...groupExtras(group, cards, from, until, extra).filter(Boolean),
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

// ——— «Agent»: setup, the model, the daily runs, storage and backup, the chat connector, privacy ———
let agentData = null, agentJSON = "", setupStep = 0;
const SETUP_STEPS = ["language", "devices", "profile", "storage", "model", "schedule", "app", "summary"];
const SETUP_DEVICES = ["apple_health", "oura", "whoop", "withings", "garmin"];
const RUN_TASKS = ["sync", "inbox", "labs", "medical", "followups", "overview", "backup"];

function agentCard(cls, title, ...parts) {
  return el("article", `card agent-card ${cls}`, el("h2", null, title), ...parts);
}

function actionButton(key, run, quiet = true) {
  const button = el("button", quiet ? "button quiet" : "button", tr(key));
  button.type = "button";
  button.addEventListener("click", run);
  return button;
}

function modelName(model) {
  const c = model && model.choice;
  if (!c) return tr("agentx.model.none");
  const kind = tr(`agentx.model.kinds.${c.kind}`);
  return c.name && c.name !== kind ? `${kind} · ${c.name}` : kind;
}

function runReason(task) {
  const d = task.detail || {};
  return tr(`agentx.runs.reasons.${task.reason}`, { count: d.count || d.read || d.sources || d.files || 0 });
}

function setupCard(a) {
  const s = a.setup, list = el("ol", "setup-steps");
  for (const [i, step] of SETUP_STEPS.entries()) {
    const how = s.done.includes(step) ? "done" : s.skipped.includes(step) ? "skipped" : "open";
    const item = el("li", `setup-step ${how}`, el("span", "setup-mark", how === "done" ? "✓" : how === "skipped" ? "–" : String(i + 1)),
      el("span", null, tr(`setup.steps.${step}.title`)), el("small", null, tr(`agentx.setup.${how}`)));
    item.addEventListener("click", () => openSetup(i));
    list.append(item);
  }
  const all = s.done.length + s.skipped.length === SETUP_STEPS.length;
  return agentCard("setup-card", tr("agentx.setup.title"), el("p", "card-detail", tr(all ? "agentx.setup.allDone" : "agentx.setup.lede")), list,
    el("div", "agent-actions", actionButton(all ? "agentx.setup.change" : "agentx.setup.start", () => openSetup(s.next ? SETUP_STEPS.indexOf(s.next) : 0), all),
      el("code", "agent-cmd", "python3 -m mealth setup")));
}

function modelCard(a) {
  const m = a.model, test = m.test, said = el("p", "agent-said");
  said.setAttribute("role", "status");
  const lines = [el("p", "agent-big", modelName(m))];
  if (m.choice && m.choice.demo) lines.push(el("p", "card-detail", tr("agentx.model.demo")));
  if (test) lines.push(el("p", `card-detail ${test.ok ? "ok-line" : "card-warn"}`, test.ok
    ? tr("agentx.model.testOk", { seconds: num(test.seconds || 0, 1), day: relDay(String(test.at).slice(0, 10)) })
    : tr("agentx.model.testFail", { reason: tr(`agentx.model.reasons.${test.reason}`) })));
  if (m.key_saved !== null && m.key_saved !== undefined) lines.push(el("p", "card-detail", tr(m.key_saved ? "agentx.model.keySaved" : "agentx.model.keyMissing")));
  if (!m.choice) lines.push(el("p", "card-detail", tr("agentx.model.without")));
  const test_ = actionButton("agentx.model.test", async () => {
    said.textContent = tr("agentx.model.testing");
    try {
      const reply = await postJSON("/api/model/test", {});
      said.textContent = reply.demo ? tr("agentx.demoNote") : reply.ok ? tr("agentx.model.testNow") : tr("agentx.model.testFail", { reason: tr(`agentx.model.reasons.${reply.reason}`) });
      loadConnect(true);
    } catch (_) { said.textContent = tr("agentx.notSaved"); }
  });
  test_.disabled = !m.choice;
  return agentCard("model-card", tr("agentx.model.title"), ...lines,
    el("div", "agent-actions", test_, actionButton("agentx.model.change", () => openSetup(SETUP_STEPS.indexOf("model")))), said);
}

function runsCard(a) {
  const d = a.daily, said = el("p", "agent-said");
  said.setAttribute("role", "status");
  const strip = el("div", "run-strip");
  for (const day of d.days) {
    const cell = el("span", `run-day ${day.state}`, el("small", null, dateText(day.day, { day: "numeric" })));
    cell.title = `${shortDay(day.day)}: ${tr(`agentx.runs.states.${day.state}`)}`;
    strip.append(cell);
  }
  const run = d.today || (d.recent || [])[0];
  const tasks = el("ul", "run-tasks");
  if (run) {
    for (const task of run.tasks) {
      tasks.append(el("li", `run-task ${task.state}`, el("span", "run-state", tr(`agentx.runs.states.${task.state}`)),
        el("b", null, tr(`agentx.runs.tasks.${task.task}`)), el("span", null, runReason(task))));
    }
  }
  const head = run ? tr(d.today ? "agentx.runs.today" : "agentx.runs.last", { day: relDay(run.day), time: fmtTime(run.started) }) : tr("agentx.runs.never");
  const next = d.next ? tr("agentx.runs.next", { day: relDay(zoneDay(d.next)), time: fmtTime(d.next) }) : tr("agentx.runs.noSchedule");
  return agentCard("runs-card", tr("agentx.runs.title"), el("p", "card-detail", tr("agentx.runs.lede")), el("p", "agent-big small", head), tasks,
    el("h3", "group-title", tr("agentx.runs.fortnight")), strip,
    el("div", "run-legend", ...["ok", "error", "none"].map((state) => el("span", `run-key ${state}`, tr(`agentx.runs.states.${state}`)))),
    el("p", "card-detail", next),
    el("div", "agent-actions", actionButton("agentx.runs.now", async () => {
      try { const reply = await postJSON("/api/daily/run", {}); said.textContent = reply.demo ? tr("agentx.demoNote") : reply.started ? tr("agentx.runs.started") : tr("agentx.runs.busy"); }
      catch (_) { said.textContent = tr("agentx.notSaved"); }
    }), el("code", "agent-cmd", "python3 -m mealth daily")), said);
}

function storageCard(a) {
  const b = a.backup, said = el("p", "agent-said");
  said.setAttribute("role", "status");
  const last = b.last ? tr("agentx.storage.last", { day: relDay(zoneDay(b.last.at)), time: fmtTime(b.last.at), count: b.last.files }) : tr("agentx.storage.noneYet");
  const toggle = actionButton(b.on ? "agentx.storage.turnOff" : "agentx.storage.turnOn", async () => {
    try { const reply = await postJSON("/api/setup", { step: "storage", values: { backup: !b.on } }); said.textContent = reply.demo ? tr("agentx.demoNote") : tr(b.on ? "agentx.storage.offNow" : "agentx.storage.onNow"); loadConnect(true); }
    catch (_) { said.textContent = tr("agentx.notSaved"); }
  });
  const now = actionButton("agentx.storage.now", async () => {
    try { const reply = await postJSON("/api/backup/run", {}); said.textContent = reply.demo ? tr("agentx.demoNote") : reply.started ? tr("agentx.storage.started") : tr("agentx.runs.busy"); }
    catch (_) { said.textContent = tr("agentx.notSaved"); }
  });
  now.disabled = !b.on;
  return agentCard("storage-card", tr("agentx.storage.title"),
    el("p", "card-detail", tr("agentx.storage.where")), el("code", "agent-path", a.storage.folder),
    el("p", "agent-big small", tr(b.on ? "agentx.storage.on" : "agentx.storage.off")),
    el("p", "card-detail", b.on ? last : tr("agentx.storage.offWhy")),
    el("p", "card-detail", tr("agentx.storage.how")),
    el("div", "agent-actions", toggle, now), el("p", "card-detail", tr("agentx.storage.restore")), el("code", "agent-cmd", "python3 -m mealth backup restore"), said);
}

function connectorCard(a) {
  const c = a.connector;
  return agentCard("connector-card", tr("agentx.connector.title"),
    el("p", "agent-big small", tr(c.claude_desktop ? "agentx.connector.added" : "agentx.connector.notAdded")),
    el("p", "card-detail", tr("agentx.connector.lede")),
    el("ul", "tool-list", ...c.tools.map((name) => el("li", null, el("code", null, name), " ", tr(`agentx.connector.tools.${name}`)))),
    el("details", "fold", el("summary", null, tr("agentx.connector.howTitle")), el("p", "card-detail", tr("agentx.connector.how")),
      copyRow("", JSON.stringify(c.snippet, null, 1)), copyRow(tr("agentx.connector.code"), "claude mcp add mealth -- python3 -m mealth mcp")),
    el("p", "card-detail", el("b", null, "ChatGPT. "), tr("agentx.connector.chatgpt")));
}

function privacyCard() {
  return agentCard("privacy-card", tr("agentx.privacy.title"), el("ul", "privacy-list", ...trList("agentx.privacy.lines").map((line) => el("li", null, line))));
}

function removeCard(a) {
  const said = el("p", "agent-said");
  said.setAttribute("role", "status");
  const sure = el("input");
  sure.type = "checkbox";
  const button = actionButton("agentx.remove.button", async () => {
    if (!sure.checked) { said.textContent = tr("agentx.remove.tick"); return; }
    try {
      const reply = await postJSON("/api/remove", { confirm: "REMOVE" });
      said.textContent = reply.demo ? tr("agentx.demoNote") : tr("agentx.remove.done", { count: reply.removed.length });
    } catch (_) { said.textContent = tr("agentx.notSaved"); }
  });
  button.classList.add("danger");
  return el("details", "fold card danger-zone", el("summary", null, tr("agentx.remove.title")),
    el("p", "card-detail", tr("agentx.remove.what")), el("label", "agent-check", sure, tr("agentx.remove.confirm")), el("div", "agent-actions", button), said);
}

function agentSections() {
  const a = agentData;
  if (!a) return [];
  return [el("div", "agent-grid", setupCard(a), modelCard(a), runsCard(a), storageCard(a), connectorCard(a), privacyCard())];
}

// The setup, one step at a time in a dialog: the same steps as `python3 -m mealth setup`. Every step can be skipped.
function openSetup(index) {
  setupStep = Math.max(0, Math.min(index, SETUP_STEPS.length - 1));
  const step = SETUP_STEPS[setupStep], a = agentData || {}, form = el("form", "setup-form"), said = el("p", "agent-said");
  said.setAttribute("role", "status");
  const values = {};
  const field = (label, input, hint) => el("label", "setup-field", el("span", null, label), input, hint ? el("small", null, hint) : null);
  const input = (type, value, name) => { const node = el("input"); Object.assign(node, { type, value: value || "", name }); return node; };
  if (step === "language") {
    const pick = el("select");
    for (const option of $("lang-pick").options) { const o = el("option", null, option.textContent); o.value = option.value; o.selected = option.value === lang; pick.append(o); }
    const name = input("text", (a.profile || {}).name || "", "name");
    form.append(field(tr("setup.page.language"), pick), field(tr("setup.page.name"), name, tr("setup.page.nameHint")));
    values.read = () => ({ language: pick.value, name: name.value });
  } else if (step === "devices") {
    const boxes = SETUP_DEVICES.map((key) => { const box = input("checkbox", key, "device"); box.value = key; return [key, box]; });
    form.append(el("p", "card-detail", tr("setup.page.devicesLede")), ...boxes.map(([key, box]) => el("label", "agent-check", box, tr(`setup.page.deviceNames.${key}`))));
    values.read = () => ({ devices: boxes.filter(([, box]) => box.checked).map(([key]) => key) });
  } else if (step === "profile") {
    const link = el("a", "corner-link", tr("setup.page.profileLink"), " →");
    link.href = "#medical";
    link.addEventListener("click", () => $("detail").close());
    form.append(el("p", "card-detail", tr("setup.page.profileLede")), link);
  } else if (step === "storage") {
    const box = input("checkbox", "", "backup");
    box.checked = Boolean(a.backup && a.backup.on);
    form.append(el("p", "card-detail", tr("setup.page.storageLede")), el("code", "agent-path", (a.storage || {}).folder || ""),
      el("label", "agent-check", box, tr("setup.page.backupAsk")), el("p", "card-detail", tr("setup.page.backupKey")));
    values.read = () => ({ backup: box.checked });
  } else if (step === "model") {
    const have = (a.model && a.model.available) || {}, chosen = (a.model && a.model.choice) || {};
    const radios = ["claude_code", "codex", "api", "ollama", "none"].map((kind) => {
      const radio = input("radio", "", "kind");
      radio.value = kind;
      radio.checked = (chosen.kind || "none") === kind;
      const note = kind === "claude_code" || kind === "codex" ? tr(have[kind] ? "setup.page.installed" : "setup.page.notInstalled")
        : kind === "ollama" ? (have.ollama && have.ollama.length ? have.ollama.join(", ") : tr("setup.page.noOllama")) : "";
      return [kind, radio, el("label", "agent-check radio", radio, el("span", null, el("b", null, tr(`agentx.model.kinds.${kind}`)), el("small", null, tr(`setup.page.kindHints.${kind}`)),
        note ? el("small", "setup-note", note) : null))];
    });
    const vendor = el("select");
    for (const v of ["anthropic", "openai"]) { const o = el("option", null, tr(`setup.page.vendors.${v}`)); o.value = v; o.selected = chosen.vendor === v; vendor.append(o); }
    const key = input("password", "", "key");
    key.autocomplete = "off";
    const name = input("text", chosen.name || "", "model");
    const apiBox = el("div", "setup-api", field(tr("setup.page.vendor"), vendor), field(tr("setup.page.key"), key, tr("setup.page.keyHint")));
    form.append(el("p", "card-detail", tr("setup.page.modelLede")), ...radios.map((r) => r[2]), apiBox, field(tr("setup.page.modelName"), name, tr("setup.page.modelNameHint")));
    const sync = () => { apiBox.hidden = !radios.find((r) => r[0] === "api")[1].checked; };
    radios.forEach((r) => r[1].addEventListener("change", sync));
    sync();
    values.read = () => {
      const kind = radios.find((r) => r[1].checked)[0];
      return { kind, vendor: kind === "api" ? vendor.value : undefined, key: kind === "api" && key.value ? key.value : undefined, name: name.value || undefined };
    };
  } else if (step === "schedule") {
    const schedule = (a.daily && a.daily.schedule) || { time: "07:30" };
    const time = input("time", schedule.time, "time"), agree = input("checkbox", "", "agree");
    form.append(el("p", "card-detail", tr("setup.page.scheduleLede")), field(tr("setup.page.time"), time),
      el("label", "agent-check", agree, tr("setup.page.installAsk")), el("p", "card-detail", tr("setup.page.installHow")),
      el("code", "agent-cmd", "python3 -m mealth services install"));
    values.read = () => ({ time: time.value, agreed: agree.checked });
  } else if (step === "app") {
    form.append(el("p", "card-detail", tr("setup.page.appLede")), el("code", "agent-cmd", "python3 -m mealth app build"));
  } else {
    form.append(el("p", "card-detail", tr("setup.page.summaryLede")),
      el("ul", "privacy-list", el("li", null, tr("setup.page.summaryModel", { model: modelName(a.model) })),
        el("li", null, tr((a.backup || {}).on ? "agentx.storage.on" : "agentx.storage.off")),
        el("li", null, tr("setup.page.summaryTime", { time: ((a.daily || {}).schedule || {}).time || "07:30" }))),
      el("ul", "privacy-list", ...trList("agentx.privacy.lines").map((line) => el("li", null, line))));
  }
  const send = async (how) => {
    try {
      const reply = await postJSON("/api/setup", { step, values: { ...(values.read ? values.read() : {}), how } });
      if (reply.demo) said.textContent = tr("agentx.demoNote");
      if (step === "language" && !reply.demo) { const picked = values.read().language; if (picked !== lang) await chooseLanguage(picked); }
      await loadConnect(true);
      if (setupStep < SETUP_STEPS.length - 1) openSetup(setupStep + 1); else $("detail").close();
    } catch (_) { said.textContent = tr("agentx.notSaved"); }
  };
  const back = actionButton("setup.page.back", () => openSetup(setupStep - 1));
  back.disabled = setupStep === 0;
  const skip = actionButton("setup.page.skip", () => send("skipped"));
  const next = actionButton(setupStep === SETUP_STEPS.length - 1 ? "setup.page.finish" : "setup.page.next", () => send("done"), false);
  const dots = el("div", "setup-dots", ...SETUP_STEPS.map((s, i) => el("span", i === setupStep ? "on" : null)));
  showDialog(tr("setup.page.title", { n: setupStep + 1, total: SETUP_STEPS.length, title: tr(`setup.steps.${step}.title`) }),
    dots, el("p", "lede", tr(`setup.steps.${step}.lede`)), form, el("div", "agent-actions setup-buttons", back, skip, next), said);
}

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
  const parts = [sectionHead(tr("agent.kicker"), title, lede, bar), ...agentSections()];
  parts.push(el("h2", "agent-sources-title", tr("agentx.sourcesTitle")));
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
  if (agentData) parts.push(removeCard(agentData));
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
  workoutsCache.clear();
  await loadData();
  route();
}

// ——— Loading and routing ———
async function loadData() {
  const [data, energy, insights, journal, story] = await Promise.all([readJSON("/api/summary"),
    readJSON("/api/energy").catch(() => null), readJSON("/api/insights").catch(() => null), readJSON("/api/journal").catch(() => null),
    readJSON("/api/story").catch(() => null)]);
  const text = JSON.stringify([data.cards, data.sources, data.today, data.food_field, data.profile, data.language, energy, insights, journal, story]);
  if (text === todayJSON) return false;
  if (todayJSON) { seriesCache.clear(); historyCache.clear(); workoutsCache.clear(); forgetFigure(); }
  storyData = story;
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

async function loadConnect(force) {
  const [text, agent] = await Promise.all([fetch("/api/connect").then((r) => r.text()), fetch("/api/agent").then((r) => r.text()).catch(() => "")]);
  if (!force && text === connectJSON && agent === agentJSON) return;
  connectJSON = text;
  agentJSON = agent;
  connectData = JSON.parse(text);
  agentData = agent ? JSON.parse(agent) : null;
  if (currentView === "agent") renderConnect();
}

async function loadRecords() {
  const text = await fetch("/api/records").then((r) => r.text()).catch(() => "");
  if (!text || text === recordsJSON) return;
  recordsJSON = text;
  recordsData = JSON.parse(text);
  if (currentView === "overview") renderOverview();
}

// «Medical record» reads /api/medical, «Overview» /api/overview; while the reader works the page asks again.
let medicalTimer = null;
async function loadMedical(force) {
  const text = await fetch("/api/medical").then((r) => r.text()).catch(() => "");
  if (!text) return;
  const data = JSON.parse(text);
  clearTimeout(medicalTimer);
  if (data.reader && data.reader.running) medicalTimer = setTimeout(() => loadMedical(true), 2500);
  if (text === medicalJSON && !force) return;
  medicalJSON = text;
  medicalData = data;
  if (currentView === "medical") renderMedical();
}

async function loadOverview() {
  const text = await fetch("/api/overview").then((r) => r.text()).catch(() => "");
  if (!text || text === overviewJSON) return;
  overviewJSON = text;
  overviewData = JSON.parse(text);
  if (currentView === "overview") renderOverview();
}

// «Labs» reads /api/labs; while the reader works in the background the page asks again every few seconds.
let labsTimer = null;
async function loadLabs(force) {
  const text = await fetch("/api/labs").then((r) => r.text()).catch(() => "");
  if (!text) return;
  const data = JSON.parse(text);
  clearTimeout(labsTimer);
  if (data.reader && data.reader.running) labsTimer = setTimeout(() => loadLabs(true), 2500);
  if (text === labsJSON && !force) return;
  labsJSON = text;
  labsData = data;
  if (currentView === "labs") renderLabs();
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
  else if (view === "labs") renderLabs();
  else if (view === "medical") renderMedical();
  else renderOverview();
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
  if (view === "overview") { loadRecords(); loadOverview(); }
  if (view === "medical") loadMedical();
  if (view === "labs") loadLabs();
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
