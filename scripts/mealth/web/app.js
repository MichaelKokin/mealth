// MEALTH page. Two views: «Сегодня» (four tiles for the day, the day journal with the food field, the live pulse, calories
// with their explanation, every metric)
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
    tileSleep: "Сон", tileLoad: "Нагрузка", tileSteps: "Шаги", tileFood: "Еда",
    sleepScore: (v) => `оценка сна ${whole(v)}`, sleepScoreWord: "оценка сна", ofNeed: (share) => `${whole(share)}% от нужного`,
    usual: "обычно", night: "ночью", of21: "из 21", steps: "шагов",
    zone: { green: "зелёная зона WHOOP", yellow: "жёлтая зона WHOOP", red: "красная зона WHOOP",
      optimal: "«оптимально» по шкале Oura", good: "«хорошо» по шкале Oura", fair: "«удовлетворительно» по шкале Oura",
      attention: "«стоит обратить внимание» по шкале Oura" },
    lineZone: { green: "Восстановление высокое по шкале WHOOP.", yellow: "Восстановление среднее по шкале WHOOP.",
      red: "Восстановление низкое по шкале WHOOP.", optimal: "Готовность — «оптимально» по шкале Oura.",
      good: "Готовность — «хорошо» по шкале Oura.", fair: "Готовность — «удовлетворительно» по шкале Oura.",
      attention: "Готовность — «стоит обратить внимание» по шкале Oura." },
    byVendor: (vendor) => `оценка ${vendor}`,
    lineScore: (name, value, vendor) => `${name} ${value} по ${vendor}.`,
    lineStrain: (v, usual) => `Нагрузка пока ${v}` + (usual ? ` при обычных ${usual}.` : "."),
    activeKcal: "ккал активности", lineActive: (v, usual) => `Активных калорий пока ${kcal(v)}` + (usual ? ` при обычных ${kcal(usual)}.` : "."),
    tileNote: (target) => "Полоса — твоя обычная середина за 4 недели, точка — сегодня" + (target ? ", штрих — ориентир по еде." : "."),
    eatenOf: (target, why) => `из ${kcal(target)}${why ? " " + why : ""}`, eatenOnly: "ккал съедено", byFormula: "расхода",
    noFoodToday: "сегодня ещё нет итога",
    journalTitle: "Журнал дня",
    journalSource: (title) => "твои отметки · одно нажатие · " + (title ? `идут в «${title}»` : "сравнение появится с утренней оценкой WHOOP, Oura или Garmin"),
    journalDay: "День", journalYesterday: "Вчера", journalToday: "Сегодня",
    journalAsk: (isToday, day) => (isToday ? "Что было сегодня?" : `Что было вчера, ${day}?`),
    habits: { alcohol: "Алкоголь", late_meal: "Ужин после 21:00", late_caffeine: "Кофе после 14:00", screen_in_bed: "Экран в кровати",
      nap: "Дневной сон", sauna: "Сауна или баня", stress: "Сильный стресс", ill: "Болею" },
    noneOfThese: "Ничего из этого",
    journalStatus: (recent) => (recent ? `Отмечено ${plural(recent, "день", "дня", "дней")} из последних 30.` : "Пока ни одного отмеченного дня.") +
      ` Неотмеченный день не считается: если ничего из этого не было, нажми «Ничего из этого». Сравнение появится, когда наберётся хотя бы ${NEED_DAYS} дней с привычкой и ${NEED_DAYS} без неё.`,
    notSaved: "Не сохранилось: страница не достучалась до MEALTH на этом Маке. Попробуй ещё раз.",
    foodHead: (day) => `Еда за ${day}`,
    foodNow: (eaten, final) => `Записано ${kcal(eaten)}${final ? "." : " — день не закончен."}`,
    foodNone: "Итога за этот день пока нет.",
    foodPlaceholder: "1900 или ДНЕВНИК", foodLabel: "Калории за день или строка ДНЕВНИК из чата", foodSave: "Сохранить",
    foodHelp: "Число — калории за выбранный день. Строку из чата «ДНЕВНИК 05.12.2026: съедено …, ориентир …, белок …» можно вставить целиком: день она называет сама, строк может быть несколько. Для дня засчитывается последняя запись.",
    foodSaved: (list) => "Сохранено: " + list.map((d) => `${dayMonth(d.day)} — ${kcal(d.kcal)}${d.target != null ? `, ориентир ${kcal(d.target)}` : ""}${d.final ? "" : " (день не закончен)"}`).join("; ") + ".",
    foodError: { empty: "Поле пустое.", unknown: "Не понял: нужно число калорий или строка «ДНЕВНИК ДД.ММ.ГГГГ: съедено N ккал, …».",
      no_kcal: "В строке ДНЕВНИК нет «съедено N ккал».", date: "В строке ДНЕВНИК неверная дата.",
      window: "Еду можно записать за последние 14 дней, не на будущее.",
      limit: "Не похоже на итог дня: до 15 000 ккал, белка и жиров до 1000 г, клетчатки до 500 г." },
    lineSleep: (v, gap) => `Сон ${hoursText(v)}` + (gap == null ? "." : Math.abs(gap) < 20 ? " — как обычно." : ` — на ${gapText(Math.abs(gap))} ${gap > 0 ? "больше" : "меньше"} обычного.`),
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
    tileSleep: "Sleep", tileLoad: "Strain", tileSteps: "Steps", tileFood: "Food",
    sleepScore: (v) => `sleep score ${whole(v)}`, sleepScoreWord: "sleep score", ofNeed: (share) => `${whole(share)}% of need`,
    usual: "usually", night: "last night", of21: "of 21", steps: "steps",
    zone: { green: "WHOOP green zone", yellow: "WHOOP yellow zone", red: "WHOOP red zone",
      optimal: "“optimal” on the Oura scale", good: "“good” on the Oura scale", fair: "“fair” on the Oura scale",
      attention: "“pay attention” on the Oura scale" },
    lineZone: { green: "Recovery is high on the WHOOP scale.", yellow: "Recovery is medium on the WHOOP scale.",
      red: "Recovery is low on the WHOOP scale.", optimal: "Readiness is “optimal” on the Oura scale.",
      good: "Readiness is “good” on the Oura scale.", fair: "Readiness is “fair” on the Oura scale.",
      attention: "Readiness is “pay attention” on the Oura scale." },
    byVendor: (vendor) => `${vendor} score`,
    lineScore: (name, value, vendor) => `${name} ${value} by ${vendor}.`,
    lineStrain: (v, usual) => `Strain so far ${v}` + (usual ? `, usually ${usual}.` : "."),
    activeKcal: "active kcal", lineActive: (v, usual) => `${kcal(v)} active so far` + (usual ? `, usually ${kcal(usual)}.` : "."),
    tileNote: (target) => "The band is your usual middle over 4 weeks, the dot is today" + (target ? ", the tick is the food target." : "."),
    eatenOf: (target, why) => `of ${kcal(target)}${why ? " " + why : ""}`, eatenOnly: "kcal eaten", byFormula: "spent",
    noFoodToday: "no total for today yet",
    journalTitle: "Day journal",
    journalSource: (title) => "your marks · one tap each · " + (title ? `they go into “${title}”` : "the comparison appears with a WHOOP, Oura or Garmin morning score"),
    journalDay: "Day", journalYesterday: "Yesterday", journalToday: "Today",
    journalAsk: (isToday, day) => (isToday ? "What happened today?" : `What happened yesterday, ${day}?`),
    habits: { alcohol: "Alcohol", late_meal: "Dinner after 21:00", late_caffeine: "Coffee after 14:00", screen_in_bed: "Screen in bed",
      nap: "Daytime nap", sauna: "Sauna", stress: "High stress", ill: "Feeling ill" },
    noneOfThese: "None of these",
    journalStatus: (recent) => (recent ? `${plural(recent, "day", "days")} of the last 30 marked.` : "No day marked yet.") +
      ` An unmarked day does not count: if none of these happened, tap “None of these”. The comparison appears once there are at least ${NEED_DAYS} days with a habit and ${NEED_DAYS} without it.`,
    notSaved: "Not saved: the page could not reach MEALTH on this Mac. Try again.",
    foodHead: (day) => `Food on ${day}`,
    foodNow: (eaten, final) => `Recorded ${kcal(eaten)}${final ? "." : " — the day is not over."}`,
    foodNone: "No total for this day yet.",
    foodPlaceholder: "1900 or a DIARY line", foodLabel: "The day's calories or a DIARY line from a chat", foodSave: "Save",
    foodHelp: "A number is the chosen day's calories. A chat line «DIARY 05.12.2026: eaten …, target …, protein …» can be pasted whole (the Russian «ДНЕВНИК» works too): it names its own day, and there may be several. The latest entry for a day counts.",
    foodSaved: (list) => "Saved: " + list.map((d) => `${dayMonth(d.day)} — ${kcal(d.kcal)}${d.target != null ? `, target ${kcal(d.target)}` : ""}${d.final ? "" : " (day not over)"}`).join("; ") + ".",
    foodError: { empty: "The field is empty.", unknown: "Not understood: type the day's calories or paste a line «DIARY DD.MM.YYYY: eaten N kcal, …».",
      no_kcal: "The DIARY line has no «eaten N kcal».", date: "The DIARY line has an invalid date.",
      window: "Food can be written for the last 14 days, not for the future.",
      limit: "That does not look like a day's total: up to 15,000 kcal, 1,000 g of protein or fat, 500 g of fiber." },
    lineSleep: (v, gap) => `Sleep ${hoursText(v)}` + (gap == null ? "." : Math.abs(gap) < 20 ? ", as usual." : `, ${gapText(Math.abs(gap))} ${gap > 0 ? "more" : "less"} than usual.`),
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
function dayMonth(day) {
  return new Intl.DateTimeFormat(locale(), { day: "numeric", month: "long", timeZone: "UTC" }).format(Date.parse(day));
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
  if (card.metric === "sleep_minutes" || card.metric === "sleep_need") return [hoursText(value), ""];
  if (card.unit === "clock") return [clock(value), ""];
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
  // A bedtime belongs to the morning it ends on, but its clock time is the evening before: name the time's own date.
  const at = row.time ? new Date(row.time).toLocaleDateString("en-CA", { timeZone: zone }) : row.day;
  const when = relDay(at === row.day ? row.day : at) + (row.time ? ", " + fmtTime(row.time) : "");
  const line = el("p", "prov", el("b", null, row.source), ` · ${when}`);
  if (row.via && row.via !== row.source) line.append(` · ${t().via} ${row.via}`);
  return line;
}

