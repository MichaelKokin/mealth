"""Lab report text → rows of test name, value, unit and the lab's reference range, from any lab and layout.

The parser reads what it is sure of and hands the rest to the review queue (labs.py): an unknown test name, a unit it
cannot place, a range it cannot read, a test printed twice, a page read by text recognition, a report without a clear
date. Nothing is guessed: a row is "sure" only when its name is in the table below, its unit is one the table knows for
that test and nothing is left over on the line.

Names are matched in English, Russian and Spanish. Values keep the unit the lab printed; a value in another unit is
converted to the test's main unit only where the factor is fixed (mmol/L ↔ mg/dL for glucose and the lipids, µmol/L for
creatinine, g/L for haemoglobin…), so one test can be followed across labs. The lab's range is converted with it.
Sources for the factors: the Labcorp and AMA SI conversion tables; HbA1c by the NGSP/IFCC master equation.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date

# key: (group, main unit, {unit: factor or (factor, offset)} — the main unit itself is 1, names in en / ru / es)
ANALYTES = {
    "glucose": ("metabolic", "mg/dL", {"mmol/l": 18.016},
                ("glucose", "fasting glucose", "glucose fasting", "blood glucose", "plasma glucose", "fasting plasma glucose",
                 "глюкоза", "глюкоза натощак", "глюкоза крови", "глюкоза в крови",
                 "glucosa", "glucosa basal", "glucemia", "glucemia basal", "glucosa en ayunas")),
    "hba1c": ("metabolic", "%", {"mmol/mol": (0.09148, 2.152)},
              ("hba1c", "hemoglobin a1c", "haemoglobin a1c", "glycated hemoglobin", "glycated haemoglobin", "glycohemoglobin",
               "a1c", "hba1c ngsp", "hba1c ifcc", "гликированный гемоглобин", "гликозилированный гемоглобин",
               "hemoglobina glicada", "hemoglobina glicosilada", "hemoglobina a1c")),
    "cholesterol": ("lipids", "mg/dL", {"mmol/l": 38.67},
                    ("total cholesterol", "cholesterol total", "cholesterol", "общий холестерин", "холестерин общий",
                     "холестерин", "colesterol total", "colesterol")),
    "ldl": ("lipids", "mg/dL", {"mmol/l": 38.67},
            ("ldl", "ldl cholesterol", "ldl c", "cholesterol ldl", "ldl calculated", "холестерин лпнп", "лпнп",
             "холестерин липопротеинов низкой плотности", "colesterol ldl", "ldl colesterol", "c ldl", "colesterol ldl c")),
    "hdl": ("lipids", "mg/dL", {"mmol/l": 38.67},
            ("hdl", "hdl cholesterol", "hdl c", "cholesterol hdl", "холестерин лпвп", "лпвп",
             "холестерин липопротеинов высокой плотности", "colesterol hdl", "hdl colesterol", "c hdl", "colesterol hdl c")),
    "triglycerides": ("lipids", "mg/dL", {"mmol/l": 88.57},
                      ("triglycerides", "triglyceride", "триглицериды", "trigliceridos", "triglicerido")),
    "creatinine": ("kidney", "mg/dL", {"umol/l": 1 / 88.42},
                   ("creatinine", "creatinine serum", "креатинин", "creatinina", "creatinina serica")),
    "egfr": ("kidney", "mL/min/1.73m²", {},
             ("egfr", "estimated gfr", "gfr", "egfr ckd epi", "скф", "рскф", "скф ckd epi",
              "filtrado glomerular", "filtrado glomerular estimado", "fge", "tfg", "tfge")),
    "uric_acid": ("kidney", "mg/dL", {"umol/l": 1 / 59.48},
                  ("uric acid", "urate", "мочевая кислота", "acido urico")),
    "alt": ("liver", "U/L", {},
            ("alt", "alat", "sgpt", "gpt", "alanine aminotransferase", "alt gpt", "gpt alt", "алт", "аланинаминотрансфераза",
             "alanina aminotransferasa", "transaminasa gpt")),
    "ast": ("liver", "U/L", {},
            ("ast", "asat", "sgot", "got", "aspartate aminotransferase", "ast got", "got ast", "аст", "аспартатаминотрансфераза",
             "aspartato aminotransferasa", "transaminasa got")),
    "ggt": ("liver", "U/L", {},
            ("ggt", "gamma gt", "gamma glutamyl transferase", "gamma glutamyltransferase", "ггт", "гамма гт",
             "гамма глутамилтрансфераза", "gamma glutamil transferasa")),
    "bilirubin": ("liver", "mg/dL", {"umol/l": 1 / 17.1},
                  ("total bilirubin", "bilirubin total", "bilirubin", "билирубин общий", "общий билирубин", "билирубин",
                   "bilirrubina total", "bilirrubina")),
    "hemoglobin": ("blood", "g/dL", {"g/l": 0.1},
                   ("hemoglobin", "haemoglobin", "hgb", "hb", "гемоглобин", "hemoglobina")),
    "hematocrit": ("blood", "%", {"l/l": 100},
                   ("hematocrit", "haematocrit", "hct", "гематокрит", "hematocrito")),
    "rbc": ("blood", "10¹²/L", {},
            ("rbc", "red blood cells", "red blood cell count", "red cell count", "erythrocytes", "эритроциты",
             "hematies", "eritrocitos", "recuento de hematies")),
    "wbc": ("blood", "10⁹/L", {},
            ("wbc", "white blood cells", "white blood cell count", "white cell count", "leukocytes", "leucocytes",
             "лейкоциты", "leucocitos", "recuento de leucocitos")),
    "platelets": ("blood", "10⁹/L", {},
                  ("platelets", "platelet count", "plt", "thrombocytes", "тромбоциты", "plaquetas", "recuento de plaquetas")),
    "mcv": ("blood", "fL", {"um3": 1},
            ("mcv", "mean corpuscular volume", "средний объем эритроцита", "vcm", "volumen corpuscular medio")),
    "ferritin": ("iron", "ng/mL", {"ug/l": 1},
                 ("ferritin", "ферритин", "ferritina")),
    "iron": ("iron", "µg/dL", {"umol/l": 5.585},
             ("iron", "serum iron", "iron serum", "железо", "железо сывороточное", "сывороточное железо", "hierro",
              "hierro serico")),
    "vitamin_d": ("vitamins", "ng/mL", {"nmol/l": 1 / 2.496},
                  ("vitamin d", "vitamin d 25 oh", "25 oh vitamin d", "25 hydroxyvitamin d", "25 hydroxy vitamin d",
                   "25 oh d", "vitamin d total", "витамин d", "витамин d 25 oh", "25 oh витамин d", "25 гидроксивитамин d",
                   "25 он витамин d", "vitamina d", "vitamina d 25 oh", "25 oh vitamina d", "25 hidroxivitamina d")),
    "vitamin_b12": ("vitamins", "pg/mL", {"pmol/l": 1.355},
                    ("vitamin b12", "b12", "cobalamin", "cyanocobalamin", "витамин b12", "в12", "цианокобаламин",
                     "vitamina b12", "cobalamina")),
    "folate": ("vitamins", "ng/mL", {"nmol/l": 1 / 2.266},
               ("folate", "folic acid", "serum folate", "фолиевая кислота", "фолаты", "acido folico", "folato")),
    "tsh": ("thyroid", "mIU/L", {"uiu/ml": 1, "mu/l": 1, "uu/ml": 1},
            ("tsh", "thyrotropin", "thyroid stimulating hormone", "ттг", "тиреотропный гормон", "tirotropina",
             "hormona estimulante del tiroides")),
    "free_t4": ("thyroid", "ng/dL", {"pmol/l": 0.0777},
                ("free t4", "t4 free", "ft4", "free thyroxine", "thyroxine free", "т4 свободный", "свободный т4", "т4 св",
                 "t4 libre", "tiroxina libre")),
    "crp": ("inflammation", "mg/L", {"mg/dl": 10},
            ("crp", "c reactive protein", "hs crp", "high sensitivity crp", "срб", "с реактивный белок", "c реактивный белок",
             "pcr", "proteina c reactiva")),
    "sodium": ("electrolytes", "mmol/L", {"meq/l": 1}, ("sodium", "na", "натрий", "sodio")),
    "potassium": ("electrolytes", "mmol/L", {"meq/l": 1}, ("potassium", "k", "калий", "potasio")),
}
GROUPS = ("metabolic", "lipids", "kidney", "liver", "blood", "iron", "vitamins", "thyroid", "inflammation", "electrolytes", "other")

NUM = r"\d+(?:[.,]\d+)*"
SEP = r"(?:-|to|a|до|hasta|\.\.|…)"
BETWEEN = re.compile(rf"[\[(]?\s*(?:от\s+|de\s+|from\s+)?(?P<low>{NUM})\s*{SEP}\s*(?P<high>{NUM})\s*[\])]?", re.I)
BELOW = re.compile(rf"[\[(]?\s*(?P<op><=|≤|<|up to|less than|below|до|менее|меньше|hasta|menor de|inferior a)\s*(?P<num>{NUM})\s*[\])]?", re.I)
ABOVE = re.compile(rf"[\[(]?\s*(?P<op>>=|≥|>|above|more than|over|от|более|больше|mayor de|superior a)\s*(?P<num>{NUM})\s*[\])]?", re.I)
ROW = re.compile(rf"^(?P<name>.*?[^\W\d_].*?)[\s.:…]+(?P<op><=|>=|[<>≤≥])?\s*(?P<num>{NUM})(?=\s|$|\*)(?P<rest>.*)$")
FLAG = re.compile(r"^\s*(?:\*+|↑|↓|\(?[HL]\)?|high|low|alto|bajo|alta|baja|выше|ниже|повышен[оа]?|понижен[оа]?)(?=\s|$)", re.I)
UNIT_WORD = re.compile(r"^[^\W\d_]?[\w%µμ°^/*×.·\-+³⁶⁹¹²⁰ ]*$")
MONTHS = {**{name: n for n, names in enumerate((
    ("january", "jan", "enero", "ene", "января", "январь"), ("february", "feb", "febrero", "февраля", "февраль"),
    ("march", "mar", "marzo", "марта", "март"), ("april", "apr", "abril", "abr", "апреля", "апрель"),
    ("may", "mayo", "мая", "май"), ("june", "jun", "junio", "июня", "июнь"), ("july", "jul", "julio", "июля", "июль"),
    ("august", "aug", "agosto", "ago", "августа", "август"), ("september", "sep", "sept", "septiembre", "сентября", "сентябрь"),
    ("october", "oct", "octubre", "октября", "октябрь"), ("november", "nov", "noviembre", "ноября", "ноябрь"),
    ("december", "dec", "diciembre", "dic", "декабря", "декабрь")), 1) for name in names}}
# Where a report keeps its date, best first: when the sample was taken, then when it was received or reported.
DATE_LABELS = (
    r"collection date|date collected|date of collection|collected(?: on)?|sample date|specimen date|date of sample|"
    r"fecha de (?:toma|extraccion|obtencion)(?: de (?:la )?muestra)?|fecha (?:toma|extraccion|muestra)|fecha de (?:la )?muestra|"
    r"дата взятия(?: биоматериала| образца| материала)?|дата забора(?: биоматериала| материала)?|взятие биоматериала",
    r"report date|date reported|reported(?: on)?|date received|received(?: on)?|result date|"
    r"fecha (?:de )?(?:informe|emision|recepcion|validacion|resultado)|"
    r"дата (?:выдачи|поступления|исследования|анализа|готовности)(?: результата)?",
    r"date|fecha|дата",
)
NOT_REPORT_DATE = re.compile(r"birth|dob\b|nacimiento|f\.? ?nac|рождени|edad|age\b|возраст", re.I)
CYRILLIC = re.compile(r"[а-яё]", re.I)
SPANISH = re.compile(r"[ñáéíóú¿¡]|\b(?:fecha|resultado|valores|referencia|unidades|paciente)\b", re.I)


def fold(text: str) -> str:
    """Lower case, no accents, «ё» as «е», punctuation as spaces: how names are compared."""
    text = unicodedata.normalize("NFKD", text.casefold().replace("ё", "е"))
    text = "".join(c for c in text if not unicodedata.combining(c) or c == "̆")
    text = unicodedata.normalize("NFC", text)
    return " ".join(re.sub(r"[^\w%]+", " ", text).split())


SYNONYMS = {fold(name): key for key, (_, _, _, names) in ANALYTES.items() for name in names}
# A name may end with the sample or the method in brackets or after a comma: «Glucose (serum)», «Glucosa, suero».
TRAILING = re.compile(r"\s*(?:\([^)]*\)|\[[^\]]*\]|,\s*(?:serum|plasma|blood|suero|plasma|sangre|сыворотка|кровь|"
                      r"в сыворотке|в крови|calculated|calculado|расч[её]тн\w*))\s*$", re.I)
QUALIFIERS = re.compile(r"\b(?:serum|plasma|in serum|en suero|en sangre|в сыворотке|в крови|сыворотки)\b", re.I)


def analyte(name: str) -> str | None:
    """The canonical test for a printed name, or None when the table does not know it."""
    tried = name.strip()
    for _ in range(3):
        key = SYNONYMS.get(fold(tried))
        if key:
            return key
        shorter = TRAILING.sub("", tried)
        if shorter == tried:
            break
        tried = shorter
    return SYNONYMS.get(fold(QUALIFIERS.sub(" ", tried)))


# ---------- units ----------

CYRILLIC_UNITS = (("мкмоль", "umol"), ("ммоль", "mmol"), ("нмоль", "nmol"), ("пмоль", "pmol"), ("моль", "mol"),
                  ("мкме", "uiu"), ("мме", "miu"), ("мкг", "ug"), ("мг", "mg"), ("нг", "ng"), ("пг", "pg"), ("мкл", "ul"),
                  ("мл", "ml"), ("дл", "dl"), ("фл", "fl"), ("мин", "min"), ("ед", "u"), ("ме", "iu"), ("г", "g"), ("л", "l"),
                  ("м", "m"))
COUNT = re.compile(r"^(?:x|×|\*)?10(?:\^|\*|e)?(?P<power>\d{1,2}|[⁰¹²³⁴⁵⁶⁷⁸⁹]+)/(?P<volume>l|ul|mm3)$")
SUPERSCRIPT = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
MAIN_UNITS = {"mg/dl": "mg/dL", "%": "%", "mmol/l": "mmol/L", "u/l": "U/L", "g/dl": "g/dL", "fl": "fL", "ng/ml": "ng/mL",
              "ug/dl": "µg/dL", "pg/ml": "pg/mL", "miu/l": "mIU/L", "ng/dl": "ng/dL", "mg/l": "mg/L",
              "ml/min/1.73m2": "mL/min/1.73m²"}


def unit_key(unit: str) -> str:
    """One spelling per unit: «ммоль/л», «mmol/L» and «mmol / l» are the same; «IU/L», «UI/L» and «U/L» too."""
    text = unicodedata.normalize("NFKC", unit).casefold().replace("µ", "u").replace("μ", "u").replace("mc", "u")
    text = re.sub(r"\s+", "", text).replace(",", ".").replace("²", "2").replace("³", "3")
    for cyrillic, latin in CYRILLIC_UNITS:
        text = text.replace(cyrillic, latin)
    text = re.sub(r"^(?:iu|ui)/", "u/", text)
    text = text.replace("cells/", "/").replace("/cumm", "/mm3")
    if text in ("ml/min/1.73m2", "ml/min/1.73", "ml/min"):
        return "ml/min/1.73m2"
    return text


def count_factor(key: str) -> float | None:
    """A count unit (10^9/L, x10³/µL, /mm³…) as a factor to cells per litre."""
    match = COUNT.match(key)
    if match:
        power = int(match["power"].translate(SUPERSCRIPT))
        return 10 ** power * (1e6 if match["volume"] in ("ul", "mm3") else 1)
    if key in ("/ul", "/mm3"):
        return 1e6
    return None


def to_main(key: str, value: float | None, unit: str) -> float | None:
    """The value in the test's main unit, or None when the unit is not one this test can be converted from."""
    if value is None:
        return None
    _, main, factors, _ = ANALYTES[key]
    have = unit_key(unit)
    if have == unit_key(main):
        return value
    if main.startswith("10"):
        per_litre, wanted = count_factor(have), (1e12 if main.startswith("10¹²") else 1e9)
        return None if per_litre is None else round(value * per_litre / wanted, 6)
    factor = factors.get(have)
    if factor is None:
        return None
    if isinstance(factor, tuple):
        return round(value * factor[0] + factor[1], 4)
    return round(value * factor, 6)


