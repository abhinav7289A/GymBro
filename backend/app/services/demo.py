"""The demo user Aarav, with sample data relative to today (backend.md, "Sessions").

- 4 workouts in the last 7 days: 3 completed, today's missed
- earlier missed workouts in previous weeks with the reason low_energy, for the report
- food today close to 1,420 kcal and 62 g protein, built from real foods.json items
- custom targets: 2,100 kcal, 90 g protein, 270 g carbs, 70 g fat, 30 g fibre
"""

import uuid
from datetime import datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.models import Checkin, FoodEntry, User, WorkoutExercise, WorkoutSet
from app.schemas import DAY_ORDER
from app.services import audio, coach, food, planner, sankalp

GYM_TIME = "07:00"
TARGETS = {"kcal": 2100, "protein": 90.0, "carbs": 270.0, "fat": 70.0, "fibre": 30.0}

# (meal, food id, quantity, unit): about 1,426 kcal and 61 g protein with the current table.
FOOD_TODAY = [
    ("breakfast", "poha", 1, "katori"),
    ("breakfast", "chai", 1, "cup"),
    ("breakfast", "besan-cheela", 2, "piece"),
    ("lunch", "roti", 2, "piece"),
    ("lunch", "dal", 1, "katori"),
    ("lunch", "rice", 1, "katori"),
    ("lunch", "curd", 1, "katori"),
    ("lunch", "matar-paneer", 1, "katori"),
    ("snack", "chai", 1, "cup"),
    ("snack", "dhokla", 2, "piece"),
    ("snack", "sprouts-salad", 1, "katori"),
]

# Days ago for this week's workouts (newest first) and for earlier low-energy misses.
THIS_WEEK = [0, 2, 4, 6]
EARLIER_MISSES = [9, 13, 20]


def apply_profile(user: User) -> None:
    today = config.today_ist()
    user.name = "Aarav"
    user.goal = "get_stronger"
    user.gym_days = sorted({DAY_ORDER[(today - timedelta(days=d)).weekday()] for d in THIS_WEEK}, key=DAY_ORDER.index)
    user.gym_time = GYM_TIME
    user.diet = "vegetarian"
    user.body = {"age": 26, "sex": "male", "height_cm": 175.0, "weight_kg": 72.0}
    user.targets = dict(TARGETS)
    user.targets_custom = True


START_WEIGHT = {"dumbbell": 10.0, "machine": 30.0}  # kg; bodyweight exercises have none


def _log_all_sets(db: Session, workout, extra_kg: float) -> None:
    """Log every target set, as if the workout was done in full."""
    for e in db.scalars(select(WorkoutExercise).where(WorkoutExercise.workout_id == workout.id)):
        start = START_WEIGHT.get(planner.exercises()[e.exercise_slug]["equipment"])
        for n in range(1, e.target_sets + 1):
            db.add(WorkoutSet(
                workout_exercise_id=e.id, set_number=n, reps=e.target_reps, seconds=e.target_seconds,
                weight_kg=start + extra_kg if start is not None else None,
            ))


def build(db: Session, user: User) -> None:
    """Create the sample workouts, check-ins and food. The caller commits."""
    now = config.now_ist()
    today = now.date()

    # Oldest first, so templates alternate A, B, A, B as the planner would.
    days = sorted(THIS_WEEK, reverse=True)
    for i, ago in enumerate(days):
        d = today - timedelta(days=ago)
        w = planner.create_workout(db, user.id, d, GYM_TIME, "A" if i % 2 == 0 else "B")
        db.flush()
        if ago == 0:
            w.status = "missed"  # today's workout was missed: the Coach starts from here
        else:
            _log_all_sets(db, w, extra_kg=2.5 * (i // 2))  # a little heavier each time
            w.status = "completed"
            w.completed_at = datetime.combine(d, time(8, 0), tzinfo=config.IST)

    rest_text = coach.msg(user.lang)["done"]["rest"]
    for ago in EARLIER_MISSES:
        d = today - timedelta(days=ago)
        w = planner.create_workout(db, user.id, d, GYM_TIME, "A")
        w.status = "rested"
        db.flush()
        speech = audio.create_speech(db, user_id=user.id, lang=user.lang, text=rest_text)
        db.add(Checkin(
            id=str(uuid.uuid4()), user_id=user.id, workout_id=w.id, state="closed",
            reason="low_energy", probability=0.9, safety="none",
            bro_text=rest_text, speech_id=speech.id,
            before=coach.card(w.template_key, w.duration_min, w.place, d), after=None,
            choices=[{"id": "rest", "date": None}],
            created_at=datetime.combine(d, time(12, 0), tzinfo=config.IST),
        ))

    for meal, food_id, quantity, unit in FOOD_TODAY:
        _, grams, nutrition = food.entry_values(food_id, quantity, unit)
        db.add(FoodEntry(
            id=str(uuid.uuid4()), user_id=user.id, date=today, meal=meal, food_id=food_id,
            quantity=quantity, unit=unit, grams=grams, nutrition=nutrition, created_at=now,
        ))

    sankalp.add_demo(db, user)

    # Plan the days ahead like any other user.
    planner.top_up(db, user)
