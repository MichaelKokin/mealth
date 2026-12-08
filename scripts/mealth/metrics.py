"""What each metric is called, its unit and where it sits on the page.

Different devices measure "the same" thing differently, so they get different keys: Apple Health stores HRV as
SDNN, WHOOP as RMSSD, Oura as an average over the night. The page never mixes them into one line.
"""

GROUPS = [
    ("body", {"ru": "Тело", "en": "Body"}),
    ("sleep", {"ru": "Сон", "en": "Sleep"}),
    ("heart", {"ru": "Сердце", "en": "Heart"}),
    ("activity", {"ru": "Движение", "en": "Activity"}),
    ("recovery", {"ru": "Восстановление", "en": "Recovery"}),
    ("food", {"ru": "Еда и энергия", "en": "Food and energy"}),
]

# key: (group, unit, decimals, ru, en, summed per day)
CATALOG = {
    "weight": ("body", "kg", 1, "Вес", "Weight", False),
    "body_fat": ("body", "%", 1, "Доля жира", "Body fat", False),
    "fat_mass": ("body", "kg", 1, "Жировая масса", "Fat mass", False),
    "lean_mass": ("body", "kg", 1, "Безжировая масса", "Lean mass", False),
    "muscle_mass": ("body", "kg", 1, "Мышечная масса", "Muscle mass", False),
    "bone_mass": ("body", "kg", 1, "Костная масса", "Bone mass", False),
    "hydration": ("body", "kg", 1, "Вода в теле", "Body water", False),
    "bmi": ("body", "kg/m²", 1, "ИМТ", "BMI", False),
    "height": ("body", "cm", 0, "Рост", "Height", False),
    "waist": ("body", "cm", 1, "Талия", "Waist", False),
    "sleep_minutes": ("sleep", "min", 0, "Сон", "Sleep", False),
    "sleep_score": ("sleep", "score", 0, "Оценка сна", "Sleep score", False),
    "sleep_performance": ("sleep", "%", 0, "Сон от нужного", "Sleep performance", False),
    "sleep_need": ("sleep", "min", 0, "Нужный сон", "Sleep need", False),
    "bedtime": ("sleep", "clock", 2, "Отбой", "Bedtime", False),
    "respiratory_rate": ("sleep", "/min", 1, "Дыхание во сне", "Breathing in sleep", False),
    "lowest_hr_night": ("sleep", "bpm", 0, "Минимальный пульс ночью", "Lowest heart rate at night", False),
    "hr_night_avg": ("sleep", "bpm", 0, "Средний пульс ночью", "Average heart rate at night", False),
    "resting_hr": ("heart", "bpm", 0, "Пульс в покое", "Resting heart rate", False),
    "hr_avg": ("heart", "bpm", 0, "Средний пульс за день", "Average heart rate", False),
    "hr_latest": ("heart", "bpm", 0, "Последний пульс", "Latest heart rate", False),
    "hrv_sdnn": ("heart", "ms", 0, "ВСР (SDNN)", "HRV (SDNN)", False),
    "hrv_rmssd": ("heart", "ms", 0, "ВСР (RMSSD)", "HRV (RMSSD)", False),
    "hrv_night": ("heart", "ms", 0, "ВСР за ночь", "Night HRV", False),
    "spo2": ("heart", "%", 1, "Кислород в крови", "Blood oxygen", False),
    "steps": ("activity", "steps", 0, "Шаги", "Steps", True),
    "active_kcal": ("activity", "kcal", 0, "Активные калории", "Active calories", True),
    "basal_kcal": ("activity", "kcal", 0, "Калории покоя", "Resting calories", True),
    "total_kcal": ("activity", "kcal", 0, "Расход по устройству", "Device energy total", True),
    "activity_score": ("activity", "score", 0, "Оценка активности", "Activity score", False),
    "strain": ("activity", "strain", 1, "Нагрузка", "Strain", False),
    "workout_strain": ("activity", "strain", 1, "Нагрузка тренировки", "Workout strain", False),
    "readiness_score": ("recovery", "score", 0, "Готовность", "Readiness", False),
    "recovery_score": ("recovery", "%", 0, "Восстановление", "Recovery", False),
    "body_battery": ("recovery", "score", 0, "Body Battery", "Body Battery", False),
    "skin_temp": ("recovery", "°C", 1, "Температура кожи", "Skin temperature", False),
    "skin_temp_deviation": ("recovery", "°C", 2, "Отклонение температуры", "Temperature deviation", False),
    "eaten_kcal": ("food", "kcal", 0, "Съедено", "Eaten", True),
    "protein_g": ("food", "g", 0, "Белок", "Protein", True),
    "fat_g": ("food", "g", 0, "Жиры", "Fat", True),
    "fiber_g": ("food", "g", 0, "Клетчатка", "Fiber", True),
    "target_kcal": ("food", "kcal", 0, "Ориентир по еде", "Food target", False),
}


def describe(metric: str, language: str = "ru") -> dict:
    group, unit, decimals, ru, en, summed = CATALOG.get(metric, ("other", "", 1, metric, metric, False))
    return {"metric": metric, "group": group, "unit": unit, "decimals": decimals,
            "label": en if language == "en" else ru, "summed": summed}


def unit_of(metric: str) -> str:
    return CATALOG[metric][1] if metric in CATALOG else ""