def known_unit(key: str) -> bool:
    return bool(key) and (key in MAIN_UNITS or count_factor(key) is not None
                          or any(key in factors for _, _, factors, _ in ANALYTES.values()))


# ---------- numbers, ranges, dates ----------

def comma_decimal(text: str) -> bool:
    """Whether this report writes 5,4 for five point four: more numbers with a decimal comma than a decimal point."""
    commas = len(re.findall(r"\d,\d{1,2}(?!\d)", text)) + len(re.findall(r"\d,\d{4,}", text))
    points = len(re.findall(r"\d\.\d{1,2}(?![.\d])", text)) + len(re.findall(r"\d\.\d{4,}", text))  # «250.000» counts for neither
    return commas > points


def number(text: str, commas: bool) -> float | None:
    """A printed number: «5,4» and «5.4» when the report uses that comma, «250,000» as thousands when it does not."""
    if text.count(".") + text.count(",") > 1:
        if not commas and re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", text):
            return float(text.replace(",", ""))
        if commas and re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", text):  # «250.000» in a report with decimal commas
            return float(text.replace(".", "").replace(",", "."))
        return None  # a date or a code, not a value
    if commas:
        if re.fullmatch(r"\d{1,3}\.\d{3}", text):
            return float(text.replace(".", ""))
        return float(text.replace(",", "."))
    if re.fullmatch(r"\d{1,3},\d{3}", text):
        return float(text.replace(",", ""))
    return float(text.replace(",", "."))


