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
Omega-3 Index    11.2    umol/L    5.0 - 15.0
Ferritin    41    ug/L    400 - 30
Glucose    5.8    mmol/L    3.9 - 5.5    see note 2""")
        rows = by_name(result)
        self.assertEqual(result["date"], None)  # 03/04 in an English report could be either day first or month first
        self.assertIn("name", rows["Omega-3 Index"]["problems"])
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
        self.assertEqual(len(reports), 8)
        for name, pdf, pages in reports:
            self.assertTrue(pdf.startswith(b"%PDF-1.4") and b"DEMO" in pdf and "DEMO" in pages[0])
            result = parse(pages[0])
            self.assertTrue(result["date"])
            sure = [row for row in result["rows"] if not row["problems"]]
            self.assertGreaterEqual(len(sure), 10, name)
            self.assertTrue(all(labs_parse.to_main(row["analyte"], row["value"], row["unit"]) is not None
                                for row in sure if row.get("kind") != "text"))


class WordsAndSectionsTests(unittest.TestCase):
    def test_results_in_words_are_kept_as_text_and_flagged_only_by_the_lab_or_its_reference(self):
        rows = by_name(parse("""Collection date: 2026-03-02
HBsAg    Negative    Negative
Anti-HCV    Positive *    Negative
Syphilis antibodies: Non reactive
Comment: negative for the cells looked for
Отрицательно    5
URINALYSIS
Protein    Trace    Negative
Glucose    Negative    Negative
Leukocytes    ++    Negative
Нитриты    не обнаружены
Creatinine    120    mg/dL
COMPLETE BLOOD COUNT
Glucose    92    mg/dL    70 - 99"""))
        self.assertNotIn("Comment", rows)
        hbsag = rows["HBsAg"]
        self.assertEqual((hbsag["kind"], hbsag["text"], hbsag["value"], hbsag["reference"], hbsag["problems"]),
                         ("text", "Negative", None, "Negative", []))
        status = lambda row: labs_parse.text_status(row["text"], row.get("reference"), row.get("flag"))
        self.assertEqual([status(rows[name]) for name in ("HBsAg", "Anti-HCV", "Syphilis antibodies", "Protein", "Leukocytes", "Нитриты")],
                         ["in", "marked", "unknown", "differs", "differs", "unknown"])
        self.assertEqual((rows["Protein"]["analyte"], rows["Нитриты"]["analyte"]), ("urine_protein", "urine_nitrite"))
        # Inside the urine section a plain «Glucose» is urine glucose, and a blood test's name does not count.
        self.assertEqual(rows["Creatinine"]["problems"], ["name"])
        glucose = [row for row in parse("URINALYSIS\nGlucose    Negative    Negative\nCBC\nGlucose    92    mg/dL    70 - 99")["rows"]]
        self.assertEqual([row["analyte"] for row in glucose], ["urine_glucose", "glucose"])

    def test_a_differential_count_in_a_count_unit_is_the_absolute_count(self):
        rows = parse("Date: 2026-03-02\nNeutrophils    55    %    40 - 70\nNeutrophils    3.1    10^9/L    1.8 - 7.7")["rows"]
        rows += parse("Дата: 02.03.2026\nНейтрофилы (абс.)    3,4    10^9/л    1,8 - 7,7")["rows"]
        self.assertEqual([row["analyte"] for row in rows], ["neutrophils", "neutrophils_abs", "neutrophils_abs"])
        self.assertTrue(all(not row["problems"] for row in rows))

    def test_the_table_knows_every_system_in_three_languages(self):
        for name, key in (("Холестерин не-ЛПВП", "non_hdl"), ("Apolipoproteína B", "apob"), ("Липопротеин (а)", "lpa"),
                          ("Fosfatasa alcalina", "alp"), ("Щелочная фосфатаза", "alp"), ("Free T3", "free_t3"),
                          ("Антитела к ТПО", "anti_tpo"), ("Testosterona total", "testosterone"), ("ПСА общий", "psa"),
                          ("Anti-Müllerian hormone", "amh"), ("СОЭ", "esr"), ("Fibrinógeno", "fibrinogen"), ("МНО", "inr"),
                          ("Total IgE", "ige"), ("Calcio", "calcium"), ("Магний", "magnesium"), ("Occult blood (FIT)", "occult_blood"),
                          ("Calprotectina fecal", "calprotectin"), ("Кортизол", "cortisol"), ("Прогестерон", "progesterone")):
            self.assertEqual(labs_parse.analyte(name), key, name)
        self.assertEqual(len(labs_parse.SYSTEMS), 16)
        self.assertTrue({group for group, _, _, _ in labs_parse.ANALYTES.values()} <= set(labs_parse.SYSTEMS))
        self.assertAlmostEqual(labs_parse.to_main("testosterone", 18.5, "nmol/L"), 533.54, places=2)
        self.assertEqual(labs_parse.to_main("fibrinogen", 3.1, "g/L"), 310)
        self.assertIsNone(labs_parse.to_main("insulin", 60, "pmol/L"))


def report(lab, day, rows):
    return f"Laboratory: {lab}\nCollection date: {day}\n" + "\n".join(rows)


class ChangeTests(unittest.TestCase):
    """Further from the lab's range or closer to it: only against the previous result of the same lab and range."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.config = Config(self.folder.name)
        self.config.data.update(timezone="Europe/Berlin", language="en")
        base = labs.folder(self.config)
        base.mkdir(parents=True)
        self.texts = {
            "a1.pdf": report("Lab A", "2026-01-10", ["LDL cholesterol    3.0    mmol/L    < 3.4", "Glucose    5.8    mmol/L    3.9 - 5.5",
                                                     "ALT    52    U/L    0 - 41", "Ferritin    28    ng/mL    30 - 400",
                                                     "TSH    4.5    mIU/L    0.4 - 4.0", "CRP    6.0    mg/L    < 5.0",
                                                     "AST    30    U/L    0 - 40", "Vitamin B12    500    pg/mL    200 - 900"]),
            "b.pdf": report("Lab B", "2026-03-01", ["Glucose    90    mg/dL    70 - 99", "TSH    0.3    mIU/L    0.4 - 4.0"]),
            "a2.pdf": report("Lab A", "2026-06-01", ["LDL cholesterol    3.6    mmol/L    < 3.4", "Glucose    6.1    mmol/L    3.9 - 5.5",
                                                     "ALT    45    U/L    0 - 41", "Ferritin    41    ng/mL    30 - 400",
                                                     "TSH    0.3    mIU/L    0.4 - 4.0", "CRP    6.0    mg/L    < 5.0",
                                                     "AST    31    U/L    0 - 45", "Vitamin B12    520    pg/mL    200 - 900",
                                                     "Total IgE    180    kU/L    < 100"]),
        }
        for name in self.texts:
            (base / name).write_bytes(name.encode())
        labs.scan(self.config, read=fake_reader(self.texts), today=TODAY)
        self.data = labs.summary(self.config)

    def tearDown(self):
        self.folder.cleanup()

    def test_each_result_is_set_against_the_previous_result_of_the_same_lab(self):
        self.assertEqual([day["date"] for day in self.data["days"]], ["2026-06-01", "2026-03-01", "2026-01-10"])
        items = {item["series"]: item for item in self.data["days"][0]["items"]}
        seen = {key: (item["direction"], item["reason"], item["attention"]) for key, item in items.items()}
        self.assertEqual(seen, {
            "ldl": ("further", "left", True), "glucose": ("further", "further", True), "alt": ("closer", "closer", True),
            "ferritin": ("closer", "back", False), "tsh": (None, "crossed", True), "crp": (None, "same", True),
            "ast": (None, "range", False), "vitamin_b12": (None, "bothIn", False), "ige": (None, "first", True)})
        # Glucose of Lab B on 1 March is newer but from another lab: the comparison is with Lab A in January.
        by_id = {row["id"]: row for row in self.data["results"]}
        self.assertEqual(by_id[items["glucose"]["previous"]]["date"], "2026-01-10")
        self.assertEqual(self.data["days"][1]["items"][0]["reason"], "lab")

    def test_topics_group_one_system_and_put_the_most_important_first(self):
        topics = self.data["days"][0]["topics"]
        primary = [(topic["system"], topic["state"], [item["series"] for item in topic["items"]]) for topic in topics["primary"]]
        self.assertEqual(primary, [("lipids", "further", ["ldl"]), ("sugar", "further", ["glucose"])])
        secondary = {topic["system"]: (topic["state"], sorted(item["series"] for item in topic["items"])) for topic in topics["secondary"]}
        self.assertEqual(secondary, {"thyroid": ("outside", ["tsh"]), "inflammation": ("outside", ["crp"]),
                                     "immunity": ("outside", ["ige"]), "liver": ("closer", ["alt"]), "vitamins": ("back", ["ferritin"])})
        # Several tests of one system are one topic.
        items = [{"series": key, "id": key, "previous": "x", "direction": "further", "reason": "left", "attention": True}
                 for key in ("ldl", "cholesterol")]
        grouped = labs.topics(items, {key: {"group": "lipids"} for key in ("ldl", "cholesterol")})
        self.assertEqual([[item["series"] for item in topic["items"]] for topic in grouped["primary"]], [["ldl", "cholesterol"]])

    def test_a_result_in_words_waits_or_counts_like_any_other(self):
        base = labs.folder(self.config)
        (base / "urine.pdf").write_bytes(b"urine")
        self.texts["urine.pdf"] = "Laboratory: Lab A\nCollection date: 2026-06-01\nUrinalysis\nProtein    Trace    Negative\nOmega Word    Positive"
        labs.scan(self.config, read=fake_reader(self.texts), today=TODAY)
        data = labs.summary(self.config)
        protein = next(row for row in data["results"] if row["series"] == "urine_protein")
        self.assertEqual((protein["kind"], protein["text"], protein["status"], protein["group"]), ("text", "Trace", "differs", "urine"))
        item = next(item for item in data["queue"] if item["parsed"]["name"] == "Omega Word")
        reply = labs.review(self.config, item["id"], "fix", {"value": "Negative"}, today=TODAY)
        self.assertEqual((reply["result"]["kind"], reply["result"]["text"], reply["result"]["fixed"]), ("text", "Negative", True))
        with self.assertRaises(ValueError):
            labs.clean({"name": "Glucose", "value": "lots", "date": "2026-06-01"}, TODAY)
        self.assertEqual(labs.clean({"name": "HBsAg", "value": "negativo", "date": "2026-06-01"}, TODAY)["kind"], "text")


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
                                   "Omega-3 Index    11.2    umol/L    5.0 - 15.0\nCopeptin    0.21    g/L    < 0.50"}

    def tearDown(self):
        self.folder.cleanup()

    def scan(self):
        return labs.scan(self.config, read=fake_reader(self.texts), today=TODAY)

    def test_a_value_the_camera_misread_waits_for_the_person_instead_of_vanishing(self):
        (self.base / "scan.jpg").write_bytes(b"\xff\xd8 photo")
        text = ("Collection date: 2026-03-02\nGlucose    91    mg/dL    70-99\nLDL cholesterol    14l H    mg/dL    <130\n"
                "TSH    2.4O    mIU/L    0.40-4.00\nSample date    02/03/2026\nPage    1 of 2")
        read = lambda paths: [{"file": str(p), "pages": [{"text": self.texts.get(Path(p).name, text),
                                                           "how": "text" if Path(p).name in self.texts else "ocr"}], "error": None} for p in paths]
        self.assertFalse([row for row in labs_parse.parse([{"text": text, "how": "text"}], TODAY)["rows"] if row["value"] is None])
        labs.scan(self.config, read=read, today=TODAY)
        data = labs.load(self.config)
        queued = {row["line"].split("    ")[0]: row for row in data["queue"] if row["file"] == "scan.jpg"}
        self.assertEqual(set(queued), {"Glucose", "LDL cholesterol", "TSH"})  # no date or page line taken for a result
        self.assertLessEqual({"ocr", "value"}, set(queued["LDL cholesterol"]["reasons"]))
        self.assertNotIn("value", queued["LDL cholesterol"]["parsed"])
        self.assertFalse([row for row in data["results"] if row["file"] == "scan.jpg"])
        labs.summary(self.config)  # the page still builds with a row that has no value yet
        with self.assertRaises(ValueError):
            labs.review(self.config, queued["TSH"]["id"], "confirm", today=TODAY)  # nothing to confirm without a value
        done = labs.review(self.config, queued["LDL cholesterol"]["id"], "fix", {"value": 141, "unit": "mg/dL", "high": 130, "date": "2026-03-02"},
                           today=TODAY)
        self.assertEqual((done["result"]["value"], done["result"]["confirmed"], done["result"]["fixed"]), (141, True, True))

    def test_sure_rows_are_results_and_unsure_rows_wait_and_never_show_as_results(self):
        self.assertEqual(self.scan(), {"read": 1, "sure": 1, "queued": 2})
        data = labs.summary(self.config)
        self.assertEqual([row["name"] for row in data["results"]], ["Glucose"])
        glucose = data["results"][0]
        self.assertEqual((glucose["status"], glucose["read_by"], glucose["confirmed"], glucose["file"], glucose["page"]),
                         ("high", "parser", False, "march.pdf", 1))
        self.assertEqual(sorted(item["parsed"]["name"] for item in data["queue"]), ["Copeptin", "Omega-3 Index"])
        # The agent's proposal is still not a result.
        item = next(item for item in data["queue"] if item["parsed"]["name"] == "Omega-3 Index")
        labs.propose(self.config, item["id"], {"name": "Omega-3 Index", "value": 11.2, "unit": "umol/L", "low": 5, "high": 15,
                                               "date": "2026-03-02"}, today=TODAY)
        self.assertEqual([row["name"] for row in labs.summary(self.config)["results"]], ["Glucose"])
        self.assertEqual((self.config.data_dir / "labs.json").stat().st_mode & 0o777, 0o600)
        # The same file again: nothing is read twice.
        self.assertEqual(self.scan(), {"read": 0, "files": 1})

    def test_confirm_fix_and_skip_keep_where_each_value_came_from(self):
        self.scan()
        queue = {item["parsed"]["name"]: item for item in labs.load(self.config)["queue"]}
        labs.propose(self.config, queue["Omega-3 Index"]["id"], {"name": "Omega-3 Index", "value": "11,2", "unit": "umol/L",
                                                                "low": 5, "high": 15, "date": "2026-03-02"}, today=TODAY)
        reply = labs.review(self.config, queue["Omega-3 Index"]["id"], "confirm", today=TODAY)
        self.assertEqual({key: reply["result"][key] for key in ("value", "read_by", "confirmed", "fixed", "file", "page")},
                         {"value": 11.2, "read_by": "model", "confirmed": True, "fixed": False, "file": "march.pdf", "page": 1})
        reply = labs.review(self.config, queue["Copeptin"]["id"], "fix", {"value": "0.23"}, today=TODAY)
        self.assertEqual((reply["result"]["value"], reply["result"]["read_by"], reply["result"]["fixed"]), (0.23, "parser", True))
        self.assertEqual(labs.load(self.config)["queue"], [])
        names = [row["name"] for row in labs.summary(self.config)["results"]]
        self.assertEqual(sorted(names), ["Copeptin", "Glucose", "Omega-3 Index"])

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

    def test_the_demo_fills_every_block_of_the_page(self):
        self.config.save()
        count = demo_labs_fill(self.config)
        data = labs.summary(self.config, demo=True)
        self.assertEqual(count, 8)
        self.assertEqual(len([f for f in data["files"] if f["status"] == "read"]), 8)
        series = {}
        for row in data["results"]:
            series.setdefault(row["series"], []).append(row)
        self.assertGreaterEqual(sum(len(rows) >= 3 for rows in series.values()), 8)
        self.assertEqual({row["main_unit"] for row in series["glucose"]}, {"mg/dL"})
        self.assertEqual([row["status"] for row in series["glucose"]], ["in", "in", "in", "in", "high", "high", "high"])
        self.assertGreaterEqual(len({row["group"] for row in data["results"]}), 13)
        self.assertEqual(series["urine_protein"][0]["status"], "differs")
        newest = data["days"][0]
        directions = {item["series"]: item["direction"] for item in newest["items"]}
        self.assertEqual((directions["ldl"], directions["alt"], directions["ferritin"]), ("further", "closer", "closer"))
        self.assertEqual([topic["system"] for topic in newest["topics"]["primary"]], ["lipids", "sugar"])
        self.assertTrue(newest["topics"]["secondary"])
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
