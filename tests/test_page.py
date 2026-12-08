"""The page's look: one accent instead of a vendor's traffic lights, the day as tiles over the person's usual range."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "scripts" / "mealth" / "web"


def _block(source, start):
    """The text of one top-level declaration in app.js, from its first line to the closing brace at column 0."""
    begin = source.index(start)
    return source[begin:source.index("\n}\n", begin) + 2]


class PageLookTests(unittest.TestCase):
    def setUp(self):
        self.app = (WEB / "app.js").read_text(encoding="utf-8")
        self.css = (WEB / "style.css").read_text(encoding="utf-8")

    def test_the_script_draws_no_colours_of_its_own(self):
        # Zone colours (green / yellow / red) and verdict colours live in style.css as the accent and the flag.
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,8}\b", self.app), [])
        self.assertNotIn("BAND_COLOR", self.app)

    def test_the_day_is_four_tiles_not_rings(self):
        self.assertIn(".today-tiles", self.css)
        self.assertNotRegex(self.css, r"\.rings?\b|\.ring-")
        for name in (".today-dot.over{background:var(--flag)}", ".charge-fill{fill:var(--accent)}",
                     ".influence-range.lower{stroke:var(--flag)}"):
            self.assertIn(name, self.css)

    def test_zones_are_words_without_advice(self):
        for line in ("Восстановление высокое по шкале WHOOP.", "Восстановление среднее по шкале WHOOP.",
                     "Восстановление низкое по шкале WHOOP.", "Recovery is low on the WHOOP scale."):
            self.assertIn(line, self.app)
        for advice in ("лёгким", "отдохни", "take it easy", "rest day"):
            self.assertNotIn(advice, self.app)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_usual_range_is_the_middle_half_of_the_four_weeks_before(self):
        code = "\n".join([
            "const dayMs = 86400000;",
            "const addDays = (day, n) => new Date(Date.parse(day) + n * dayMs).toISOString().slice(0, 10);",
            _block(self.app, "function usualRange("),
            "const days = (n, from) => Array.from({length: n}, (_, i) => ({day: addDays(from, i), value: i + 1}));",
            "const card = {spark: days(28, '2026-11-01').concat([{day: '2026-11-29', value: 999}, {day: '2026-10-01', value: -5}])};",
            "console.log(JSON.stringify([usualRange(card, '2026-11-29'), usualRange({spark: days(6, '2026-11-20')}, '2026-11-29'),",
            "  usualRange({spark: []}, '2026-11-29')]));",
        ])
        out = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout
        full, few, empty = json.loads(out)
        # 28 values 1..28 before the day; the day itself (999) and the day five weeks back (-5) are left out.
        self.assertEqual(full, {"low": 7.75, "mid": 14.5, "high": 21.25})
        self.assertIsNone(few)  # fewer than seven days: no usual range
        self.assertIsNone(empty)


# The whole page script, run in node with a stand-in for the browser, so its own functions can be called as they are.
HARNESS = r"""
const vm = require("vm"), fs = require("fs");
const stub = new Proxy(() => {}, { get: (_, key) => (key === "then" ? undefined : stub), apply: () => stub });
const context = vm.createContext({ console, document: stub, window: stub, location: { hash: "" },
  setInterval: () => 0, fetch: () => new Promise(() => {}) });
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), context);
console.log(JSON.stringify(vm.runInContext(process.argv[2], context)));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class PageScriptTests(unittest.TestCase):
    def run_page(self, expression):
        out = subprocess.run(["node", "-e", HARNESS, str(WEB / "app.js"), expression], capture_output=True, text=True, check=True)
        return json.loads(out.stdout)

    def test_both_languages_have_the_same_texts(self):
        ru, en = self.run_page("[Object.keys(TEXT.ru).sort(), Object.keys(TEXT.en).sort()]")
        self.assertEqual(ru, en)
        ru, en = self.run_page("[Object.keys(INS.ru).sort(), Object.keys(INS.en).sort()]")
        self.assertEqual(ru, en)
        self.assertEqual(*self.run_page("[Object.keys(TEXT.ru.habits), Object.keys(TEXT.en.habits)]"))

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
                                       " (lang = 'ru', TEXT.ru.journalStatus(2).split('.')[0]), TEXT.ru.journalStatus(0).split('.')[0]]"),
                         [False, 0, "Отмечено 2 дня из последних 30", "Пока ни одного отмеченного дня"])

    def test_this_morning_gets_only_the_clear_facts_from_the_persons_own_days(self):
        data = ("{available: true, score: {metric: 'recovery_score', unit: '%', vendor: 'WHOOP', source: 'WHOOP'},"
                " load: {unit: 'strain'}, inputs: {load: 'strain'}, influences: {factors: ["
                "{key: 'habit', rule: {habit: 'alcohol'}, today: true, verdict: 'lower', digits: 1, diff: -30, low: -35, high: -25,"
                "  spread: true, with: {days: 15, mean: 40}, without: {days: 15, mean: 70}},"
                "{key: 'late_bed', rule: {usual: 23.5, hours: 1}, today: true, verdict: 'unclear', digits: 1, diff: -1, with: {mean: 1}, without: {mean: 2}},"
                "{key: 'heavy_day', rule: {load: 14}, today: false, verdict: 'lower', digits: 1, diff: -9, with: {mean: 1}, without: {mean: 2}},"
                "{key: 'short_sleep', rule: {minutes: 60, basis: 'need'}, today: null, verdict: 'higher', digits: 1, diff: 5, with: {mean: 1}, without: {mean: 2}},"
                "{key: 'short_sleep', rule: {minutes: 60, basis: 'need'}, today: true, verdict: 'lower', digits: 1, diff: -8.6, with: {mean: 52.4}, without: {mean: 61}}]}}")
        ru = self.run_page(f"(lang = 'ru', morningNotes({data}))")
        self.assertEqual(ru, ["Вчера: алкоголь — после таких дней твоё восстановление в среднем на 30,0 п. п. ниже (40,0% против 70,0%).",
                              "Ночью сон короче нужного по WHOOP на 1 ч или больше — после таких дней твоё восстановление в среднем на 8,6 п. п. ниже (52,4% против 61,0%)."])
        oura = data.replace("'recovery_score', unit: '%', vendor: 'WHOOP', source: 'WHOOP'",
                            "'readiness_score', unit: '', vendor: 'Oura', source: 'Oura'")
        self.assertEqual(self.run_page(f"(lang = 'en', morningNotes({oura}))")[0],
                         "Yesterday: alcohol — after such days your readiness is on average 30.0 points lower (40.0 against 70.0).")
        self.assertEqual(self.run_page("[morningNotes(null), morningNotes({available: false})]"), [[], []])
        self.assertEqual(self.run_page("(lang = 'ru', INS.ru.rule({key: 'habit', rule: {habit: 'late_meal'}}, {}, 'WHOOP'))"),
                         "Накануне: ужин после 21:00 (журнал)")

    def test_the_new_words_give_no_advice(self):
        words = self.run_page("JSON.stringify([TEXT.ru.journalStatus(3), TEXT.en.journalStatus(3), TEXT.ru.foodHelp, TEXT.en.foodHelp,"
                              " TEXT.ru.foodError, TEXT.en.foodError, INS.ru.journalNone, INS.en.journalNone])").lower()
        for advice in ("стоит", "лучше", "советуем", "рекоменд", "норма", "should", "better", "recommend", "normal"):
            self.assertNotIn(advice, words)


if __name__ == "__main__":
    unittest.main()