def reference(text: str, commas: bool) -> tuple[dict | None, str]:
    """The lab's range in the rest of a line → ({low, high, low_open, high_open, printed}, the rest without it)."""
    for pattern in (BETWEEN, BELOW, ABOVE):
        match = pattern.search(text)
        if not match:
            continue
        printed = match.group(0).strip()
        rest = (text[:match.start()] + " " + text[match.end():]).strip()
        if pattern is BETWEEN:
            low, high = number(match["low"], commas), number(match["high"], commas)
            if low is None or high is None or low > high:
                return {"bad": True, "printed": printed}, rest
            return {"low": low, "high": high, "printed": printed}, rest
        value = number(match["num"], commas)
        if value is None:
            return {"bad": True, "printed": printed}, rest
        op = match["op"].casefold()
        if pattern is BELOW:
            return {"low": None, "high": value, "high_open": op in ("<", "less than", "below", "менее", "меньше", "menor de",
                                                                      "inferior a"), "printed": printed}, rest
        return {"low": value, "high": None, "low_open": op in (">", "above", "more than", "over", "более", "больше",
                                                               "mayor de", "superior a"), "printed": printed}, rest
    return None, text


def report_date(text: str, today: date | None = None) -> tuple[str | None, str]:
    """The report's date and how it was found: «collected», «reported», «date», or (None, why not)."""
    today = today or date.today()
    folded = "\n".join(fold_keep_digits(line) for line in text.splitlines())
    us_like = not CYRILLIC.search(text) and not SPANISH.search(text)
    for basis, labels in zip(("collected", "reported", "date"), DATE_LABELS):
        found = set()
        unsure = False
        for line in folded.splitlines():
            for match in re.finditer(rf"\b(?:{labels})\b\s*[:#]?\s*(?P<rest>.{{0,40}})", line):
                if NOT_REPORT_DATE.search(line[max(0, match.start() - 25):match.start() + len(match.group(0)) - len(match["rest"])]):
                    continue
                day, ambiguous = parse_date(match["rest"], us_like)
                if day and day <= today.isoformat() and day >= "1950-01-01":
                    found.add(day)
                    unsure = unsure or ambiguous
        if len(found) == 1:
            return (None, "ambiguous") if unsure else (found.pop(), basis)
        if len(found) > 1:
            return None, "several"
    return None, "none"