// ——— «Сегодня»: four tiles ———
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

function todayModel(cards, energy) {
  const T = t(), tiles = [], lines = [];
  const ready = ["recovery_score", "readiness_score", "body_battery"].map((key) => cards[key]).find((card) => fresh(card));
  if (ready) {
    const scale = SCALES[ready.metric], hit = scale.bands && scale.bands.find(([from]) => ready.value >= from);
    const band = hit ? hit[1] : null, value = whole(ready.value) + (ready.unit === "%" ? "%" : "");
    tiles.push({ name: ready.label, value, detail: band ? T.zone[band] : T.byVendor(scale.vendor), row: ready,
      now: ready.value, max: 100, usual: usualRange(ready, ready.day), old: stale(ready) });
    if (!stale(ready)) lines.push(band ? T.lineZone[band] : T.lineScore(ready.label, value, scale.vendor));
  }

  const minutes = cards.sleep_minutes, score = cards.sleep_score, need = cards.sleep_need;
  if (fresh(minutes)) {
    const range = usualRange(minutes, minutes.day);
    const detail = need && need.day === minutes.day && need.value > 0 ? T.ofNeed(minutes.value / need.value * 100)
      : score && score.day === minutes.day ? T.sleepScore(score.value) : range ? `${T.usual} ${hoursText(range.mid)}` : T.night;
    tiles.push({ name: T.tileSleep, value: hoursText(minutes.value), detail, row: minutes, now: minutes.value, usual: range,
      max: Math.max(600, Math.ceil(Math.max(minutes.value, range ? range.high : 0) * 1.1 / 60) * 60), old: stale(minutes) });
    lines.push(T.lineSleep(minutes.value, range ? minutes.value - range.mid : null));
  } else if (fresh(score)) {
    tiles.push({ name: T.tileSleep, value: whole(score.value), detail: T.sleepScoreWord, row: score, now: score.value, max: 100,
      usual: usualRange(score, score.day), old: stale(score) });
  }

  // Load: WHOOP strain on its own 0–21 scale; without WHOOP, the steps every phone and watch count, then active calories.
  const strain = cards.strain, steps = cards.steps;
  if (fresh(strain)) {
    const range = usualRange(strain, strain.day);
    tiles.push({ name: T.tileLoad, value: num(strain.value, 1), detail: range ? `${T.usual} ${num(range.mid, 1)}` : T.of21, row: strain,
      now: strain.value, max: 21, usual: range, old: stale(strain), partial: strain.day === today });
    if (strain.day === today) lines.push(T.lineStrain(num(strain.value, 1), range ? num(range.mid, 1) : null));
  } else if (fresh(steps)) {
    const range = usualRange(steps, steps.day);
    tiles.push({ name: T.tileSteps, value: whole(steps.value), detail: range ? `${T.usual} ${whole(range.mid)}` : T.steps, row: steps,
      now: steps.value, max: Math.max(10000, steps.value, range ? range.high : 0) * 1.15, usual: range, old: stale(steps),
      partial: steps.day === today });
    if (steps.day === today) lines.push(T.lineSteps(steps.value, range ? range.mid : null));
  } else if (fresh(cards.active_kcal)) {
    const active = cards.active_kcal, range = usualRange(active, active.day);
    tiles.push({ name: active.label, value: whole(active.value), detail: range ? `${T.usual} ${kcal(range.mid)}` : T.activeKcal, row: active,
      now: active.value, max: Math.max(800, active.value, range ? range.high : 0) * 1.15, usual: range, old: stale(active),
      partial: active.day === today });
    if (active.day === today) lines.push(T.lineActive(active.value, range ? range.mid : null));
  }

  const eaten = cards.eaten_kcal;
  if (fresh(eaten, 7)) {
    const target = fresh(cards.target_kcal, 7) ? { value: cards.target_kcal.value, why: "" }
      : energy && energy.formula && energy.formula.ready ? { value: energy.formula.kcal, why: T.byFormula } : null;
    if (eaten.day === today) {
      tiles.push({ name: T.tileFood, value: whole(eaten.value), row: eaten, partial: eaten.note !== "final",
        detail: target ? T.eatenOf(target.value, target.why) : T.eatenOnly, now: eaten.value, target: target ? target.value : null,
        max: Math.max(target ? target.value : 0, eaten.value) * 1.15 || 1, over: Boolean(target) && eaten.value > target.value });
      if (target) lines.push(target.why ? T.lineFoodSpent(eaten.value, target.value) : T.lineFood(eaten.value, target.value));
    } else {
      tiles.push({ name: T.tileFood, value: "—", detail: T.noFoodToday, row: eaten, last: true, now: null, max: 1 });
    }
  }
  return { tiles, line: lines.join(" ") };
}

