"""Labs from PDF files and photos: the parser on made-up layouts in three languages, the unit conversions, the review
queue, and the rule that a row nobody confirmed never shows as a result. The reader itself (PDFKit and Vision) is
checked on the demo PDF when swiftc is on this Mac."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import date
from pathlib import Path

import _path  # noqa: F401

from mealth import demo_labs, labs, labs_parse
from mealth.__main__ import demo_labs_fill
from mealth.config import Config

TODAY = date(2026, 12, 11)


def parse(text, how="text"):
    return labs_parse.parse([{"text": text, "how": how}], TODAY)


def by_name(result):
    return {row["name"]: row for row in result["rows"]}


class ParserTests(unittest.TestCase):
    def test_an_english_report_with_columns_flags_and_every_kind_of_range(self):
        result = parse("""City Lab — Laboratory: City Lab
Date of birth: 04/09/1985
Collection date: 2026-03-02
Test    Result    Units    Reference range
Glucose, fasting    104 H    mg/dL    70-99
LDL cholesterol    3.1    mmol/L    <3.4
HDL Cholesterol    1.30    mmol/L    > 1.0
Total cholesterol    5.4    mmol/L    up to 5.2
eGFR    >90    mL/min/1.73m2    >60
Platelets    250,000    /uL    150,000 - 450,000
Page 1 of 2
Age    41    years""")
        self.assertEqual((result["date"], result["date_basis"]), ("2026-03-02", "collected"))
        rows = by_name(result)
        self.assertEqual(set(rows), {"Glucose, fasting", "LDL cholesterol", "HDL Cholesterol", "Total cholesterol", "eGFR", "Platelets"})
        self.assertTrue(all(not row["problems"] for row in rows.values()), rows)
        glucose = rows["Glucose, fasting"]
        self.assertEqual((glucose["analyte"], glucose["value"], glucose["unit"], glucose["low"], glucose["high"], glucose["flag"]),
                         ("glucose", 104, "mg/dL", 70, 99, "H"))
        self.assertEqual((rows["LDL cholesterol"]["high"], rows["LDL cholesterol"].get("high_open")), (3.4, True))
        self.assertEqual((rows["HDL Cholesterol"]["low"], rows["HDL Cholesterol"].get("low_open")), (1.0, True))
        self.assertEqual((rows["Total cholesterol"]["high"], rows["Total cholesterol"].get("high_open")), (5.2, None))
        self.assertEqual((rows["eGFR"]["op"], rows["eGFR"]["value"], rows["eGFR"]["low"]), (">", 90, 60))
        self.assertEqual((rows["Platelets"]["value"], rows["Platelets"]["low"]), (250000, 150000))
        self.assertEqual(labs_parse.to_main("platelets", 250000, "/uL"), 250)

    def test_a_russian_report_with_decimal_commas_and_cyrillic_units(self):
        result = parse("""Лаборатория: Тест
Дата рождения: 01.02.1985
Дата взятия биоматериала: 03.03.2026
Глюкоза    5,4    ммоль/л    3,9 - 6,1
Холестерин общий    5,6    ммоль/л    < 5,2
Гемоглобин    142    г/л    130 - 160
ТТГ    2,15    мкМЕ/мл    0,4 - 4,0
Витамин D 25-OH    28    нг/мл    30 - 100
Лейкоциты    6,2    10^9/л    4,0 - 9,0
Что-то редкое    12,5    ед/л    10 - 20""")
        self.assertEqual((result["date"], result["lab"], result["comma"]), ("2026-03-03", "Тест", True))
        rows = by_name(result)
        self.assertEqual((rows["Глюкоза"]["analyte"], rows["Глюкоза"]["value"], rows["Глюкоза"]["low"], rows["Глюкоза"]["high"]),
                         ("glucose", 5.4, 3.9, 6.1))
        self.assertEqual(labs_parse.to_main("glucose", 5.4, "ммоль/л"), 97.2864)
        self.assertEqual(labs_parse.to_main("hemoglobin", 142, "г/л"), 14.2)
        self.assertEqual(labs_parse.to_main("tsh", 2.15, "мкМЕ/мл"), 2.15)
        self.assertEqual(rows["Витамин D 25-OH"]["analyte"], "vitamin_d")
        self.assertEqual(labs_parse.to_main("wbc", 6.2, "10^9/л"), 6.2)
        self.assertEqual(rows["Что-то редкое"]["problems"], ["name"])
        self.assertTrue(all(not row["problems"] for name, row in rows.items() if name != "Что-то редкое"))

    def test_a_spanish_report_with_leaders_brackets_and_thousands(self):
        result = parse("""Fecha de nacimiento: 12/05/1980