def fold_keep_digits(line: str) -> str:
    text = unicodedata.normalize("NFKD", line.casefold().replace("ё", "е"))
    return "".join(c for c in text if not unicodedata.combining(c))


def parse_date(text: str, us_like: bool) -> tuple[str | None, bool]:
    """The first date at the start of text → (ISO day, whether day and month could be swapped)."""
    text = text.strip()
    if match := re.match(r"(\d{4})[-./](\d{1,2})[-./](\d{1,2})\b", text):
        return checked(int(match[1]), int(match[2]), int(match[3])), False
    if match := re.match(r"(\d{1,2})([./-])(\d{1,2})\2(\d{4}|\d{2})\b", text):
        first, second, year = int(match[1]), int(match[3]), int(match[4])
        year += 2000 if year < 100 else 0
        if match[2] == "/" and us_like and first <= 12 and second <= 12 and first != second:
            return checked(year, second, first), True
        if match[2] == "/" and us_like and second > 12:
            return checked(year, first, second), False
        return checked(year, second, first), False
    if match := re.match(r"(\d{1,2})\s*(?:de\s+)?([^\W\d_]+)\.?\s*(?:de\s+)?(\d{4})", text):
        month = MONTHS.get(match[2])
        return (checked(int(match[3]), month, int(match[1])) if month else None), False
    if match := re.match(r"([^\W\d_]+)\.?\s+(\d{1,2}),?\s+(\d{4})", text):
        month = MONTHS.get(match[1])
        return (checked(int(match[3]), month, int(match[2])) if month else None), False
    return None, False


