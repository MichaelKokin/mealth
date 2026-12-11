"""The page: one accent instead of a vendor's traffic lights, every word from a dictionary, and its own functions run
in node exactly as the browser loads them (the six scripts in one shared scope, with the language dictionaries)."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "scripts" / "mealth" / "web"
SCRIPTS = ("base.js", "charts.js", "figure.js", "body3d.js", "pages.js", "app.js")


class PageLookTests(unittest.TestCase):
    def setUp(self):
        self.js = {name: (WEB / name).read_text(encoding="utf-8") for name in SCRIPTS}
        self.css = (WEB / "style.css").read_text(encoding="utf-8")
        self.html = (WEB / "index.html").read_text(encoding="utf-8")

    def test_the_scripts_draw_no_colours_of_their_own(self):
        # Zone colours (green / yellow / red) and verdict colours live in style.css as the accent and the flag.
        for name, text in self.js.items():
            self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,8}\b(?![\w-])", text), [], name)
            self.assertNotIn("BAND_COLOR", text, name)

    def test_the_day_is_four_tiles_not_rings(self):
        self.assertIn(".today-tiles", self.css)
        self.assertNotRegex(self.css, r"\.rings?\b|\.ring-")
        for name in (".today-dot.over{background:var(--flag)}", ".charge-fill{fill:var(--accent)}",
                     ".influence-range.lower{stroke:var(--flag)}"):
            self.assertIn(name, self.css)

    def test_the_page_loads_the_six_scripts_in_order_and_nothing_inline(self):
        self.assertEqual(re.findall(r'<script src="/([a-z0-9]+\.js)"></script>', self.html), list(SCRIPTS))
        self.assertNotRegex(self.html, r"<script(?![^>]*\bsrc=)|<style|\sstyle=|\son[a-z]+=")
        for view in ("about", "overview", "body", "charts", "medical", "labs", "agent"):
            self.assertIn(f'id="view-{view}"', self.html)
        self.assertIn('id="lang-pick"', self.html)

    def test_no_words_are_written_into_the_scripts(self):
        # Every visible word comes from web/lang: a Cyrillic or Spanish letter in a script means a word that
        # skipped the dictionaries and would stay untranslated.
        for name, text in self.js.items():
            code = re.sub(r"(^|\s)//.*$", "", text, flags=re.M)  # comments may name things in any language
            self.assertEqual(re.findall(r"[А-Яа-яЁёñáéíóú¿¡]+", code), [], name)

    def test_zone_words_say_where_the_score_is_without_advice(self):
        words = json.loads((WEB / "lang" / "ru.json").read_text(encoding="utf-8"))
        zones = json.dumps(words["today"], ensure_ascii=False)
        self.assertIn("по шкале", zones)
        for advice in ("лёгким", "отдохни", "take it easy", "rest day"):
            self.assertNotIn(advice, zones)


# The five page scripts run in one node context, like classic scripts in the browser, with a stand-in for the DOM.
# use(code) picks a language from the real dictionaries, as loadWords does after reading /lang/<code>.json.
HARNESS = r"""
const vm = require("vm"), fs = require("fs"), path = require("path");
const [web, expression] = process.argv.slice(1);
const stub = new Proxy(() => {}, { get: (_, key) => (key === "then" ? undefined : stub), apply: () => stub, set: () => true });
const DICTS = {};
for (const file of fs.readdirSync(path.join(web, "lang"))) DICTS[file.slice(0, -5)] = JSON.parse(fs.readFileSync(path.join(web, "lang", file), "utf8"));
const context = vm.createContext({ console, document: stub, window: stub, location: { hash: "" }, Intl, DICTS,
  setInterval: () => 0, setTimeout: () => 0, fetch: () => new Promise(() => {}) });
