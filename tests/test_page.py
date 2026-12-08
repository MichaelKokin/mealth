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


if __name__ == "__main__":
    unittest.main()