def checked(year: int, month: int, day: int) -> str | None:
    try:
        return date(year, month, day).isoformat()
    except (ValueError, TypeError):
        return None


def lab_name(text: str) -> str | None:
    match = re.search(r"(?im)^\s*(?:laboratory|laboratorio|лаборатория)\s*:\s*(.{2,70}?)\s*$", text)
    return match[1].strip() if match else None


# ---------- rows ----------

OCR_UNIT_FIXES = ((r"oV(?=L|mol)", "ol/"), (r"lI?L$", "l/L"), (r"(?<=[gG])l(?=L$)", "/"), (r"(?<=[a-z])ll(?=L$)", "l/"))


def read_line(line: str, commas: bool, ocr: bool = False) -> dict | None:
    """One line → {name, value, op, printed, unit, low, high, …, problems: [...]} or None when it is no result row."""
    clean = (line.replace(" ", " ").replace("–", "-").replace("—", "-").replace("−", "-")
             .replace("‒", "-").strip(" \t|"))
    columns = re.split(r"\s{3,}|\t", clean)
    if len(columns) >= 2 and re.search(r"[^\W\d_]", columns[0]) and re.match(r"\s*(?:<=|>=|[<>≤≥])?\s*\d", columns[1]):
        name, body = columns[0].strip(" .:…"), "    ".join(columns[1:])
        match = re.match(rf"(?P<op><=|>=|[<>≤≥])?\s*(?P<num>{NUM})(?=\s|$|\*)(?P<rest>.*)$", body.strip())
    else:
        match = ROW.match(clean)
        name = match["name"].strip(" .:…") if match else ""
    if not match or not name or len(name) > 80:
        return None
    problems = []
    value = number(match["num"], commas)
    if value is None:
        problems.append("value")
    rest, flag = match["rest"], None
    flagged = FLAG.match(rest)
    if flagged:
        flag, rest = flagged.group(0).strip(), rest[flagged.end():]
    ref, rest = reference(rest, commas)
    if ref and ref.get("bad"):
        problems.append("range")
    flagged = FLAG.match(rest)
    if flagged and not flag:
        flag, rest = flagged.group(0).strip(), rest[flagged.end():]
    unit = " ".join(rest.split()).strip(" []()")
    if ocr:
        for pattern, replacement in OCR_UNIT_FIXES:
            unit = re.sub(pattern, replacement, unit)
    key = unit_key(unit)
    if unit and (len(unit) > 24 or not UNIT_WORD.match(unit) or re.search(rf"(?:^|\s){NUM}(?:\s|$)", unit)):
        if not known_unit(key):
            return None if not ref else {**_row(name, match, value, None, ref, flag), "problems": problems + ["leftover"],
                                         "unit": unit, "line": clean}
    test = analyte(name)
    row = {**_row(name, match, value, unit, ref, flag), "line": clean}
    if not test:
        if not ref and not known_unit(key):
            return None  # a number with a word after it («Age 45 years», «Page 1 of 2»): not a result
        problems.append("name")
    else:
        row["analyte"] = test
        if to_main(test, value if value is not None else 1, unit) is None:
            problems.append("unit")
    row["problems"] = problems
    return row


