"""The demo person's made-up medical record: a questionnaire, thirteen documents over seven years as real PDF files, and an
overview.

Nobody real, no real clinic: every document says DEMO in its title, header and footer. The entries are proposed the
way the agent proposes them (the document's lines copied word for word), three are confirmed as the person would
confirm them, and one waits in the review queue so the page shows the queue too.
"""
from __future__ import annotations

from datetime import date, timedelta

from .demo_labs import page_text, pdf

PROFILE = {
    "conditions": [{"name": "Hay fever", "since": "2012"}],
    "surgeries": [{"name": "Appendectomy", "date": "2008"}],
    "allergies": [{"name": "Grass pollen", "reaction": "sneezing, itchy eyes"}],
    "medicines": [{"name": "Vitamin D3", "dose": "1000 IU", "schedule": "daily"},
                  {"name": "Omega-3", "dose": "1 g", "schedule": "daily"}],
    "family": [{"relative": "Father", "condition": "High blood pressure"}],
    "vaccinations": [{"name": "COVID-19", "date": "2023"}],
    "doctors": [{"name": "Dr. Sam Example (made up)", "specialty": "Family doctor", "clinic": "Riverside Demo Family Practice (made up)"},
                {"name": "Dr. Lee Sample (made up)", "specialty": "Allergist", "clinic": "Harbor Demo Allergy Clinic (made up)"}],
    "goals": [{"text": "Sleep 7.5 hours on most nights"}, {"text": "Walk 9,000 steps a day"}],
}

