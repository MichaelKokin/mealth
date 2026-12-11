"""Made-up lab reports for the demo person, as real PDF files, so every part of «Labs» has something to show.

Nobody real, no real lab: every page says DEMO in its title and footer. Two reports come from one lab in US units, two
from another lab in SI units (mmol/L, g/L, nmol/L…) with the range before the unit, and a urine and stool report on the
newest date with results in words. The two reports of the second lab can be compared test by test: some results moved
away from the lab's range, some came back to it. Two rows of the newest report have names the parser does not know:
they wait in the review queue, one of them with a proposal as the agent would make it.
"""
from __future__ import annotations

from datetime import date, timedelta

LAB_A = "Northfield Demo Laboratory (made up)"
LAB_B = "Riverside Demo Clinic Lab (made up)"

# days before today, lab, file name, layout, rows: (name, value, unit, range); a row with one cell is a section heading
REPORTS = (
    # three older yearly check-ups at the first lab, so «Overview» has years to draw
    (2180, LAB_A, "2020-demo-northfield-annual.pdf", "us", (
        ("Glucose, fasting", "88", "mg/dL", "70-99"), ("Hemoglobin A1c", "5.2", "%", "4.0-5.6"),
        ("Total cholesterol", "189", "mg/dL", "<200"), ("LDL cholesterol", "112", "mg/dL", "<130"),
        ("HDL cholesterol", "51", "mg/dL", ">40"), ("Triglycerides", "104", "mg/dL", "<150"),
        ("Creatinine", "0.95", "mg/dL", "0.70-1.30"), ("ALT", "27", "U/L", "7-40"), ("AST", "22", "U/L", "8-40"),
        ("Hemoglobin", "14.9", "g/dL", "13.5-17.5"), ("Ferritin", "112", "ng/mL", "30-400"),
        ("Vitamin D, 25-OH", "26 L", "ng/mL", "30-100"), ("TSH", "1.9", "mIU/L", "0.40-4.00"))),
    (1460, LAB_A, "2022-demo-northfield-annual.pdf", "us", (
        ("Glucose, fasting", "90", "mg/dL", "70-99"), ("Hemoglobin A1c", "5.3", "%", "4.0-5.6"),
        ("Total cholesterol", "203 H", "mg/dL", "<200"), ("LDL cholesterol", "126", "mg/dL", "<130"),
        ("HDL cholesterol", "49", "mg/dL", ">40"), ("Triglycerides", "138", "mg/dL", "<150"),
        ("Creatinine", "0.97", "mg/dL", "0.70-1.30"), ("ALT", "36", "U/L", "7-40"), ("AST", "25", "U/L", "8-40"),
        ("Hemoglobin", "14.7", "g/dL", "13.5-17.5"), ("Ferritin", "96", "ng/mL", "30-400"),
        ("Vitamin D, 25-OH", "29 L", "ng/mL", "30-100"), ("TSH", "2.0", "mIU/L", "0.40-4.00"))),
    (800, LAB_A, "2024-demo-northfield-annual.pdf", "us", (
        ("Glucose, fasting", "95", "mg/dL", "70-99"), ("Hemoglobin A1c", "5.4", "%", "4.0-5.6"),
        ("Total cholesterol", "207 H", "mg/dL", "<200"), ("LDL cholesterol", "134 H", "mg/dL", "<130"),
        ("HDL cholesterol", "47", "mg/dL", ">40"), ("Triglycerides", "126", "mg/dL", "<150"),
        ("Creatinine", "1.00", "mg/dL", "0.70-1.30"), ("ALT", "42 H", "U/L", "7-40"), ("AST", "26", "U/L", "8-40"),
        ("Hemoglobin", "14.6", "g/dL", "13.5-17.5"), ("Ferritin", "79", "ng/mL", "30-400"),
        ("Vitamin D, 25-OH", "31", "ng/mL", "30-100"), ("TSH", "2.3", "mIU/L", "0.40-4.00"))),
    (430, LAB_A, "2025-demo-northfield-checkup.pdf", "us", (
        ("Glucose, fasting", "92", "mg/dL", "70-99"), ("Hemoglobin A1c", "5.4", "%", "4.0-5.6"),
        ("Total cholesterol", "212 H", "mg/dL", "<200"), ("LDL cholesterol", "138 H", "mg/dL", "<130"),
        ("HDL cholesterol", "48", "mg/dL", ">40"), ("Triglycerides", "130", "mg/dL", "<150"),
        ("Creatinine", "0.98", "mg/dL", "0.70-1.30"), ("eGFR", ">90", "mL/min/1.73m2", ">60"),
        ("ALT", "34", "U/L", "7-40"), ("AST", "24", "U/L", "8-40"),
        ("Hemoglobin", "14.6", "g/dL", "13.5-17.5"), ("WBC", "6.1", "x10^3/uL", "4.0-11.0"),
        ("Platelets", "245", "x10^3/uL", "150-400"), ("Ferritin", "85", "ng/mL", "30-400"),
        ("Vitamin D, 25-OH", "22 L", "ng/mL", "30-100"), ("TSH", "2.1", "mIU/L", "0.40-4.00"),
        ("C-reactive protein", "1.2", "mg/L", "<5.0"), ("Vitamin B12", "410", "pg/mL", "200-900"))),
    (300, LAB_A, "2025-demo-northfield-follow-up.pdf", "us", (
        ("Glucose, fasting", "101 H", "mg/dL", "70-99"), ("Hemoglobin A1c", "5.6", "%", "4.0-5.6"),
        ("Total cholesterol", "198", "mg/dL", "<200"), ("LDL cholesterol", "124", "mg/dL", "<130"),
        ("HDL cholesterol", "52", "mg/dL", ">40"), ("Triglycerides", "110", "mg/dL", "<150"),
        ("ALT", "45 H", "U/L", "7-40"), ("AST", "27", "U/L", "8-40"),
        ("Ferritin", "60", "ng/mL", "30-400"), ("Vitamin D, 25-OH", "34", "ng/mL", "30-100"),
        ("TSH", "2.6", "mIU/L", "0.40-4.00"), ("C-reactive protein", "0.8", "mg/L", "<5.0"))),
    (120, LAB_B, "2026-demo-riverside-blood-test.pdf", "si", (
        ("Glucose", "5.8 *", "mmol/L", "3.9 - 5.5"), ("HbA1c (IFCC)", "37", "mmol/mol", "20 - 42"),
        ("Cholesterol, total", "4.9", "mmol/L", "< 5.2"), ("LDL-C", "3.0", "mmol/L", "< 3.4"),
        ("HDL-C", "1.3", "mmol/L", "> 1.0"), ("Triglycerides", "1.2", "mmol/L", "< 1.7"),
        ("Creatinine", "90", "umol/L", "62 - 106"), ("eGFR", "90", "mL/min/1.73m2", "> 60"),
        ("ALT", "52 *", "U/L", "0 - 41"), ("AST", "29", "U/L", "0 - 40"),
        ("Haemoglobin", "143", "g/L", "130 - 170"), ("WBC", "6.0", "10^9/L", "4.0 - 10.0"),
        ("Platelets", "241", "10^9/L", "150 - 400"), ("Ferritin", "28 *", "ug/L", "30 - 400"),
        ("25-OH Vitamin D", "62 *", "nmol/L", "75 - 250"), ("TSH", "2.2", "mIU/L", "0.27 - 4.20"),
        ("CRP", "1.1", "mg/L", "< 5.0"), ("Vitamin B12", "330", "pmol/L", "145 - 569"),
        ("Homocysteine", "10.4", "umol/L", "5.0 - 15.0"))),
    (25, LAB_B, "2026-demo-riverside-full-panel.pdf", "si", (
        ("Glucose", "6.0 *", "mmol/L", "3.9 - 5.5"), ("HbA1c (IFCC)", "39", "mmol/mol", "20 - 42"),
        ("Insulin", "9.8", "uIU/mL", "2.6 - 24.9"), ("Cholesterol, total", "5.4 *", "mmol/L", "< 5.2"),
        ("LDL-C", "3.6 *", "mmol/L", "< 3.4"), ("HDL-C", "1.4", "mmol/L", "> 1.0"),
        ("Triglycerides", "1.3", "mmol/L", "< 1.7"), ("Lp(a)", "0.21", "g/L", "< 0.50"),
        ("Creatinine", "88", "umol/L", "62 - 106"), ("eGFR", "92", "mL/min/1.73m2", "> 60"),
        ("Urea", "5.1", "mmol/L", "2.5 - 7.5"), ("Calcium", "2.38", "mmol/L", "2.15 - 2.55"),
        ("Magnesium", "0.86", "mmol/L", "0.70 - 1.00"), ("Potassium", "4.3", "mmol/L", "3.5 - 5.1"),
        ("ALT", "44 *", "U/L", "0 - 41"), ("AST", "26", "U/L", "0 - 40"), ("GGT", "28", "U/L", "0 - 60"),
        ("Haemoglobin", "141", "g/L", "130 - 170"), ("WBC", "5.8", "10^9/L", "4.0 - 10.0"),
        ("Neutrophils", "3.1", "10^9/L", "1.8 - 7.7"), ("Lymphocytes", "1.9", "10^9/L", "1.0 - 4.8"),
        ("Platelets", "238", "10^9/L", "150 - 400"), ("Ferritin", "41", "ug/L", "30 - 400"),
        ("25-OH Vitamin D", "78", "nmol/L", "75 - 250"), ("Vitamin B12", "310", "pmol/L", "145 - 569"),
        ("TSH", "2.4", "mIU/L", "0.27 - 4.20"), ("Free T4", "15.2", "pmol/L", "12.0 - 22.0"),
        ("Cortisol", "410", "nmol/L", "138 - 635"), ("Testosterone", "18.5", "nmol/L", "8.6 - 29.0"),
        ("PSA", "0.8", "ug/L", "< 4.0"), ("CRP", "2.6", "mg/L", "< 5.0"), ("Homocysteine", "11.2", "umol/L", "5.0 - 15.0"),
        ("INR", "1.0", "", "0.8 - 1.2"), ("Fibrinogen", "3.1", "g/L", "2.0 - 4.0"), ("Total IgE", "180 *", "kU/L", "< 100"),
        ("Omega-3 Index", "5.1", "%", "4.0 - 8.0"), ("Copeptin", "6.1", "pmol/L", "< 11.3"))),
    (25, LAB_B, "2026-demo-riverside-urine-stool.pdf", "si", (
        ("Urinalysis",), ("pH", "6.0", "", "5.0 - 8.0"), ("Specific gravity", "1.020", "", "1.005 - 1.030"),
        ("Protein", "Trace", "", "Negative"), ("Glucose", "Negative", "", "Negative"), ("Ketones", "Negative", "", "Negative"),
        ("Blood", "Negative", "", "Negative"), ("Leukocytes", "Negative", "", "Negative"), ("Nitrite", "Negative", "", "Negative"),
        ("Stool",), ("Occult blood (FIT)", "Negative", "", "Negative"), ("Calprotectin", "32", "ug/g", "< 50"))),
)
# What the agent proposes for the first unknown row, as `mealth labs propose` would store it.
PROPOSAL = {"line_starts": "Omega-3 Index", "name": "Omega-3 Index", "value": 5.1, "unit": "%", "low": 4.0, "high": 8.0}
COLUMNS = {"us": (("Test", 56), ("Result", 250), ("Units", 330), ("Reference range", 430)),
           "si": (("Analysis", 56), ("Result", 250), ("Reference", 330), ("Unit", 450))}