def _row(name, match, value, unit, ref, flag) -> dict:
    row = {"name": name, "value": value, "op": match["op"] or None, "printed": (match["op"] or "") + match["num"],
           "unit": unit, "low": None, "high": None, "reference": None}
    if ref and not ref.get("bad"):
        row.update(low=ref["low"], high=ref["high"], reference=ref["printed"])
        for side in ("low_open", "high_open"):
            if ref.get(side):
                row[side] = True
    elif ref:
        row["reference"] = ref["printed"]
    if flag:
        row["flag"] = flag
    return row


def parse(pages: list, today: date | None = None) -> dict:
    """pages: [{"text", "how": "text"|"ocr"}] → {date, date_basis, lab, rows: [...]}. A row without problems is sure;
    the others carry their reasons: name, unit, range, value, leftover, twice, ocr, date."""
    text = "\n".join(page.get("text") or "" for page in pages)
    commas = comma_decimal(text)
    day, basis = report_date(text, today)
    rows = []
    for number_, page in enumerate(pages, 1):
        ocr = page.get("how") == "ocr"
        for line in (page.get("text") or "").splitlines():
            row = read_line(line, commas, ocr)
            if not row:
                continue
            row["page"] = number_
            if ocr:
                row["problems"].append("ocr")
            if not day:
                row["problems"].append("date")
            rows.append(row)
    seen = {}
    for row in rows:
        if row.get("analyte"):
            seen.setdefault(row["analyte"], []).append(row)
    for twins in seen.values():
        if len(twins) < 2:
            continue
        # The same test printed in two units (glucose in mg/dL and mmol/L): keep the one in the main unit when both agree.
        values = [to_main(row["analyte"], row["value"], row["unit"] or "") for row in twins]
        main = [row for row in twins if unit_key(row["unit"] or "") == unit_key(ANALYTES[row["analyte"]][1])]
        agree = None not in values and max(values) - min(values) <= 0.03 * max(abs(v) for v in values) + 0.051
        if agree and len(main) == 1:
            for row in twins:
                if row is not main[0]:
                    row["drop"] = True
        else:
            for row in twins:
                row["problems"].append("twice")
    return {"date": day, "date_basis": basis, "lab": lab_name(text), "comma": commas,
            "rows": [row for row in rows if not row.get("drop")]}


def status(value, op, low, high, low_open=False, high_open=False) -> str:
    """Against the lab's own range only: "high", "low", "in" or "unknown". «<0.5» is below a low of 1, and so on."""
    if value is None or (low is None and high is None):
        return "unknown"
    if op in ("<", "<=", "≤"):
        if low is not None and value <= low:
            return "low"
        return "in" if high is not None and value <= high else "unknown"
    if op in (">", ">=", "≥"):
        if high is not None and value >= high:
            return "high"
        return "in" if low is not None and value >= low else "unknown"
    if low is not None and (value < low or (low_open and value == low)):
        return "low"
    if high is not None and (value > high or (high_open and value == high)):
        return "high"
    return "in"