for (const name of ["base.js", "charts.js", "figure.js", "body3d.js", "pages.js", "app.js"]) {
  vm.runInContext(fs.readFileSync(path.join(web, name), "utf8"), context, { filename: name });
}
vm.runInContext("function use(code) { words = DICTS[code]; english = DICTS.en; lang = code; localeTag = DICTS[code]._meta.locale; zone = 'UTC'; return code; }", context);
console.log(JSON.stringify(vm.runInContext(expression, context)));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class PageScriptTests(unittest.TestCase):
    def run_page(self, expression):
        out = subprocess.run(["node", "-e", HARNESS, str(WEB), expression], capture_output=True, text=True)
        if out.returncode:
            raise AssertionError(out.stderr)
        return json.loads(out.stdout)

    def test_the_journal_opens_on_yesterday_until_three_in_the_afternoon(self):
        self.assertEqual(self.run_page("[defaultDay('2026-12-08', 9), defaultDay('2026-12-01', 14), defaultDay('2026-12-08', 15)]"),
                         ["2026-12-07", "2026-11-30", "2026-12-08"])

    def test_the_journal_model_shows_the_days_marks_and_counts_only_kept_days(self):
        journal = ("{today: '2026-12-08', habits: ['alcohol', 'nap'], days: {'2026-12-07': {marks: ['nap'], none: false},"
                   " '2026-12-01': {marks: [], none: true}, '2026-10-01': {marks: ['nap'], none: false}}}")
        model = self.run_page(f"journalModel({journal}, '2026-12-07')")
        self.assertEqual([habit["on"] for habit in model["habits"]], [False, True])
        self.assertEqual((model["kept"], model["none"], model["recent"], model["yesterday"]), (True, False, 2, "2026-12-07"))
        self.assertEqual(self.run_page(f"[journalModel({journal}, '2026-12-08').kept, journalModel(null, '2026-12-08').recent,"
                                       " (use('ru'), journalStatus(2).split('.')[0]), journalStatus(0).split('.')[0],"
                                       " (use('en'), journalStatus(1).split('.')[0]), (use('es'), journalStatus(5).split('.')[0])]"),
                         [False, 0, "Отмечено 2 дня из последних 30", "Пока ни одного отмеченного дня",
                          "1 day of the last 30 marked", "5 días marcados de los últimos 30"])

    def test_usual_range_is_the_middle_half_of_the_four_weeks_before(self):
        code = ("(() => { const days = (n, from) => Array.from({length: n}, (_, i) => ({day: addDays(from, i), value: i + 1}));"
                " const card = {spark: days(28, '2026-11-01').concat([{day: '2026-11-29', value: 999}, {day: '2026-10-01', value: -5}])};"
                " return [usualRange(card, '2026-11-29'), usualRange({spark: days(6, '2026-11-20')}, '2026-11-29'),"
                " usualRange({spark: []}, '2026-11-29')]; })()")
        full, few, empty = self.run_page(code)
        # 28 values 1..28 before the day; the day itself (999) and the day five weeks back (-5) are left out.
        self.assertEqual(full, {"low": 7.75, "mid": 14.5, "high": 21.25})
        self.assertIsNone(few)  # fewer than seven days: no usual range
        self.assertIsNone(empty)

    MORNING = ("{available: true, score: {metric: 'recovery_score', unit: '%', vendor: 'WHOOP', source: 'WHOOP'},"
               " load: {unit: 'strain'}, inputs: {load: 'strain'}, influences: {factors: ["
               "{key: 'habit', rule: {habit: 'alcohol'}, today: true, verdict: 'lower', digits: 1, diff: -30, low: -35, high: -25,"
               "  spread: true, with: {days: 15, mean: 40}, without: {days: 15, mean: 70}},"
               "{key: 'late_bed', rule: {usual: 23.5, hours: 1}, today: true, verdict: 'unclear', digits: 1, diff: -1, with: {mean: 1}, without: {mean: 2}},"
               "{key: 'heavy_day', rule: {load: 14}, today: false, verdict: 'lower', digits: 1, diff: -9, with: {mean: 1}, without: {mean: 2}},"
               "{key: 'short_sleep', rule: {minutes: 60, basis: 'need'}, today: null, verdict: 'higher', digits: 1, diff: 5, with: {mean: 1}, without: {mean: 2}},"
               "{key: 'short_sleep', rule: {minutes: 60, basis: 'need'}, today: true, verdict: 'lower', digits: 1, diff: -8.6, with: {mean: 52.4}, without: {mean: 61}}]}}")

    def test_this_morning_gets_only_the_clear_facts_from_the_persons_own_days(self):
        ru = self.run_page(f"(use('ru'), morningNotes({self.MORNING}))")
        self.assertEqual(ru, ["Вчера: алкоголь — после таких дней твоё восстановление в среднем на 30,0\xa0п.\xa0п. ниже (40,0% против 70,0%).",
                              "Ночью сон короче нужного по WHOOP на 1 ч или больше — после таких дней твоё восстановление в среднем на 8,6\xa0п.\xa0п. ниже (52,4% против 61,0%)."])
        oura = self.MORNING.replace("'recovery_score', unit: '%', vendor: 'WHOOP', source: 'WHOOP'",
                                    "'readiness_score', unit: '', vendor: 'Oura', source: 'Oura'")
        self.assertEqual(self.run_page(f"(use('en'), morningNotes({oura}))")[0],
                         "Yesterday: alcohol — after such days your readiness is on average 30.0 points lower (40.0 against 70.0).")
        self.assertEqual(len(self.run_page(f"(use('es'), morningNotes({self.MORNING}))")), 2)
        self.assertEqual(self.run_page("[morningNotes(null), morningNotes({available: false})]"), [[], []])
        self.assertEqual(self.run_page("(use('ru'), ruleLine({key: 'habit', rule: {habit: 'late_meal'}}, {}, 'WHOOP'))"),
                         "Накануне: ужин после 21:00 (журнал)")

    def test_the_words_give_no_advice_in_any_language(self):
        advice = {"ru": ("стоит", "лучше", "советуем", "рекоменд", "норма"),
                  "en": ("should", "better", "recommend", r"\bnormal\b"),
                  "es": ("debería", "mejor", "recomend", r"\bnormal\b")}  # «normalmente» is just «usually»
        for code, banned in advice.items():
            # The vendors' own zone names (Oura's «Pay attention») are quoted as the vendor says them, so they are left out.
            text = self.run_page(f"(use('{code}'), JSON.stringify([journalStatus(3), words.journal, words.food,"
                                 f" morningNotes({self.MORNING}), words.insights.morning, {{...words.today, zone: 0, lineZone: 0}},"
                                 f" words.about, words.records]))").lower()
            text = re.sub(r"норм\w* (?:самой )?лаборатории", "", text)  # the lab's own reference range is a fact, not advice
            for word in banned:
                self.assertIsNone(re.search(word, text), (code, word))

    def test_numbers_units_and_dates_follow_the_chosen_language(self):
        out = self.run_page("['en', 'ru', 'es'].map((code) => (use(code), [unitText(81, 'kg', 1), unitText(84, 'cm', 1), kcal(2407),"
                            " bpmText(62), span(481), fullDay('2026-12-08'), tr('units.days', {count: 5})]))")
        en, ru, es = out
        self.assertEqual(en[:3], ["81.0 kg", "84.0 cm", "2,407 kcal"])
        self.assertEqual(ru[:2], ["81,0 кг", "84,0 см"])
        self.assertEqual(es[:2], ["81,0 kg", "84,0 cm"])
        self.assertEqual((en[5], ru[5], es[5]), ("8 December 2026", "8 декабря 2026 г.", "8 de diciembre de 2026"))
        self.assertEqual((en[6], ru[6], es[6]), ("5 days", "5 дней", "5 días"))
        self.assertTrue(all(line[3].startswith("62") for line in out))

    def test_a_missing_word_falls_back_to_english_then_to_its_key(self):
        self.assertEqual(self.run_page("(use('ru'), words = {...words, app: {}}, [tr('app.sources'), tr('no.such.key')])"),
                         [self.run_page("(use('en'), tr('app.sources'))"), "no.such.key"])

    def test_the_figure_is_whole_without_measurements_and_follows_the_ones_given(self):
        out = self.run_page("(() => { const a = Figure.shape({}), b = Figure.shape(Figure.DEFAULTS),"
                            " c = Figure.shape({height: 190, waist: 110}); const w = (g) => g.tapes.waist.pin[0];"
                            " return [JSON.stringify(a) === JSON.stringify(b), a.H, c.H, w(c) > w(a), c.box.height > a.box.height,"
                            " Figure.STATIONS]; })()")
        same, height_a, height_c, wider, taller, stations = out
        self.assertTrue(same)
        self.assertEqual((height_a, height_c), (175, 190))
        self.assertTrue(wider and taller)
        self.assertEqual(stations, ["height", "neck", "chest", "waist", "hips", "upper_arm", "thigh", "calf"])

    def test_a_period_is_summed_up_by_its_mean_and_range(self):
        self.assertEqual(self.run_page("[Charts.periodSummary([4, 8, 6]), Charts.median([3, 1, 2]), Charts.periodSummary([])]"),
                         [{"value": 6, "days": 3, "low": 4, "high": 8}, 2, {"value": None, "days": 0, "low": None, "high": None}])

    def test_the_detail_sums_up_a_stretch_and_a_day_is_compared_with_its_own_four_weeks(self):
        rows = ("[{day: '2026-12-01', value: 5, source: 'Oura'}, {day: '2026-12-02', value: 9, source: 'Oura'},"
                " {day: '2026-12-03', value: 7, source: 'Oura'}, {day: '2026-12-04', value: 100, source: 'Oura', note: 'day not over'}]")
        stats = self.run_page(f"(() => {{ const s = detailStats({rows}, '2026-12-01', '2026-12-04', true);"
                              " return [s.days, s.leftOut, s.mean, s.median, s.low.day, s.high.day, s.last.value]; })()")
        self.assertEqual(stats, [3, 1, 7, 7, "2026-12-01", "2026-12-02", 100])
        self.assertIsNone(self.run_page(f"detailStats({rows}, '2027-01-01', '2027-01-31', false)"))
        week = ("Array.from({length: 10}, (_, i) => ({day: addDays('2026-11-20', i), value: i, source: i % 2 ? 'Oura' : 'WHOOP'}))"
                ".concat(Array.from({length: 7}, (_, i) => ({day: addDays('2026-11-01', i), value: 50, source: 'Oura'})))")
        self.assertEqual(self.run_page(f"[usualBefore({week}, '2026-11-30', 'Oura'), usualBefore({week}, '2026-11-30', 'WHOOP')]"),
                         [{"value": 50, "days": 11}, None])  # 1 November is the 29th day before: left out

    def test_workout_and_story_words_exist_in_every_language_and_an_unknown_sport_keeps_its_name(self):
        out = self.run_page("['en', 'ru', 'es'].map((code) => (use(code), [sportName('running'), sportName('kite_surfing'), sportName(null),"
                            " tr('workouts.count', {count: 3}), tr('story.weekTitle'), tr('detail.median'), tr('day.before'),"
                            " tr('energy.daysTitle'), tr('metrics.sleep_deep')]))")
        self.assertEqual([row[0] for row in out], ["Running", "Бег", "Correr"])
        self.assertTrue(all(row[1] == "Kite surfing" for row in out))
        self.assertEqual(out[1][3], "тренировки")
        for row in out:
            self.assertFalse(any(word.startswith(("workouts.", "story.", "detail.", "day.", "energy.", "metrics.")) for word in row), row)
        advice = {"ru": ("стоит", "лучше", "советуем", "рекоменд", "норм"), "en": ("should", "better", "recommend", r"\bnormal\b"),
                  "es": ("debería", "mejor", "recomend", r"\bnormal\b")}
        for code, banned in advice.items():
            text = self.run_page(f"(use('{code}'), JSON.stringify([words.story, words.workouts, words.detail, words.day, words.charts,"
                                 " words.energy.workoutsPart, words.energy.daysNone, words.energy.balanceDetail]))").lower()
            for word in banned:
                self.assertIsNone(re.search(word, text), (code, word))

    def test_lab_ranges_moves_and_words_name_numbers_not_causes(self):
        out = self.run_page("(use('en'), [labRange(3.9, 5.5, {}, 'mmol/L'), labRange(null, 5.2, {high_open: true}, 'mmol/L'),"
                            " labRange(60, null, {}, ''), labValue({op: '>', value: 90, printed: '>90', unit: 'mL/min'}),"
                            " labValue({value: 5.4, printed: '5,40', unit: '%'})])")
        self.assertEqual(out, ["3.9–5.5 mmol/L", "< 5.2 mmol/L", "≥ 60", ">90 mL/min", "5.40 %"])
        moves = self.run_page("(use('en'), labMoves(labSeries([{series: 'ldl', date: '2026-01-01', main: 100, name: 'LDL'},"
                              " {series: 'ldl', date: '2026-06-01', main: 130, name: 'LDL'}, {series: 'hdl', date: '2026-01-01', main: 50},"
                              " {series: 'hdl', date: '2026-06-01', main: 55}]), '2025-06-01').map((m) => [m.series.key, Math.round(m.ratio * 100)]))")
        self.assertEqual(moves, [["ldl", 30]])
        advice = {"ru": ("стоит", "лучше", "советуем", "рекоменд", "норм"), "en": ("should", "better", "recommend", r"\bnormal\b"),
                  "es": ("debería", "mejor", "recomend", r"\bnormal\b")}
        for code, banned in advice.items():
            text = self.run_page(f"(use('{code}'), JSON.stringify(words.labs))").lower()
            for word in banned:
                self.assertIsNone(re.search(word, text), (code, word))
            keys = self.run_page(f"(use('{code}'), [tr('labs.topics.title'), tr('labs.change.further'), tr('labs.why.left'), tr('labs.questions.back', {{names: 'x'}}), tr('labs.analytes.vitamin_d'), tr('labs.groups.lipids'),"
                                 " tr('labs.latestCount', {count: 2}), tr('labs.reasons.ocr'), tr('labs.how.model')])")
            self.assertFalse(any(key.startswith("labs.") for key in keys), keys)

    def test_medical_record_and_overview_words_carry_no_advice_and_no_diagnosis(self):
        import sys
        sys.path.insert(0, str(WEB.parents[1]))
        from mealth import wording
        for code in ("en", "ru", "es"):
            text = self.run_page(f"(use('{code}'), JSON.stringify([words.medical, words.overview, words.records.medical]))")
            self.assertEqual(wording.problems(text), [], code)
            out = self.run_page(f"(use('{code}'), [ovFactText({{key: 'labDay', params: {{date: '2026-11-16', tests: 45, outside: 6, further: 3, closer: 3}}}}),"
                                " ovFactText({key: 'waiting', params: {count: 3}}), tr('medical.types.imaging'), tr('overview.sections.due'),"
                                " tr('medical.profile.family'), tr('medical.reasons.not_in_text'),"
                                " medCardText({kind: 'missing', key: 'missing', params: {title: 'X', date: '2026-01-01', what: 'w', due: '2026-02-01'}}),"
                                " medCardText({kind: 'ask', key: 'ask', params: {group: 'lipids', state: 'further', series: ['ldl']}}),"
                                " tr('medical.kinds.recheck'), tr('medical.statuses.past'), tr('medical.events.lab_out'), tr('medical.topicNames.gallbladder'),"
                                " tr('medical.topicMeta', {count: 2, year: 2020}), tr('overview.historyTitle', {year: 2019}),"
                                " tr('overview.labsOutside', {out: 3, count: 7, year: 2020}), tr('overview.devicesTitle', {source: 'Oura'})])")
            self.assertFalse(any("{" in line or line.startswith(("medical.", "overview.")) for line in out), out)

    def test_about_figure_share_and_sources_words_are_in_every_language_without_advice(self):
        import sys
        sys.path.insert(0, str(WEB.parents[1]))
        from mealth import wording
        organs = ["brain", "lungs", "heart", "liver", "stomach", "kidneys", "intestines", "bladder"]
        for code in ("en", "ru", "es"):
            text = self.run_page(f"(use('{code}'), JSON.stringify([words.about, words.figure, words.share, words.sources, words.body]))")
            self.assertEqual(wording.problems(text), [], code)
            out = self.run_page(f"(use('{code}'), [...{organs}.map((k) => tr(`figure.organs.${{k}}`)), tr('about.inside'), tr('about.outside'),"
                                " tr('about.share'), tr('about.sources'), tr('about.download'), tr('about.photoUnsupported.intel'),"
                                " tr('sources.kinds.estimate'), tr('sources.from.heartbeats'), tr('share.groups.health'), tr('share.health.medicines'),"
                                " tr('body.formSaved', {count: 2}), tr('metrics.inseam'), tr('metrics.foot_length'), tr('metrics.sleeve'),"
                                " numberLabel({group: 'live', metric: 'blood'}), numberValue({metric: 'heartbeats', value: 4200, unit: 'beats'}),"
                                " ...trList('about.photoHow')])")
            self.assertFalse(any("{" in line or re.match(r"^[a-z]+\.[a-zA-Z_.]+$", line) for line in out), (code, out))
            self.assertEqual(len(out), len(organs) + 19, code)

    def test_every_section_has_a_name_in_every_language_and_old_links_still_open(self):
        out = self.run_page("[VIEWS, LEGACY, ['en', 'ru', 'es'].map((code) => (use(code), VIEWS.map((view) => tr(`nav.${view}`))))]")
        views, legacy, names = out
        self.assertEqual(views, ["about", "overview", "body", "charts", "medical", "labs", "agent"])
        self.assertEqual(legacy, {"today": "charts", "connect": "agent"})
        self.assertEqual(names[0], ["About me", "Overview", "Body", "Charts", "Medical record", "Labs", "Agent"])
        for row in names:
            self.assertFalse(any(name.startswith("nav.") for name in row), row)


if __name__ == "__main__":
    unittest.main()