const percent = (value, max) => `${(Math.max(0, Math.min(value / max, 1)) * 100).toFixed(1)}%`;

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
  if (item.now != null) {
    const dot = el("span", item.over ? "today-dot over" : item.old ? "today-dot old" : "today-dot");
    dot.style.left = percent(item.now, item.max);
    line.append(dot);
  }
  return line;
}

function tile(item) {
  const row = item.row;
  const meta = el("span", "today-meta", row.source + " · " + (item.last ? shortDay(row.day) : relDay(row.day)) + (item.partial ? ` · ${t().partial}` : ""));
  const node = el("button", "today-tile", el("span", "today-name", item.name), el("strong", "today-value", item.value),
    el("span", "today-detail", item.detail), rangeLine(item), meta);
  node.type = "button";
  node.setAttribute("aria-label", `${item.name}: ${item.value}, ${item.detail}. ${meta.textContent}`);
  node.addEventListener("click", () => openDetail(row));
  return node;
}

// `notes`: «Из твоих данных», what this morning had and how such mornings went before (morningNotes, below).
function todayCard(model, notes = []) {
  if (!model.tiles.length) return null;
  const node = el("article", "card today-card", el("div", "card-head", el("h2", null, t().todayCard), el("p", "card-source", longDay(today))));
  node.append(el("div", "today-tiles", ...model.tiles.map(tile)));
  if (model.line) node.append(el("p", "today-line", model.line));
  if (notes.length) node.append(el("div", "today-facts", el("span", "today-name", INS[lang].facts),
    el("ul", "insight-list", ...notes.map((line) => el("li", null, line)))));
  node.append(el("p", "insight-note", t().tileNote(model.tiles.some((item) => item.target))));
  return node;
}

// ——— «Журнал дня» and the food field. A tap goes to /api/journal (journal.py) and from there into «С чем связано …».
// A day is kept once anything is marked, «Ничего из этого» included; an empty day is unknown, not «no habit». The food
// field writes the same rows as `food add` (POST /api/food): the chosen day's calories, or diary lines from a chat.
const NEED_DAYS = 10;
let journalData = null, journalDay = null, focusKey = null, foodDraft = "", foodStatus = null;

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

async function postJSON(path, body) {
  const response = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const reply = await response.json().catch(() => ({}));
  if (!response.ok) throw Object.assign(new Error(`${path} ${response.status}`), { reason: reply.reason });
  return reply;
}
const readJSON = (path) => fetch(path).then((r) => { if (!r.ok) throw new Error(path); return r.json(); });

// After a tap only the journal and the readouts that use it are read again; the page is then drawn in place.
async function journalSaved() {
  const [journal, insights] = await Promise.allSettled([readJSON("/api/journal"), readJSON("/api/insights")]);
  if (journal.status === "fulfilled") journalData = journal.value;
  if (insights.status === "fulfilled") insightData = insights.value;
  renderToday();
}

function journalCard(insights) {
  const T = t(), journal = journalData;
  if (!journal || !journal.today) return null;
  if (journalDay !== journal.today && journalDay !== addDays(journal.today, -1)) journalDay = defaultDay(journal.today, hourNow());
  const model = journalModel(journal, journalDay);
  const switcher = el("div", "journal-days");
  switcher.setAttribute("role", "group");
  switcher.setAttribute("aria-label", T.journalDay);
  for (const [key, name] of [[model.yesterday, T.journalYesterday], [model.today, T.journalToday]]) {
    const button = el("button", null, name);
    button.type = "button";
    button.dataset.focus = `day:${key === model.today ? "today" : "yesterday"}`;
    button.setAttribute("aria-pressed", String(key === model.day));
    button.addEventListener("click", () => { journalDay = key; foodStatus = null; focusKey = button.dataset.focus; renderToday(); });
    switcher.append(button);
  }
  const title = insights && insights.available ? INS[lang].influence[insights.score.metric] : null;
  const node = el("article", "card journal-card", el("div", "journal-head", el("h2", null, T.journalTitle), switcher),
    el("p", "card-source", T.journalSource(title)),
    el("p", "journal-ask", T.journalAsk(model.day === model.today, dayMonth(model.day))));
  const chips = el("div", "journal-chips");
  const status = el("p", "insight-note", T.journalStatus(model.recent));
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
        status.textContent = T.notSaved;
        button.focus();
      }
    });
    return button;
  };
  for (const habit of model.habits) chips.append(chip(T.habits[habit.key] || habit.key, habit.on, { habit: habit.key, value: !habit.on }, `habit:${habit.key}`));
  chips.append(chip(T.noneOfThese, model.none, { none: !model.none }, "none"));
  node.append(chips, status);
  if (summaryData && summaryData.food_field) node.append(foodPart(model));
  return node;
}

