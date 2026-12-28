"""Home: greeting, today's workout, food, week, the missed card and the protein nudge."""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.models import Checkin, Sankalp, User, Workout
from app.schemas import HomeFood, HomeOut, MissedOut, NudgeOut, WeekCount
from app.services import coach, food, lessons, planner

NUDGE_AFTER_HOUR = 18
NUDGE_BELOW = 0.6
MISSED_DAYS = 3
# Which of today's workouts to show first.
STATUS_ORDER = {"planned": 0, "completed": 1, "missed": 2, "rested": 3}


def greeting(user: User, hour: int) -> str:
    m = coach.msg(user.lang)
    if 5 <= hour < 12:
        part = "morning"
    elif 12 <= hour < 17:
        part = "afternoon"
    elif 17 <= hour < 22:
        part = "evening"
    else:
        part = "night"
    word = m["greeting"][part]
    return m["greeting_name"].format(greeting=word, name=user.name) if user.name else m["greeting_plain"].format(greeting=word)


def todays_workout(db: Session, user: User, today) -> Workout | None:
    rows = [w for w in db.scalars(select(Workout).where(Workout.user_id == user.id, Workout.date == today))
            if w.status != "moved"]
    rows.sort(key=lambda w: (STATUS_ORDER.get(w.status, 9), w.time))
    return rows[0] if rows else None


def week(db: Session, user: User, now) -> WeekCount:
    """The 7 days ending today. Planned counts workouts due so far; moved ones count where they moved to."""
    today = now.date()
    rows = [w for w in db.scalars(select(Workout).where(
        Workout.user_id == user.id, Workout.date >= today - timedelta(days=6), Workout.date <= today))
        if w.status != "moved"]
    due = [w for w in rows
           if w.status in ("completed", "missed", "rested") or w.date < today or w.time <= now.strftime("%H:%M")]
    return WeekCount(completed=sum(w.status == "completed" for w in rows), planned=len(due))


def latest_missed(db: Session, user: User, today) -> MissedOut | None:
    closed = select(Checkin.workout_id).where(Checkin.user_id == user.id, Checkin.state == "closed")
    w = db.scalar(
        select(Workout)
        .where(
            Workout.user_id == user.id,
            Workout.status == "missed",
            Workout.date >= today - timedelta(days=MISSED_DAYS - 1),
            Workout.id.not_in(closed),
        )
        .order_by(Workout.date.desc(), Workout.time.desc())
        .limit(1)
    )
    if w is None:
        return None
    title = planner.localized(planner.templates()[w.title_key]["title"], user.lang)
    return MissedOut(workout_id=w.id, title=title, date=w.date)


def protein_foods(user: User, count: int = 3) -> list[dict]:
    """The foods with the most protein per usual serving that fit the user's diet."""
    def serving_protein(f: dict) -> float:
        grams = food.unit_grams(f, f["default_unit"]) or 0
        return f["per_100g"]["protein"] * grams / 100

    candidates = [f for f in food.foods() if food.fits_diet(f, user.diet) and f["per_100g"]["protein"] >= 5]
    candidates.sort(key=serving_protein, reverse=True)
    return candidates[:count]


def nudge(user: User, now, totals: dict, logged: bool) -> NudgeOut | None:
    """Only about eating enough protein. Never about eating too much."""
    targets = user.targets
    if now.hour < NUDGE_AFTER_HOUR or not targets or not logged:
        return None
    if totals["protein"] >= NUDGE_BELOW * targets["protein"]:
        return None
    text = coach.msg(user.lang)["nudge_protein"].format(
        protein=round(totals["protein"]), target=round(targets["protein"]))
    return NudgeOut(type="protein_low", text=text, foods=[food.food_out(f, user.lang) for f in protein_foods(user)])


def home(db: Session, user: User) -> HomeOut:
    if planner.top_up(db, user):
        db.commit()
    planner.refresh_missed(db, user.id)
    now = config.now_ist()
    today = now.date()

    workout = todays_workout(db, user, today)
    day = food.day(db, user, today)
    totals = day.totals.model_dump()
    promise = db.get(Sankalp, user.id)
    return HomeOut(
        date=today,
        greeting=greeting(user, now.hour),
        workout=planner.serialize(db, user, [workout])[0] if workout else None,
        food=HomeFood(totals=day.totals, targets=day.targets),
        lesson=lessons.today_card(db, user),
        week=week(db, user, now),
        missed=latest_missed(db, user, today),
        sankalp=promise.promise if promise else None,
        nudge=nudge(user, now, totals, bool(day.entries)),
    )