# days before today, file, clinic, entry (as the agent proposes it; every quoted line is printed in the file), confirmed
DOCUMENTS = (
    (140, "2026-demo-family-practice-visit.pdf", "Riverside Demo Family Practice (made up)", {
        "type": "visit", "title": "Check-up with the family doctor", "specialty": "Family medicine", "doctor": "Dr. Sam Example (made up)",
        "findings": ["Blood pressure 128/82 mmHg.", "BMI 24.6."],
        "conclusions": ["Routine check-up. Fasting glucose and ALT slightly above the laboratory range."],
        "instructions": ["Repeat fasting glucose and liver panel in 3 months.", "Abdominal ultrasound."]}, True),
    (118, "2026-demo-abdominal-ultrasound.pdf", "Riverside Demo Imaging (made up)", {
        "type": "imaging", "title": "Abdominal ultrasound", "specialty": "Radiology",
        "findings": ["Liver of usual size, homogeneous echotexture.", "Gallbladder without stones."],
        "conclusions": ["No focal liver lesions seen."],
        "instructions": ["Follow-up ultrasound in 12 months."]}, True),
    (60, "2026-demo-vaccination-record.pdf", "Riverside Demo Family Practice (made up)", {
        "type": "vaccination", "title": "Vaccination record", "specialty": "Family medicine",
        "vaccinations": [{"name": "Influenza vaccine"}, {"name": "Tetanus-diphtheria booster"}],
        "instructions": ["Next tetanus-diphtheria booster in 10 years."]}, True),
    (30, "2026-demo-allergy-clinic-report.pdf", "Harbor Demo Allergy Clinic (made up)", {
        "type": "specialist", "title": "Allergy clinic report", "specialty": "Allergy", "doctor": "Dr. Lee Sample (made up)",
        "findings": ["Skin prick test positive to grass pollen.", "Total IgE 180 kU/L."],
        "conclusions": ["Seasonal allergic rhinitis."], "conditions": ["Seasonal allergic rhinitis"],
        "medicines": [{"name": "Cetirizine", "dose": "10 mg once daily in season"}],
        "instructions": ["Review in 6 months."]}, False),
    # Older years, so the topics, their statuses and the cards «What matters now» all have something
    (2520, "2020-demo-sports-clinic-visit.pdf", "Lakeside Demo Sports Clinic (made up)", {
        "type": "visit", "title": "Right ankle sprain", "specialty": "Orthopaedics", "doctor": "Dr. Kim Placeholder (made up)",
        "findings": ["Swelling of the right ankle after a fall while running.", "X-ray: no fracture."],
        "conclusions": ["Right ankle sprain, grade 2."], "conditions": ["Right ankle sprain"],
        "medicines": [{"name": "Ibuprofen", "dose": "400 mg up to three times a day for 5 days"}],
        "instructions": ["Control visit in 4 weeks."]}, True),
    (2490, "2020-demo-sports-clinic-control.pdf", "Lakeside Demo Sports Clinic (made up)", {
        "type": "visit", "title": "Ankle sprain control", "specialty": "Orthopaedics", "doctor": "Dr. Kim Placeholder (made up)",
        "findings": ["No swelling, full range of motion."], "conclusions": ["Sprain resolved."]}, True),
    (2150, "2020-demo-bronchitis-visit.pdf", "Riverside Demo Family Practice (made up)", {
        "type": "visit", "title": "Acute bronchitis", "specialty": "Family medicine", "doctor": "Dr. Sam Example (made up)",
        "findings": ["Cough for 10 days, temperature 37.8 C."], "conclusions": ["Acute bronchitis."],
        "conditions": ["Acute bronchitis"], "medicines": [{"name": "Ambroxol", "dose": "30 mg three times a day"}],
        "instructions": ["Return if not better in 2 weeks."]}, True),
    (2125, "2020-demo-bronchitis-follow-up.pdf", "Riverside Demo Family Practice (made up)", {
        "type": "visit", "title": "Bronchitis follow-up", "specialty": "Family medicine", "doctor": "Dr. Sam Example (made up)",
        "conclusions": ["Recovered, lungs clear on listening."]}, True),
    (1830, "2021-demo-gastroscopy.pdf", "Riverside Demo Endoscopy Unit (made up)", {
        "type": "endoscopy", "title": "Gastroscopy", "specialty": "Gastroenterology",
        "findings": ["Mild redness of the stomach lining."], "conclusions": ["Mild gastritis."], "conditions": ["Mild gastritis"],
        "medicines": [{"name": "Omeprazole", "dose": "20 mg daily for 4 weeks"}]}, True),
    (900, "2024-demo-cardiology-check.pdf", "Riverside Demo Heart Clinic (made up)", {
        "type": "specialist", "title": "Cardiology check", "specialty": "Cardiology",
        "findings": ["ECG: sinus rhythm, 64 bpm.", "Echocardiography: no structural changes."],
        "conclusions": ["No changes found at the heart check."], "instructions": ["Repeat ECG in 30 months."]}, True),
    (720, "2024-demo-gastroscopy-control.pdf", "Riverside Demo Endoscopy Unit (made up)", {
        "type": "endoscopy", "title": "Control gastroscopy", "specialty": "Gastroenterology",
        "findings": ["Stomach lining looks the same as at the previous examination."],
        "conclusions": ["No changes compared with the previous examination."], "instructions": ["Control gastroscopy in 12 months."]}, True),
    (560, "2025-demo-allergy-consultation.pdf", "Harbor Demo Allergy Clinic (made up)", {
        "type": "specialist", "title": "Allergy consultation", "specialty": "Allergy", "doctor": "Dr. Lee Sample (made up)",
        "findings": ["Sneezing and itchy eyes from May to July."], "conclusions": ["Seasonal allergic rhinitis."],
        "conditions": ["Seasonal allergic rhinitis"], "medicines": [{"name": "Cetirizine", "dose": "10 mg once daily in season"}]}, True),
    (480, "2025-demo-dermatology-skin-check.pdf", "Riverside Demo Skin Clinic (made up)", {
        "type": "specialist", "title": "Dermatology skin check", "specialty": "Dermatology",
        "findings": ["Several moles on the back, regular borders."], "conclusions": ["Moles look benign."],
        "instructions": ["Next skin check in 18 months."]}, True),
)


def lines(entry: dict, clinic: str, day: date) -> list:
    out = [clinic, "DEMO - made-up document, not a real patient", f"Date: {day.isoformat()}", "Patient: Alex Rowan (made up)",
           entry["title"]]
    if entry.get("doctor"):
        out.append("Doctor: " + entry["doctor"])
    for head, key in (("Findings", "findings"), ("Conclusion", "conclusions"), ("Plan", "instructions")):
        if entry.get(key):
            out.append(head + ":")
            out += entry[key]
    if entry.get("vaccinations"):
        out.append("Vaccines given:")
        out += [item["name"] for item in entry["vaccinations"]]
    if entry.get("medicines"):
        out.append("Medicines:")
        out += [f"{item['name']} {item.get('dose', '')}".strip() for item in entry["medicines"]]
    out.append("DEMO - MEALTH sample file")
    return out


