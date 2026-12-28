"""Daily nutrition targets, following "Targets" in backend.md.

All functions take and return plain dicts, because body and targets are stored as JSON.
"""

import math


def bmr(body: dict) -> float:
    """Mifflin-St Jeor."""
    base = 10 * body["weight_kg"] + 6.25 * body["height_cm"] - 5 * body["age"]
    return base + 5 if body["sex"] == "male" else base - 161


def bmi(body: dict) -> float:
    metres = body["height_cm"] / 100
    return body["weight_kg"] / (metres * metres)


def round_nutrition(n: dict) -> dict:
    """kcal to whole numbers, grams to 1 decimal."""
    return {
        "kcal": int(round(n["kcal"])),
        "protein": round(float(n["protein"]), 1),
        "carbs": round(float(n["carbs"]), 1),
        "fat": round(float(n["fat"]), 1),
        "fibre": round(float(n["fibre"]), 1),
    }


def calculate(body: dict, goal: str | None, gym_days: list[str]) -> dict:
    base = bmr(body)

    # Activity: up to 3 gym days a week, or 4 or more.
    kcal = base * (1.55 if len(gym_days) >= 4 else 1.375)

    # Goal. No reduction for under-18s or anyone underweight.
    protected = body["age"] < 18 or bmi(body) < 18.5
    if goal == "lose_fat" and not protected:
        kcal *= 0.85
    elif goal == "build_muscle":
        kcal *= 1.10

    # Never below BMR, even after rounding.
    kcal = max(int(round(kcal)), math.ceil(base))

    # Protein per kg; above a BMI of 25, use the weight at BMI 25.
    metres = body["height_cm"] / 100
    protein_weight = min(body["weight_kg"], 25 * metres * metres)
    per_kg = 1.2 if goal in (None, "stay_fit") else 1.6
    protein = per_kg * protein_weight

    fat = 0.28 * kcal / 9
    carbs = max(0.0, (kcal - protein * 4 - fat * 9) / 4)
    fibre = 14 * kcal / 1000

    return round_nutrition(
        {"kcal": kcal, "protein": protein, "carbs": carbs, "fat": fat, "fibre": fibre}
    )


def minimum_kcal(body: dict | None) -> float:
    """The lowest custom kcal target allowed."""
    return bmr(body) if body else 1500
