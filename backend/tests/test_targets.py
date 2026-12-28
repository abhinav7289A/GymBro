"""Feature 1: target maths."""

import itertools
import math

from app.services.targets import bmi, bmr, calculate, minimum_kcal

MALE = {"age": 30, "sex": "male", "height_cm": 180, "weight_kg": 80}
FOUR_DAYS = ["mon", "tue", "thu", "sat"]


def test_bmr_male_and_female():
    assert bmr(MALE) == 1780  # 800 + 1125 - 150 + 5
    assert bmr({**MALE, "sex": "female"}) == 1614  # 800 + 1125 - 150 - 161


def test_known_values():
    t = calculate(MALE, "stay_fit", FOUR_DAYS)
    # 1780 x 1.55 = 2759; protein 1.2 x 80; fat 28% / 9; carbs the rest / 4; fibre 14 per 1000.
    assert t == {"kcal": 2759, "protein": 96.0, "carbs": 400.6, "fat": 85.8, "fibre": 38.6}


def test_activity_factor():
    assert calculate(MALE, "stay_fit", ["mon", "wed", "fri"])["kcal"] == round(1780 * 1.375)
    assert calculate(MALE, "stay_fit", FOUR_DAYS)["kcal"] == round(1780 * 1.55)


def test_goal_factor():
    assert calculate(MALE, "lose_fat", FOUR_DAYS)["kcal"] == round(1780 * 1.55 * 0.85)
    assert calculate(MALE, "build_muscle", FOUR_DAYS)["kcal"] == round(1780 * 1.55 * 1.10)
    assert calculate(MALE, "get_stronger", FOUR_DAYS)["kcal"] == 2759


def test_no_reduction_for_under_18s():
    teen = {**MALE, "age": 16}
    assert calculate(teen, "lose_fat", FOUR_DAYS)["kcal"] == calculate(teen, "stay_fit", FOUR_DAYS)["kcal"]


def test_no_reduction_when_underweight():
    thin = {**MALE, "weight_kg": 55}  # BMI 17.0
    assert bmi(thin) < 18.5
    assert calculate(thin, "lose_fat", FOUR_DAYS)["kcal"] == calculate(thin, "stay_fit", FOUR_DAYS)["kcal"]


def test_protein_uses_weight_at_bmi_25():
    heavy = {**MALE, "height_cm": 175, "weight_kg": 100}
    # 25 x 1.75^2 = 76.5625 kg; x 1.6 = 122.5 g
    assert calculate(heavy, "get_stronger", FOUR_DAYS)["protein"] == 122.5


def test_never_below_bmr():
    ages = [13, 17, 18, 40, 100]
    heights = [120, 150, 180, 230]
    weights = [30, 50, 80, 150, 250]
    goals = [None, "stay_fit", "get_stronger", "build_muscle", "lose_fat"]
    for age, sex, h, w, goal, days in itertools.product(
        ages, ["male", "female"], heights, weights, goals, [["mon"], FOUR_DAYS]
    ):
        body = {"age": age, "sex": sex, "height_cm": h, "weight_kg": w}
        t = calculate(body, goal, days)
        assert t["kcal"] >= math.ceil(bmr(body))
        assert all(v >= 0 for v in t.values())


def test_minimum_kcal():
    assert minimum_kcal(None) == 1500
    assert minimum_kcal(MALE) == 1780