Fecha de toma de muestra: 14/02/2026
Glucosa basal ........ 102 mg/dL [70 - 110]
Colesterol LDL    131    mg/dL    hasta 130
Hemoglobina glicada    5,7 *    %    4,0 - 5,6
HbA1c (IFCC)    39    mmol/mol    20 - 42
Plaquetas    250.000    /mm3    150.000 - 450.000
Hierro    95    µg/dL    65 - 175""")
        self.assertEqual(result["date"], "2026-02-14")
        rows = by_name(result)
        self.assertEqual((rows["Glucosa basal"]["value"], rows["Glucosa basal"]["low"], rows["Glucosa basal"]["high"]), (102, 70, 110))
        self.assertEqual((rows["Hemoglobina glicada"]["value"], rows["Hemoglobina glicada"]["flag"]), (5.7, "*"))
        self.assertEqual((rows["Plaquetas"]["value"], labs_parse.to_main("platelets", 250000, "/mm3")), (250000, 250))
        self.assertAlmostEqual(labs_parse.to_main("hba1c", 39, "mmol/mol"), 5.72, places=2)
        # The same test twice in one report: the two HbA1c rows agree, the one in the main unit stays.
        self.assertNotIn("HbA1c (IFCC)", rows)
        self.assertTrue(all(not row["problems"] for row in rows.values()), rows)

    def test_units_convert_only_where_the_factor_is_fixed(self):
        self.assertAlmostEqual(labs_parse.to_main("glucose", 5.5, "mmol/L"), 99.09, places=2)
        self.assertAlmostEqual(labs_parse.to_main("ldl", 3.0, "mmol/l"), 116.01, places=2)
        self.assertAlmostEqual(labs_parse.to_main("triglycerides", 1.7, "mmol/L"), 150.57, places=2)
        self.assertAlmostEqual(labs_parse.to_main("creatinine", 88.42, "µmol/L"), 1.0, places=4)
        self.assertAlmostEqual(labs_parse.to_main("vitamin_d", 75, "nmol/L"), 30.05, places=2)
        self.assertEqual(labs_parse.to_main("hematocrit", 0.42, "L/L"), 42)
        self.assertEqual(labs_parse.to_main("alt", 30, "UI/L"), 30)
        self.assertEqual(labs_parse.to_main("wbc", 6.1, "x10^3/uL"), 6.1)
        self.assertEqual(labs_parse.to_main("rbc", 4.8, "x10⁶/µL"), 4.8)
        for key, unit in (("glucose", "g/L"), ("tsh", "pmol/L"), ("ferritin", "%"), ("alt", "µkat/L")):
            self.assertIsNone(labs_parse.to_main(key, 1, unit), (key, unit))
        self.assertIn("unit", parse("Glucose    95    g/L    70 - 99")["rows"][0]["problems"])

    def test_values_against_the_lab_range_and_one_sided_results(self):
        self.assertEqual(labs_parse.status(5.6, None, None, 5.2), "high")
        self.assertEqual(labs_parse.status(5.2, None, None, 5.2, high_open=True), "high")
        self.assertEqual(labs_parse.status(5.2, None, None, 5.2), "in")
        self.assertEqual(labs_parse.status(0.9, None, 1.0, None), "low")
        self.assertEqual(labs_parse.status(90, ">", 60, None), "in")
        self.assertEqual(labs_parse.status(0.5, "<", 1, 5), "low")
        self.assertEqual(labs_parse.status(0.5, "<", None, 5), "in")
        self.assertEqual(labs_parse.status(3, None, None, None), "unknown")

    def test_unsure_rows_carry_their_reasons(self):
        result = parse("""Sample date: 03/04/2026