def reports(today: date) -> list:
    """[(file name, PDF bytes, [page text])]: the text is what the reader gives for the page, column gaps as 4 spaces."""
    out = []
    for days, lab, name, style, rows in REPORTS:
        day = today - timedelta(days=days)
        stamp = day.strftime("%d/%m/%Y") if style == "si" else day.isoformat()
        head = [(56, 790, 15, f"{lab} - DEMO report"), (56, 770, 9, "Patient: Alex Rowan (made-up demo person)"),
                (56, 756, 9, f"Laboratory: {lab}"),
                (56, 742, 9, f"{'Sample date' if style == 'si' else 'Collection date'}: {stamp}")]
        cells = [(x, 712, 9, title) for title, x in COLUMNS[style]]
        step = 17 if len(rows) <= 30 else 15
        for index, row in enumerate(rows):
            y = 694 - index * step
            if len(row) == 1:
                cells.append((56, y, 11, row[0]))
                continue
            test, value, unit, reference = row
            order = (test, value, unit, reference) if style == "us" else (test, value, reference, unit)
            cells += [(x, y, 10, text) for (_, x), text in zip(COLUMNS[style], order) if text]
        foot = [(56, 60, 8, "DEMO DATA - not a measurement, not a real person, not a real laboratory."),
                (56, 48, 8, "Made by MEALTH to show the Labs page.")]
        items = head + cells + foot
        out.append((name, pdf(items, title=f"{lab} - DEMO"), [page_text(items)]))
    return out


def page_text(items) -> str:
    lines = {}
    for x, y, _size, text in items:
        lines.setdefault(y, []).append((x, text))
    return "\n".join("    ".join(text for _, text in sorted(cells)) for _, cells in sorted(lines.items(), reverse=True))


def pdf(items, title: str = "DEMO") -> bytes:
    """A one-page PDF with Helvetica text at the given places: enough for a lab report, no library needed."""
    def escape(text: str) -> str:
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = "\n".join(f"BT /F1 {size} Tf {x} {y} Td ({escape(text)}) Tj ET" for x, y, size, text in items).encode("cp1252")
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
               b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
               b"<< /Title (" + escape(title).encode("cp1252") + b") /Producer (MEALTH demo) >>"]
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    start = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R /Info 6 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, start)
    return bytes(out)
