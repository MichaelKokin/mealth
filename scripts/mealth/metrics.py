"""What each metric is, its unit and where it sits on the page. Names live in the language dictionaries
(web/lang/<code>.json, «metrics» and «groups»).

Different devices measure "the same" thing differently, so they get different keys: Apple Health stores HRV as
SDNN, WHOOP as RMSSD, Oura as an average over the night. The page never mixes them into one line.
"""
from . import i18n

GROUPS = ("body", "sleep", "heart", "activity", "recovery", "food")

# Tape measurements the person reports (`python3 -m mealth body add`): circumferences in centimetres, height, foot
# length, sleeve (shoulder to wrist), inseam (crotch to floor) and shoulder width (across the back, shoulder point to
# shoulder point) too.
MEASUREMENTS = ("height", "chest", "waist", "hips", "neck", "upper_arm", "thigh", "calf", "foot_length", "sleeve", "inseam", "shoulder_width")

# key: (group, unit, decimals, summed per day)
CATALOG = {
    "weight": ("body", "kg", 1, False),
    "body_fat": ("body", "%", 1, False),
    "fat_mass": ("body", "kg", 1, False),
    "lean_mass": ("body", "kg", 1, False),
    "muscle_mass": ("body", "kg", 1, False),
    "bone_mass": ("body", "kg", 1, False),
    "hydration": ("body", "kg", 1, False),
    "bmi": ("body", "kg/m²", 1, False),
    "height": ("body", "cm", 0, False),
    "waist": ("body", "cm", 1, False),
    "chest": ("body", "cm", 1, False),
    "hips": ("body", "cm", 1, False),
    "neck": ("body", "cm", 1, False),
    "upper_arm": ("body", "cm", 1, False),
    "thigh": ("body", "cm", 1, False),
    "calf": ("body", "cm", 1, False),
    "foot_length": ("body", "cm", 1, False),
    "sleeve": ("body", "cm", 1, False),
    "inseam": ("body", "cm", 1, False),
    "shoulder_width": ("body", "cm", 1, False),
    "sleep_minutes": ("sleep", "min", 0, False),
    "sleep_score": ("sleep", "score", 0, False),
    "sleep_performance": ("sleep", "%", 0, False),
    "sleep_need": ("sleep", "min", 0, False),
    "sleep_deep": ("sleep", "min", 0, False),
    "sleep_rem": ("sleep", "min", 0, False),
    "sleep_light": ("sleep", "min", 0, False),
    "sleep_awake": ("sleep", "min", 0, False),
    "sleep_efficiency": ("sleep", "%", 0, False),
    "bedtime": ("sleep", "clock", 2, False),
    "respiratory_rate": ("sleep", "/min", 1, False),
    "lowest_hr_night": ("sleep", "bpm", 0, False),
    "hr_night_avg": ("sleep", "bpm", 0, False),
    "resting_hr": ("heart", "bpm", 0, False),
    "hr_avg": ("heart", "bpm", 0, False),
    "hr_latest": ("heart", "bpm", 0, False),
    "hrv_sdnn": ("heart", "ms", 0, False),
    "hrv_rmssd": ("heart", "ms", 0, False),
    "hrv_night": ("heart", "ms", 0, False),
    "spo2": ("heart", "%", 1, False),
    "steps": ("activity", "steps", 0, True),
    "active_kcal": ("activity", "kcal", 0, True),
    "basal_kcal": ("activity", "kcal", 0, True),
    "total_kcal": ("activity", "kcal", 0, True),
    "activity_score": ("activity", "score", 0, False),
    "strain": ("activity", "strain", 1, False),
    "workout_strain": ("activity", "strain", 1, False),
    # One row per workout, at its end, with the sport in the note (workouts.py puts them together again).
    "workout_minutes": ("activity", "min", 0, False),
    "workout_kcal": ("activity", "kcal", 0, False),
    "workout_hr_avg": ("activity", "bpm", 0, False),
    "workout_hr_max": ("activity", "bpm", 0, False),
    "workout_km": ("activity", "km", 2, False),
    "readiness_score": ("recovery", "score", 0, False),
    "recovery_score": ("recovery", "%", 0, False),
    "body_battery": ("recovery", "score", 0, False),
    "skin_temp": ("recovery", "°C", 1, False),
    "skin_temp_deviation": ("recovery", "°C", 2, False),
    "eaten_kcal": ("food", "kcal", 0, True),
    "protein_g": ("food", "g", 0, True),
    "fat_g": ("food", "g", 0, True),
    "fiber_g": ("food", "g", 0, True),
    "target_kcal": ("food", "kcal", 0, False),
}


def describe(metric: str, language: str = "en") -> dict:
    group, unit, decimals, summed = CATALOG.get(metric, ("other", "", 1, False))
    label = i18n.say(language, "metrics." + metric)
    return {"metric": metric, "group": group, "unit": unit, "decimals": decimals,
            "label": metric if label == "metrics." + metric else label, "summed": summed}


def unit_of(metric: str) -> str:
    return CATALOG[metric][1] if metric in CATALOG else ""