function foodPart(model) {
  const T = t(), known = energyData && energyData.days && energyData.days[model.day];
  const input = el("input", "journal-food-input");
  Object.assign(input, { type: "text", name: "food", autocomplete: "off", spellcheck: false, placeholder: T.foodPlaceholder, value: foodDraft });
  input.setAttribute("enterkeyhint", "done");
  input.setAttribute("aria-label", T.foodLabel);
  input.dataset.focus = "food";
  input.addEventListener("input", () => { foodDraft = input.value; });
  const save = el("button", "journal-food-save", T.foodSave);
  save.type = "submit";
  const status = el("p", foodStatus && foodStatus.error ? "insight-note flag" : "insight-note", foodStatus ? foodStatus.text : T.foodHelp);
  status.setAttribute("role", "status");
  const form = el("form", "journal-food-form", input, save);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!input.value.trim()) return;
    input.disabled = save.disabled = true;
    try {
      const reply = await postJSON("/api/food", { text: input.value, day: model.day });
      foodDraft = "";
      foodStatus = { text: T.foodSaved(reply.saved || []) };
      focusKey = "food";
      todayJSON = "";
      await loadToday();
    } catch (error) {
      input.disabled = save.disabled = false;
      foodStatus = { text: T.foodError[error.reason] || T.notSaved, error: true };
      status.textContent = foodStatus.text;
      status.className = "insight-note flag";
      input.focus();
    }
  });
  return el("section", "journal-food", el("span", "today-name", T.foodHead(dayMonth(model.day))),
    el("p", "journal-food-now", known && known.eaten != null ? T.foodNow(known.eaten, known.food_final) : T.foodNone), form, status);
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
let summaryData = null, energyData = null, insightData = null, todayJSON = "";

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
    const tiles = todayCard(todayModel(cards, energyData), morningNotes(insightData));
    if (tiles) parts.push(tiles);
    const journal = journalCard(insightData);
    if (journal) parts.push(journal);
    const pulse = pulseCard(cards), energy = energyCard(energyData);
    if (pulse || energy) parts.push(el("div", pulse && energy ? "hero two" : "hero", pulse, energy));
    const insight = insightCard(insightData), influence = influenceCard(insightData);
    if (insight) parts.push(insight);
    if (influence) parts.push(influence);
    for (const group of data.groups) {
      const list = data.cards.filter((c) => c.group === group.key).map(metricCard).filter(Boolean);
      if (list.length) parts.push(el("section", "group", el("h2", null, group.label), el("div", "metrics", ...list)));
    }
  }
  // A redraw (a tap, a save, the minute refresh) keeps the focus where it was: the same chip or the food field.
  const active = document.activeElement;
  const keep = focusKey || (active && view.contains(active) && active.dataset.focus) || null;
  focusKey = null;
  view.replaceChildren(...parts);
  const target = keep && view.querySelector(`[data-focus="${keep}"]`);
  if (target) {
    target.focus({ preventScroll: true });
    if (target.tagName === "INPUT") target.setSelectionRange(target.value.length, target.value.length);
  }
  $("sources").replaceChildren(...data.sources.map((s) => el("li", null, el("b", null, s.source),
    ` · ${s.via} · ${whole(s.rows)} ${T.rows} · ${T.last} ${shortDay(s.last_day)} · ${T.fetched} ${shortDay(s.fetched_at.slice(0, 10))}`)));
  updatePulse();
}