Homocysteine    11.2    umol/L    5.0 - 15.0
Ferritin    41    ug/L    400 - 30
Glucose    5.8    mmol/L    3.9 - 5.5    see note 2""")
        rows = by_name(result)
        self.assertEqual(result["date"], None)  # 03/04 in an English report could be either day first or month first
        self.assertIn("name", rows["Homocysteine"]["problems"])
        self.assertIn("range", rows["Ferritin"]["problems"])
        self.assertIn("leftover", rows["Glucose"]["problems"])
        self.assertTrue(all("date" in row["problems"] for row in rows.values()))
        self.assertEqual(parse("Fecha de extracción: 03/04/2026\nGlucosa    90    mg/dL    70 - 110")["date"], "2026-04-03")
        self.assertEqual(parse("Collected: 25/04/2026\nGlucose    90    mg/dL    70 - 99")["date"], "2026-04-25")
        self.assertEqual(parse("Collected: 12 March 2026\nGlucose    90    mg/dL    70 - 99")["date"], "2026-03-12")
        ocr = labs_parse.parse([{"text": "Collected: 2026-03-02\nGlucose    5.8    mmoVL    3.9- 5.5", "how": "ocr"}], TODAY)
        self.assertEqual((ocr["rows"][0]["unit"], ocr["rows"][0]["problems"]), ("mmol/L", ["ocr"]))

    def test_the_text_the_reader_gives_for_the_demo_reports_reads_whole(self):
        reports = demo_labs.reports(TODAY)
        self.assertEqual(len(reports), 3)
        for name, pdf, pages in reports:
            self.assertTrue(pdf.startswith(b"%PDF-1.4") and b"DEMO" in pdf and "DEMO" in pages[0])
            result = parse(pages[0])
            self.assertTrue(result["date"])
            sure = [row for row in result["rows"] if not row["problems"]]
            self.assertGreaterEqual(len(sure), 12, name)
            self.assertTrue(all(labs_parse.to_main(row["analyte"], row["value"], row["unit"]) is not None for row in sure))


def fake_reader(texts):
    return lambda paths: [{"file": str(path), "pages": [{"text": texts[Path(path).name], "how": "text"}], "error": None} for path in paths]


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.config = Config(self.folder.name)
        self.config.data.update(timezone="Europe/Berlin", language="en")
        self.base = labs.folder(self.config)
        self.base.mkdir(parents=True)
        (self.base / "march.pdf").write_bytes(b"%PDF-1.4 one")
        self.texts = {"march.pdf": "Collection date: 2026-03-02\nGlucose    104    mg/dL    70 - 99\n"
                                   "Homocysteine    11.2    umol/L    5.0 - 15.0\nLp(a)    0.21    g/L    < 0.50"}

    def tearDown(self):
        self.folder.cleanup()

    def scan(self):
        return labs.scan(self.config, read=fake_reader(self.texts), today=TODAY)

    def test_sure_rows_are_results_and_unsure_rows_wait_and_never_show_as_results(self):
        self.assertEqual(self.scan(), {"read": 1, "sure": 1, "queued": 2})
        data = labs.summary(self.config)
        self.assertEqual([row["name"] for row in data["results"]], ["Glucose"])
        glucose = data["results"][0]
        self.assertEqual((glucose["status"], glucose["read_by"], glucose["confirmed"], glucose["file"], glucose["page"]),
                         ("high", "parser", False, "march.pdf", 1))
        self.assertEqual(sorted(item["parsed"]["name"] for item in data["queue"]), ["Homocysteine", "Lp(a)"])
        # The agent's proposal is still not a result.
        item = next(item for item in data["queue"] if item["parsed"]["name"] == "Homocysteine")
        labs.propose(self.config, item["id"], {"name": "Homocysteine", "value": 11.2, "unit": "umol/L", "low": 5, "high": 15,
                                               "date": "2026-03-02"}, today=TODAY)
        self.assertEqual([row["name"] for row in labs.summary(self.config)["results"]], ["Glucose"])
        self.assertEqual((self.config.data_dir / "labs.json").stat().st_mode & 0o777, 0o600)
        # The same file again: nothing is read twice.
        self.assertEqual(self.scan(), {"read": 0, "files": 1})

    def test_confirm_fix_and_skip_keep_where_each_value_came_from(self):
        self.scan()
        queue = {item["parsed"]["name"]: item for item in labs.load(self.config)["queue"]}
        labs.propose(self.config, queue["Homocysteine"]["id"], {"name": "Homocysteine", "value": "11,2", "unit": "umol/L",
                                                                "low": 5, "high": 15, "date": "2026-03-02"}, today=TODAY)
        reply = labs.review(self.config, queue["Homocysteine"]["id"], "confirm", today=TODAY)
        self.assertEqual({key: reply["result"][key] for key in ("value", "read_by", "confirmed", "fixed", "file", "page")},
                         {"value": 11.2, "read_by": "model", "confirmed": True, "fixed": False, "file": "march.pdf", "page": 1})
        reply = labs.review(self.config, queue["Lp(a)"]["id"], "fix", {"value": "0.23"}, today=TODAY)
        self.assertEqual((reply["result"]["value"], reply["result"]["read_by"], reply["result"]["fixed"]), (0.23, "parser", True))
        self.assertEqual(labs.load(self.config)["queue"], [])
        names = [row["name"] for row in labs.summary(self.config)["results"]]
        self.assertEqual(sorted(names), ["Glucose", "Homocysteine", "Lp(a)"])

    def test_skip_and_bad_values_and_a_changed_file(self):
        self.scan()
        queue = labs.load(self.config)["queue"]
        labs.review(self.config, queue[0]["id"], "skip", today=TODAY)
        with self.assertRaises(ValueError):
            labs.review(self.config, queue[1]["id"], "fix", {"date": "2027-01-01"}, today=TODAY)
        with self.assertRaises(ValueError):
            labs.review(self.config, queue[1]["id"], "fix", {"value": "lots"}, today=TODAY)
        with self.assertRaises(KeyError):
            labs.review(self.config, "nothing", "confirm", today=TODAY)
        self.assertEqual(len(labs.load(self.config)["queue"]), 1)
        self.assertEqual(len(labs.summary(self.config)["results"]), 1)
        (self.base / "march.pdf").write_bytes(b"%PDF-1.4 two")
        self.texts["march.pdf"] = "Collection date: 2026-03-02\nGlucose    96    mg/dL    70 - 99"
        self.assertEqual(self.scan(), {"read": 1, "sure": 1, "queued": 0})
        data = labs.load(self.config)
        self.assertEqual(([row["value"] for row in data["results"]], data["queue"], data["skipped"]), ([96], [], []))

    def test_the_agent_can_add_a_row_from_a_file_and_the_reader_may_be_missing(self):
        (self.base / "photo.jpg").write_bytes(b"\xff\xd8 not really")

        def missing(paths):
            raise labs.NeedsTools("swiftc is missing")
        outcome = labs.scan(self.config, read=missing, today=TODAY)
        self.assertEqual(outcome["problem"], "needs_tools")
        files = {item["name"]: item["status"] for item in labs.summary(self.config)["files"]}
        self.assertEqual(files, {"march.pdf": "needs_tools", "photo.jpg": "needs_tools"})
        item = labs.add(self.config, "photo.jpg", 1, {"name": "Ferritin", "value": 41, "unit": "ng/mL", "low": 30, "high": 400,
                                                      "date": "2026-03-02"}, today=TODAY)
        self.assertEqual((item["reasons"], item["proposal"]["analyte"], item["proposal"]["by"]), (["model"], "ferritin", "model"))
        self.assertEqual(labs.summary(self.config)["results"], [])
        with self.assertRaises(FileNotFoundError):
            labs.add(self.config, "../mealth.json", 1, {"name": "x", "value": 1, "date": "2026-03-02"}, today=TODAY)

    def test_the_demo_has_three_reports_trends_and_a_queue_with_one_proposal(self):
        self.config.save()
        count = demo_labs_fill(self.config)
        data = labs.summary(self.config, demo=True)
        self.assertEqual(count, 3)
        self.assertEqual(len([f for f in data["files"] if f["status"] == "read"]), 3)
        series = {}
        for row in data["results"]:
            series.setdefault(row["series"], []).append(row)
        self.assertGreaterEqual(sum(len(rows) >= 3 for rows in series.values()), 8)
        glucose = series["glucose"]
        self.assertEqual({row["main_unit"] for row in glucose}, {"mg/dL"})
        self.assertEqual([row["status"] for row in glucose], ["in", "high", "high"])
        self.assertEqual(len(data["queue"]), 2)
        self.assertEqual(sum(1 for item in data["queue"] if item["proposal"]), 1)
        self.assertEqual(labs.summary(self.config)["results"], [])  # the real data stays empty


@unittest.skipUnless(shutil.which("xcrun") and subprocess.run(["xcrun", "--find", "swiftc"], capture_output=True).returncode == 0
                     and os.environ.get("MEALTH_SKIP_SWIFT") != "1", "swiftc is not on this Mac")
class ReaderTests(unittest.TestCase):
    def test_the_reader_gives_the_demo_pdf_text_as_the_parser_expects_it(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Config(folder)
            config.data.update(timezone="Europe/Berlin", language="en")
            reports = demo_labs.reports(TODAY)
            paths = []
            for name, pdf, _ in reports:
                (Path(folder) / name).write_bytes(pdf)
                paths.append(Path(folder) / name)
            output = labs.read_files(config, paths)
            for (name, _, pages), item in zip(reports, output):
                self.assertIsNone(item["error"])
                self.assertEqual([page["how"] for page in item["pages"]], ["text"])
                self.assertEqual(item["pages"][0]["text"], pages[0], name)


if __name__ == "__main__":
    unittest.main()