def documents(today: date) -> list:
    """[(file name, PDF bytes, [page text], entry with its date, confirmed)]"""
    out = []
    for days, name, clinic, entry, confirmed in DOCUMENTS:
        day = today - timedelta(days=days)
        items = [(50, 790 - 22 * index, 13 if index == 4 else 10, text) for index, text in enumerate(lines(entry, clinic, day))]
        out.append((name, pdf(items, "DEMO " + entry["title"]), [page_text(items)],
                    {**entry, "clinic": clinic, "date": day.isoformat()}, confirmed))
    return out


# The overview as an agent would write it, in the demo's language; {entry:N}, {labday}, {lab:series} become sources.
OVERVIEW = {
    "en": {
        "changed": [("The newest blood test, {labday_text}: LDL cholesterol and glucose are further from the lab's range than at the previous test of the same lab; ferritin and vitamin D came back into it.", ["labday", "lab:ldl", "lab:glucose"]),
                    ("A vaccination record was added: influenza vaccine and a tetanus-diphtheria booster.", ["entry:2"])],
        "due": [("The family doctor's plan, «Repeat fasting glucose and liver panel in 3 months.», named a date that has passed; the newest blood test has both.", ["entry:0", "labday"]),
                ("The ultrasound report names «Follow-up ultrasound in 12 months.»", ["entry:1"])],
        "topics": [("Cholesterol and fats: LDL is above the lab's range and further from it than at the previous test.", ["lab:ldl", "labday"]),
                   ("Sugar: fasting glucose is above the lab's range on the newest test.", ["lab:glucose", "labday"])],
        "missing": [("One document, the allergy clinic report, waits for your check on «Medical record».", ["folder:medical"])]},
    "ru": {
        "changed": [("Последний анализ крови, {labday_text}: холестерин ЛПНП и глюкоза дальше от референса, чем в прошлом анализе той же лаборатории; ферритин и витамин D вернулись в его пределы.", ["labday", "lab:ldl", "lab:glucose"]),
                    ("Добавлен прививочный сертификат: вакцина от гриппа и ревакцинация от столбняка и дифтерии.", ["entry:2"])],
        "due": [("В плане семейного врача — «Repeat fasting glucose and liver panel in 3 months.»: срок прошёл, в последнем анализе есть оба показателя.", ["entry:0", "labday"]),
                ("В заключении УЗИ — «Follow-up ultrasound in 12 months.»", ["entry:1"])],
        "topics": [("Холестерин и жиры: ЛПНП выше референса лаборатории и дальше от него, чем в прошлом анализе.", ["lab:ldl", "labday"]),
                   ("Сахар: глюкоза натощак выше референса лаборатории в последнем анализе.", ["lab:glucose", "labday"])],
        "missing": [("Один документ, заключение аллерголога, ждёт проверки на странице «Медкарта».", ["folder:medical"])]},
    "es": {
        "changed": [("El análisis de sangre más reciente, {labday_text}: el colesterol LDL y la glucosa están más lejos del rango del laboratorio que en el análisis anterior del mismo laboratorio; la ferritina y la vitamina D volvieron a él.", ["labday", "lab:ldl", "lab:glucose"]),
                    ("Se añadió un registro de vacunas: vacuna de la gripe y refuerzo de tétanos y difteria.", ["entry:2"])],
        "due": [("El plan del médico de familia, «Repeat fasting glucose and liver panel in 3 months.», tenía una fecha que ya pasó; el análisis más reciente incluye ambos.", ["entry:0", "labday"]),
                ("El informe de la ecografía dice «Follow-up ultrasound in 12 months.»", ["entry:1"])],
        "topics": [("Colesterol y grasas: el LDL está por encima del rango del laboratorio y más lejos que en el análisis anterior.", ["lab:ldl", "labday"]),
                   ("Azúcar: la glucosa en ayunas está por encima del rango del laboratorio en el análisis más reciente.", ["lab:glucose", "labday"])],
        "missing": [("Un documento, el informe de alergia, espera tu revisión en «Historial médico».", ["folder:medical"])]},
}