// ——— «Заряд», «Что сегодня отличается», «С чем связано …». The numbers come from /api/insights (insights.py); here
// they only become sentences and pictures. Every line names its source and dates, calculations say they are ours,
// and nothing claims a cause.
const clock = (hours) => {
  const total = Math.round(hours * 60) % (24 * 60);
  return `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
};
const span = (minutes) => {
  const total = Math.round(Math.abs(minutes)), h = Math.floor(total / 60), m = total % 60;
  if (lang === "en") return h ? `${h} h${m ? ` ${m} min` : ""}` : `${m} min`;
  return h ? `${h} ч${m ? ` ${String(m).padStart(2, "0")} мин` : ""}` : `${m} мин`;
};
const fixed = (value, digits) => num(Math.abs(value), digits);
const signed = (value, digits) => (value > 0 ? "+" : value < 0 ? "−" : "") + fixed(value, digits);
const yearDay = (day) => new Intl.DateTimeFormat(locale(), { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }).format(Date.parse(day));
// «из 21 дня», «из 28 дней»: after «из» a number ending in one takes the singular.
const fromOf = (count, one, many) => (count % 10 === 1 && count % 100 !== 11 ? one : many);
const NIGHTLY = new Set(["bedtime", "respiratory_rate", "temp", "sleep_gap", "sleep"]);

const INS = {
  ru: {
    charge: "Заряд", why: "Что сегодня отличается", morning: "утром",
    influence: { recovery_score: "С чем связано восстановление", readiness_score: "С чем связана готовность", body_battery: "С чем связан Body Battery" },
    score: { recovery_score: "восстановление", readiness_score: "готовность", body_battery: "Body Battery" },
    Score: { recovery_score: "Восстановление", readiness_score: "Готовность", body_battery: "Body Battery" },
    band: { green: "зелёная зона", yellow: "жёлтая зона", red: "красная зона", optimal: "«оптимально»", good: "«хорошо»", fair: "«удовлетворительно»", attention: "«стоит обратить внимание»" },
    load: { strain: "нагрузка", kcal: "активные калории" }, Load: { strain: "Нагрузка", kcal: "Активные калории" },
    loadAcc: { strain: "нагрузку", kcal: "активные калории" },
    outOf: (count, of, nights) => `в ${count} из ${of} ${nights ? fromOf(of, "ночи", "ночей") : fromOf(of, "дня", "дней")}`,
    chargeSource: (score, load, source) => `${score} и ${load} — ${source} · сравнение — расчёт MEALTH`,
    chargeWait: (vendor) => `Заряд появится, когда ${vendor} оценит сегодняшнее утро.`,
    chargeMorning: (value, name, vendor, band) => `Утром ${value} — ${name} ${vendor}${band ? `, ${band}` : ""}.`,
    chargeFew: "Для сравнения нужно хотя бы 10 завершённых дней за последние 90.",
    chargeNoLoad: (vendor, what) => `За сегодня ${vendor} пока не прислал ${what}.`,
    among: (days, matched) => `${days} ${fromOf(days, "дня", "дней")}${matched ? " той же зоны" : ""}`,
    chargeNow: (Load, now, passed, days, among, since, until) => `${Load} пока ${now} — ${passed === 0 ? `меньше итога любого из ${among}`
      : passed === days ? `больше итога всех ${among}` : `уже больше итога ${passed} из ${among}`} (с ${since} по ${until}).`,
    chargeTypical: (matched, range, mid, why) => `${matched ? "В дни той же зоны" : "Обычно"} итог дня ${range}, в середине ${mid}${why ? ` (${why})` : ""}.`,
    noMatch: "дней той же зоны меньше 10, поэтому сравнение со всеми днями",
    noBands: (vendor) => `у ${vendor} нет проверенных зон, поэтому сравнение со всеми днями`,
    scale: (unit, max) => (unit === "strain" ? `нагрузка из ${max}` : `шкала до ${kcal(max)}`) + " · полоса — обычный итог · точка — сейчас",
    whySource: (source) => `${source} · сравнение с твоими прошлыми 28 днями`,
    whyNeed: (need, days, vendor) => `Для сравнения нужно хотя бы ${need} прошлых дней с оценкой ${vendor}, сейчас ${days}.`,
    whyWait: (vendor) => `Появится, когда ${vendor} оценит сегодняшнее утро.`,
    whyHead: (Score, value, usual, side, out, median, since, until) => `${Score} ${value} — ${usual ? "как обычно"
      : `${side === "lower" ? "ниже" : "выше"}, чем ${out}`} (медиана ${median} с ${since} по ${until}).`,
    noCompared: "Сравнить не с чем: за эти дни нет замеров сна, пульса и HRV.",
    moreUnusual: (n) => `Всего необычных показателей ${n}, здесь самые заметные.`,
    usual: (rest, list) => `${rest ? "Остальное" : "Всё"} в обычных пределах: ${list}.`,
    whyNote: "Необычное — то, что за пределами хотя бы ¾ этих дней. Сравнение с твоими же днями, а не медицинская оценка.",
    names: (inputs) => ({ hrv: "HRV", resting: inputs.resting === "lowest_hr_night" ? "минимальный пульс ночью" : "пульс покоя",
      sleep_gap: "сон относительно нужного", sleep: "сон", load_before: inputs.load === "strain" ? "нагрузка накануне" : "активные калории накануне",
      bedtime: "отбой", respiratory_rate: "дыхание во сне", temp: inputs.temp === "skin_temp_deviation" ? "отклонение температуры" : "температура кожи",
      late_workout: "поздняя тренировка" }),
    factor(f, inputs, vendor) {
      const out = this.outOf(f.count, f.of, NIGHTLY.has(f.key)), tail = `, чем ${out}.`, up = f.side === "lower" ? "ниже" : "выше";
      const more = f.side === "lower" ? "меньше" : "больше";
      if (f.key === "late_workout") {
        const late = f.of - f.count;
        return `Накануне тренировка закончилась в ${clock(f.value)}; в 20:00 или позже — ${late ? `${this.outOf(late, f.of)} до этого` : `ни разу за ${plural(f.of, "день", "дня", "дней")} до этого`}.`;
      }
      if (f.key === "sleep_gap") {
        const head = `Сон ${span(f.sleep)} при нужных по ${vendor} ${span(f.need)}: `;
        if (!Math.round(f.value)) return `${head}ровно по потребности — ${more} обычного запаса, чем ${this.outOf(f.count, f.of, true)}.`;
        const bigger = f.value < 0 ? f.side === "lower" : f.side === "higher";
        return `${head}${f.value < 0 ? "недобор" : "сверх нужного"} ${span(f.value)} — ${bigger ? "больше" : "меньше"}${tail}`;
      }
      return {
        sleep: () => `Сон ${span(f.value)} — ${more}${tail}`,
        hrv: () => `HRV ${whole(f.value)} мс — ${up}${tail}`,
        resting: () => `${inputs.resting === "lowest_hr_night" ? "Минимальный пульс ночью" : "Пульс покоя"} ${whole(f.value)} уд/мин — ${up}${tail}`,
        load_before: () => inputs.load === "strain" ? `Нагрузка накануне ${num(f.value, 1)} — ${up}${tail}` : `Активные калории накануне ${kcal(f.value)} — ${more}${tail}`,
        bedtime: () => `Отбой в ${clock(f.value)} — ${f.side === "lower" ? "раньше" : "позже"}${tail}`,
        respiratory_rate: () => `Дыхание во сне ${num(f.value, 1)} в минуту — ${f.side === "lower" ? "реже" : "чаще"}${tail}`,
        temp: () => inputs.temp === "skin_temp_deviation" ? `Отклонение температуры ${signed(f.value, 2)} °C — ${up}${tail}` : `Температура кожи ${num(f.value, 1)} °C — ${up}${tail}`,
      }[f.key]();
    },
    rule(f, inputs, vendor) {
      const r = f.rule;
      return {
        short_sleep: () => r.basis === "need" ? `Недосып по ${vendor} хотя бы ${span(r.minutes)}` : `Сон на ${span(r.minutes)} короче обычного${r.usual ? ` (медиана ${span(r.usual)})` : ""}`,
        late_workout: () => `Тренировка накануне (нагрузка ${vendor} от 8) закончилась в ${clock(r.hour)} или позже`,
        heavy_day: () => inputs.load === "strain" ? `Тяжёлый день накануне: ${r.load == null ? "нагрузка в верхней четверти" : `нагрузка ${num(r.load, 1)} или больше (верхняя четверть)`}`
          : `Активный день накануне: ${r.load == null ? "верхняя четверть" : `от ${kcal(r.load)} активных (верхняя четверть)`}`,
        late_bed: () => r.usual == null ? "Отбой на час позже обычного" : `Отбой в ${clock(r.usual + r.hours)} или позже — на час позже обычного ${clock(r.usual)}`,
        ate_over: () => r.basis === "target" ? "Накануне съел больше ориентира (дневник питания)" : "Накануне съел больше, чем потратил по расчёту MEALTH (дневник питания)",
        habit: () => `Накануне: ${(TEXT.ru.habits[r.habit] || r.habit).toLowerCase()} (журнал)`,
      }[f.key]();
    },
    // «Из твоих данных» on «Сегодня»: what this morning had, as a fact about the person's own days, never advice.
    facts: "Из твоих данных",
    poss: { recovery_score: "твоё восстановление", readiness_score: "твоя готовность", body_battery: "твой Body Battery" },
    morning(f, inputs, vendor) {
      const r = f.rule;
      return {
        short_sleep: () => r.basis === "need" ? `Ночью сон короче нужного по ${vendor} на ${span(r.minutes)} или больше` : `Ночью сон на ${span(r.minutes)} или больше короче обычного`,
        late_workout: () => `Вчера тренировка закончилась в ${clock(r.hour)} или позже`,
        heavy_day: () => inputs.load === "strain" ? "Вчера был тяжёлый день по нагрузке" : "Вчера был активный день",
        late_bed: () => `Отбой был на ${span(r.hours * 60)} или больше позже обычного`,
        ate_over: () => r.basis === "target" ? "Вчера съедено больше ориентира" : "Вчера съедено больше, чем потрачено по расчёту MEALTH",
        habit: () => `Вчера: ${(TEXT.ru.habits[r.habit] || r.habit).toLowerCase()}`,
      }[f.key]();
    },
    note: (head, poss, value, pp, side, a, b) => `${head} — после таких дней ${poss} в среднем на ${value}\u00a0${pp} ${side === "lower" ? "ниже" : "выше"} (${a} против ${b}).`,
    journalNone: "Привычки из «Журнала дня» появятся здесь, когда ты начнёшь их отмечать.",
    few: (a, b) => `Мало данных: ${a} с этим и ${b} без, нужно хотя бы по 10.`,
    pp: (percent) => (percent ? "п.\u00a0п." : "балла"),
    noSpread: "внутри групп нет разброса",
    range: (low, high, unclear) => `интервал от ${low} до ${high}${unclear ? " включает ноль" : ""}`,
    unclear: "Разницы не видно",
    diff: (value, pp, side) => `В среднем на ${value}\u00a0${pp} ${side === "lower" ? "ниже" : "выше"}`,
    row: (head, a, b, range, da, db) => `${head}: ${a} против ${b} (${range}). Дней с этим ${da}, без — ${db}.`,
    influenceSource: (source, food, period) => `расчёт MEALTH · ${source}${food ? " и дневник питания" : ""}${period ? ` · ${period}` : ""}`,
    period: (since, until, days) => `${yearDay(since)} — ${yearDay(until)}, ${plural(days, "день", "дня", "дней")} с оценкой`,
    noMornings: (vendor) => `Пока нет утр с оценкой ${vendor}.`,
    axis: "ниже ← 0 → выше",
    influenceNote: (score, vendor, percent) => `Среднее «${score}» ${vendor} по утрам после фактора и без него, разница в ${percent ? "процентных пунктах" : "баллах"} и её 95% интервал Уэлча. ` +
      "Это связь, а не доказанная причина: факторы часто идут вместе, соседние дни похожи, а сравнений несколько, поэтому интервалы ориентировочные.",
    skipped: (key, reason) => ({
      late_workout: reason === "no_intensity" ? "Поздняя тренировка не считается: интенсивность тренировки MEALTH берёт только из WHOOP (нагрузка тренировки от 8)." : "Поздняя тренировка: тренировок пока нет.",
      short_sleep: "Недосып: пока нет данных о сне.", heavy_day: "Тяжёлый день: пока нет данных о нагрузке.",
      late_bed: "Поздний отбой не считается: источник не даёт время отбоя.", ate_over: "Еда сверх ориентира или расхода: нет полных дней дневника питания.",
    }[key]),
  },
  en: {
    charge: "Charge", why: "What is different today", morning: "this morning",
    influence: { recovery_score: "What goes with recovery", readiness_score: "What goes with readiness", body_battery: "What goes with Body Battery" },
    score: { recovery_score: "recovery", readiness_score: "readiness", body_battery: "Body Battery" },
    Score: { recovery_score: "Recovery", readiness_score: "Readiness", body_battery: "Body Battery" },
    band: { green: "green zone", yellow: "yellow zone", red: "red zone", optimal: "“optimal”", good: "“good”", fair: "“fair”", attention: "“pay attention”" },
    load: { strain: "strain", kcal: "active calories" }, Load: { strain: "Strain", kcal: "Active calories" },
    loadAcc: { strain: "strain", kcal: "active calories" },
    outOf: (count, of, nights) => `on ${count} of ${of} ${nights ? "nights" : "days"}`,
    chargeSource: (score, load, source) => `${score} and ${load} — ${source} · comparison — MEALTH calculation`,
    chargeWait: (vendor) => `The charge appears once ${vendor} scores this morning.`,
    chargeMorning: (value, name, vendor, band) => `This morning ${value} — ${vendor} ${name}${band ? `, ${band}` : ""}.`,
    chargeFew: "To compare, at least 10 finished days of the last 90 are needed.",
    chargeNoLoad: (vendor, what) => `${vendor} has not sent today's ${what} yet.`,
    among: (days, matched) => `${days} days${matched ? " in the same zone" : ""}`,
    chargeNow: (Load, now, passed, days, among, since, until) => `${Load} so far ${now} — ${passed === 0 ? `less than the total of any of ${among}`
      : passed === days ? `more than the total of all ${among}` : `already more than the total of ${passed} of ${among}`} (${since} – ${until}).`,
    chargeTypical: (matched, range, mid, why) => `${matched ? "On days in the same zone" : "Usually"} the day ends at ${range}, middle ${mid}${why ? ` (${why})` : ""}.`,
    noMatch: "fewer than 10 days in the same zone, so all days are compared",
    noBands: (vendor) => `${vendor} has no verified zones, so all days are compared`,
    scale: (unit, max) => (unit === "strain" ? `strain out of ${max}` : `scale up to ${kcal(max)}`) + " · band — the usual total · dot — now",
    whySource: (source) => `${source} · compared with your past 28 days`,
    whyNeed: (need, days, vendor) => `Needs at least ${need} past days with a ${vendor} score; now ${days}.`,
    whyWait: (vendor) => `Appears once ${vendor} scores this morning.`,
    whyHead: (Score, value, usual, side, out, median, since, until) => `${Score} ${value} — ${usual ? "as usual"
      : `${side === "lower" ? "lower" : "higher"} than ${out}`} (median ${median}, ${since} – ${until}).`,
    noCompared: "Nothing to compare: no sleep, pulse or HRV readings for these days.",
    moreUnusual: (n) => `${n} readings were unusual in all; here are the most striking.`,
    usual: (rest, list) => `${rest ? "The rest" : "Everything"} within the usual range: ${list}.`,
    whyNote: "Unusual means beyond at least ¾ of these days. A comparison with your own days, not a medical assessment.",
    names: (inputs) => ({ hrv: "HRV", resting: inputs.resting === "lowest_hr_night" ? "lowest heart rate at night" : "resting heart rate",
      sleep_gap: "sleep against the need", sleep: "sleep", load_before: inputs.load === "strain" ? "yesterday's strain" : "yesterday's active calories",
      bedtime: "bedtime", respiratory_rate: "breathing in sleep", temp: inputs.temp === "skin_temp_deviation" ? "temperature deviation" : "skin temperature",
      late_workout: "late training" }),
    factor(f, inputs, vendor) {
      const out = this.outOf(f.count, f.of, NIGHTLY.has(f.key)), tail = ` than ${out}.`, up = f.side === "lower" ? "lower" : "higher";
      const more = f.side === "lower" ? "less" : "more";
      if (f.key === "late_workout") {
        const late = f.of - f.count;
        return `Yesterday's training ended at ${clock(f.value)}; at 20:00 or later ${late ? `${this.outOf(late, f.of)} before` : `never in the ${f.of} days before`}.`;
      }
      if (f.key === "sleep_gap") {
        const head = `Slept ${span(f.sleep)} with ${span(f.need)} needed by ${vendor}: `;
        if (!Math.round(f.value)) return `${head}exactly the need — ${more} margin than ${this.outOf(f.count, f.of, true)}.`;
        const bigger = f.value < 0 ? f.side === "lower" : f.side === "higher";
        return `${head}${f.value < 0 ? "short by" : "over by"} ${span(f.value)} — ${bigger ? "more" : "less"}${tail}`;
      }
      return {
        sleep: () => `Slept ${span(f.value)} — ${more}${tail}`,
        hrv: () => `HRV ${whole(f.value)} ms — ${up}${tail}`,
        resting: () => `${inputs.resting === "lowest_hr_night" ? "Lowest heart rate at night" : "Resting heart rate"} ${whole(f.value)} bpm — ${up}${tail}`,
        load_before: () => inputs.load === "strain" ? `Yesterday's strain ${num(f.value, 1)} — ${up}${tail}` : `Yesterday's active calories ${kcal(f.value)} — ${f.side === "lower" ? "fewer" : "more"}${tail}`,
        bedtime: () => `Bedtime ${clock(f.value)} — ${f.side === "lower" ? "earlier" : "later"}${tail}`,
        respiratory_rate: () => `Breathing in sleep ${num(f.value, 1)}/min — ${f.side === "lower" ? "slower" : "faster"}${tail}`,
        temp: () => inputs.temp === "skin_temp_deviation" ? `Temperature deviation ${signed(f.value, 2)} °C — ${up}${tail}` : `Skin temperature ${num(f.value, 1)} °C — ${up}${tail}`,
      }[f.key]();
    },
    rule(f, inputs, vendor) {
      const r = f.rule;
      return {
        short_sleep: () => r.basis === "need" ? `Short of the ${vendor} sleep need by ${span(r.minutes)} or more` : `Slept ${span(r.minutes)} or more below your usual${r.usual ? ` (median ${span(r.usual)})` : ""}`,
        late_workout: () => `Yesterday's training (${vendor} strain 8+) ended at ${clock(r.hour)} or later`,
        heavy_day: () => inputs.load === "strain" ? `Heavy day before: ${r.load == null ? "strain in the top quarter" : `strain ${num(r.load, 1)} or more (top quarter)`}`
          : `Active day before: ${r.load == null ? "top quarter" : `${kcal(r.load)} active or more (top quarter)`}`,
        late_bed: () => r.usual == null ? "Bedtime an hour later than usual" : `Bedtime at ${clock(r.usual + r.hours)} or later — an hour after your usual ${clock(r.usual)}`,
        ate_over: () => r.basis === "target" ? "Ate more than the target the day before (food diary)" : "Ate more than MEALTH's estimate of what was spent the day before (food diary)",
        habit: () => `The day before: ${(TEXT.en.habits[r.habit] || r.habit).toLowerCase()} (journal)`,
      }[f.key]();
    },
    facts: "From your own data",
    poss: { recovery_score: "your recovery", readiness_score: "your readiness", body_battery: "your Body Battery" },
    morning(f, inputs, vendor) {
      const r = f.rule;
      return {
        short_sleep: () => r.basis === "need" ? `Last night's sleep was ${span(r.minutes)} or more short of the ${vendor} need` : `Last night's sleep was ${span(r.minutes)} or more below your usual`,
        late_workout: () => `Yesterday's training ended at ${clock(r.hour)} or later`,
        heavy_day: () => inputs.load === "strain" ? "Yesterday was a heavy day by strain" : "Yesterday was an active day",
        late_bed: () => `Bedtime was ${span(r.hours * 60)} or more later than usual`,
        ate_over: () => r.basis === "target" ? "Yesterday you ate more than the target" : "Yesterday you ate more than MEALTH's estimate of what was spent",
        habit: () => `Yesterday: ${(TEXT.en.habits[r.habit] || r.habit).toLowerCase()}`,
      }[f.key]();
    },
    note: (head, poss, value, pp, side, a, b) => `${head} — after such days ${poss} is on average ${value} ${pp} ${side === "lower" ? "lower" : "higher"} (${a} against ${b}).`,
    journalNone: "Habits from the day journal appear here once you start marking them.",
    few: (a, b) => `Too little data: ${a} with this and ${b} without; at least 10 of each are needed.`,
    pp: (percent) => (percent ? "percentage points" : "points"),
    noSpread: "no spread within the groups",
    range: (low, high, unclear) => `interval ${low} to ${high}${unclear ? ", includes zero" : ""}`,
    unclear: "No difference visible",
    diff: (value, pp, side) => `On average ${value} ${pp} ${side === "lower" ? "lower" : "higher"}`,
    row: (head, a, b, range, da, db) => `${head}: ${a} against ${b} (${range}). Days with it ${da}, without ${db}.`,
    influenceSource: (source, food, period) => `MEALTH calculation · ${source}${food ? " and the food diary" : ""}${period ? ` · ${period}` : ""}`,
    period: (since, until, days) => `${yearDay(since)} – ${yearDay(until)}, ${days} days with a score`,
    noMornings: (vendor) => `No mornings with a ${vendor} score yet.`,
    axis: "lower ← 0 → higher",
    influenceNote: (score, vendor, percent) => `Mean ${vendor} ${score} on mornings after a factor and without it, the difference in ${percent ? "percentage points" : "points"} and its Welch 95% interval. ` +
      "An association, not a proven cause: factors often come together, neighbouring days are alike and there are several comparisons, so the intervals are approximate.",
    skipped: (key, reason) => ({
      late_workout: reason === "no_intensity" ? "Late training is not counted: MEALTH takes a training's intensity only from WHOOP (workout strain 8+)." : "Late training: no trainings yet.",
      short_sleep: "Short sleep: no sleep data yet.", heavy_day: "Heavy day: no load data yet.",
      late_bed: "Late bedtime is not counted: the source gives no bedtime.", ate_over: "Eating over the target or what was spent: no complete food diary days.",
    }[key]),
  },
};

function insightNames(data) {
  const T = INS[lang], metric = data.score.metric;
  const source = data.score.source, vendor = data.score.vendor, unit = data.load.unit;
  return { T, metric, source, vendor, unit, percent: data.score.unit === "%", value: (v) => `${whole(v)}${data.score.unit}`,
    load: (v) => (unit === "strain" ? num(v, 1) : kcal(v)), bare: (v) => (unit === "strain" ? num(v, 1) : whole(v)) };
}

// «Из твоих данных»: the factors this morning comes after, only where the person's own comparison shows a clear
// difference, said as facts about their own days. An unclear or too-small comparison says nothing here.
function morningNotes(data) {
  if (!data || !data.available || !data.influences) return [];
  const n = insightNames(data), T = n.T, unit = n.percent ? "%" : "";
  return (data.influences.factors || []).filter((f) => f.today === true && (f.verdict === "lower" || f.verdict === "higher"))
    .map((f) => {
      const digits = f.digits || 1;
      return T.note(T.morning(f, data.inputs, n.vendor), T.poss[n.metric], fixed(f.diff, digits), T.pp(n.percent), f.verdict,
        fixed(f.with.mean, digits) + unit, fixed(f.without.mean, digits) + unit);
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
  if (charge.load != null) box.append(svg("circle", { cx: x(charge.load).toFixed(1), cy: 11, r: 6, class: "charge-now" }));
  return box;
}

function insightCard(data) {
  if (!data || !data.available) return null;
  const n = insightNames(data), T = n.T, c = data.charge, w = data.why;
  const left = el("section", "insight-part", el("div", "card-head", el("h2", null, T.charge), el("span", "tag", t().computed)),
    el("p", "card-source", T.chargeSource(T.score[n.metric], T.load[n.unit], n.source)));
  if (!c.ready) left.append(el("p", "insight-line", T.chargeWait(n.vendor)));
  else {
    left.append(el("div", "charge-meter", battery(c.morning),
      el("div", "charge-figure", el("strong", "charge-value", n.value(c.morning)), el("span", "card-detail", T.morning))));
    if (c.scale && (c.typical || c.load != null)) left.append(el("div", "charge-scale", loadBar(c), el("span", "card-detail", T.scale(n.unit, c.scale))));
    const lines = [T.chargeMorning(n.value(c.morning), T.score[n.metric], n.vendor, c.zone ? T.band[c.zone] : null)];
    if (!c.typical) lines.push(T.chargeFew);
    else {
      const among = T.among(c.days, c.matched);
      lines.push(c.load == null ? T.chargeNoLoad(n.vendor, T.loadAcc[n.unit])
        : T.chargeNow(T.Load[n.unit], n.load(c.load), c.passed, c.days, among, shortDay(c.since), shortDay(c.until)));
      lines.push(T.chargeTypical(c.matched, `${n.bare(c.typical.low)}–${n.load(c.typical.high)}`, n.load(c.typical.mid),
        c.matched ? null : data.score.bands ? T.noMatch : T.noBands(n.vendor)));
    }
    left.append(...lines.map((line) => el("p", "insight-line", line)));
  }

  const right = el("section", "insight-part", el("div", "card-head", el("h2", null, T.why), el("span", "tag", t().computed)),
    el("p", "card-source", T.whySource(n.source)));
  if (!w.ready) right.append(el("p", "insight-line", w.need_days ? T.whyNeed(w.need_days, w.days, n.vendor) : T.whyWait(n.vendor)));
  else {
    right.append(el("p", "insight-headline", T.whyHead(T.Score[n.metric], n.value(w.score), w.count / w.of < 0.6, w.side,
      T.outOf(w.count, w.of), n.value(w.median), shortDay(w.since), shortDay(w.until))));
    const lines = w.factors.map((f) => T.factor(f, data.inputs, n.vendor));
    const names = T.names(data.inputs);
    const usual = w.compared.filter((key) => !w.factors.some((f) => f.key === key)).map((key) => names[key]);
    if (!w.compared.length) lines.push(T.noCompared);
    else if (w.unusual > w.factors.length) lines.push(T.moreUnusual(w.unusual));
    else if (usual.length) lines.push(T.usual(w.factors.length > 0, usual.join(", ")));
    right.append(el("ul", "insight-list", ...lines.map((line) => el("li", null, line))), el("p", "insight-note", T.whyNote));
  }
  return el("article", "card insight-card", left, right);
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
  const n = insightNames(data), T = n.T, inf = data.influences;
  const period = inf.since ? T.period(inf.since, inf.until, inf.days) : null;
  const node = el("article", "card influence-card", el("div", "card-head", el("h2", null, T.influence[n.metric]), el("span", "tag", t().computed)),
    el("p", "card-source", T.influenceSource(n.source, Boolean(data.food_basis), period)));
  if (!inf.factors.length) {
    node.append(el("p", "insight-line", T.noMornings(n.vendor)));
    return node;
  }
  const rows = inf.factors.map((f) => {
    const label = T.rule(f, data.inputs, n.vendor);
    if (f.verdict === "few") return { f, label, text: T.few(f.with.days, f.without.days) };
    const digits = f.digits || 1, unit = n.percent ? "%" : "";
    const range = f.spread ? T.range(signed(f.low, digits), signed(f.high, digits), f.verdict === "unclear") : T.noSpread;
    const head = f.verdict === "unclear" ? T.unclear : T.diff(fixed(f.diff, digits), T.pp(n.percent), f.verdict);
    return { f, label, text: T.row(head, fixed(f.with.mean, digits) + unit, fixed(f.without.mean, digits) + unit, range, f.with.days, f.without.days) };
  });
  const spread = Math.max(10, ...rows.filter((row) => row.f.verdict !== "few").flatMap((row) => [Math.abs(row.f.low), Math.abs(row.f.high)]));
  const scale = Math.ceil(spread / 5) * 5;
  node.append(el("div", "influence-list", ...rows.map((row) => el("div", "influence-row",
    el("div", "influence-words", el("strong", null, row.label), el("span", "influence-text", row.text)), forest(row.f, scale)))),
  el("div", "influence-axis", el("span", null, `−${scale}`), el("span", null, T.axis), el("span", null, `+${scale}`)));
  if (!(inf.journal_days > 0)) node.append(el("p", "insight-note", T.journalNone));
  node.append(el("p", "insight-note", T.influenceNote(T.score[n.metric], n.vendor, n.percent)));
  for (const skip of data.skipped || []) node.append(el("p", "insight-note", T.skipped(skip.key, skip.reason)));
  return node;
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
  const [data, energy, insights, journal] = await Promise.all([fetch("/api/summary").then((r) => r.json()),
    fetch("/api/energy").then((r) => r.json()).catch(() => null), fetch("/api/insights").then((r) => r.json()).catch(() => null),
    fetch("/api/journal").then((r) => r.json()).catch(() => null)]);
  const text = JSON.stringify([data.cards, data.sources, data.today, data.food_field, energy, insights, journal]);
  if (text === todayJSON) return;
  todayJSON = text;
  summaryData = data;
  energyData = energy;
  insightData = insights;
  journalData = journal;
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
