"""Workout plan: templates, the 14-day schedule, missed detection and serialising workouts.

Times are "HH:MM" strings, which compare correctly as text.
"""

import json
import uuid
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path

from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.orm import Session

from app import config
from app.models import User, Workout, WorkoutExercise, WorkoutSet
from app.schemas import DAY_ORDER, WorkoutExerciseOut, WorkoutOut, WorkoutSetOut

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PLAN_DAYS = 14
MISSED_AFTER = timedelta(hours=3)
SCHEDULED_TEMPLATES = ("A", "B")


# ---------- Data ----------
@lru_cache
def exercises() -> dict[str, dict]:
    items = json.loads((DATA_DIR / "exercises.json").read_text(encoding="utf-8"))
    return {item["slug"]: item for item in items}


@lru_cache
def templates() -> dict[str, dict]:
    return json.loads((DATA_DIR / "workouts.json").read_text(encoding="utf-8"))


def localized(names: dict, lang: str) -> str:
    return names.get(lang) or names["en"]


def weekday(d: date) -> str:
    return DAY_ORDER[d.weekday()]


def starts_after(d: date, time: str, now: datetime) -> bool:
    """True when a workout on date d at time starts after now."""
    return d > now.date() or (d == now.date() and time > now.strftime("%H:%M"))


# ---------- Creating workouts ----------
def create_workout(db: Session, user_id: str, d: date, time: str, template_key: str) -> Workout:
    template = templates()[template_key]
    workout = Workout(
        id=str(uuid.uuid4()),
        user_id=user_id,
        date=d,
        time=time,
        template_key=template_key,
        title_key=template_key,
        duration_min=template["duration_min"],
        place=template["place"],
        status="planned",
    )
    db.add(workout)
    for position, item in enumerate(template["exercises"]):
        db.add(
            WorkoutExercise(
                id=str(uuid.uuid4()),
                workout_id=workout.id,
                position=position,
                exercise_slug=item["slug"],
                target_sets=item["sets"],
                target_reps=item.get("reps"),
                target_seconds=item.get("seconds"),
                rest_seconds=item["rest_seconds"],
            )
        )
    return workout


def _next_template(db: Session, user_id: str, d: date) -> str:
    """Alternate A and B: the opposite of the last A or B workout before date d."""
    last = db.scalar(
        select(Workout.template_key)
        .where(
            Workout.user_id == user_id,
            Workout.template_key.in_(SCHEDULED_TEMPLATES),
            Workout.date < d,
        )
        .order_by(Workout.date.desc(), Workout.time.desc())
        .limit(1)
    )
    return "B" if last == "A" else "A"


def top_up(db: Session, user: User) -> int:
    """Create workouts on the user's gym days for the next 14 days, where none exist yet.

    Today is included only if the workout hasn't started yet. Returns how many were made;
    the caller commits.
    """
    if not (user.gym_days and user.gym_time):
        return 0
    now = config.now_ist()
    today = now.date()
    last_day = today + timedelta(days=PLAN_DAYS - 1)
    taken = set(
        db.scalars(
            select(Workout.date).where(
                Workout.user_id == user.id, Workout.date >= today, Workout.date <= last_day
            )
        )
    )
    created = 0
    for offset in range(PLAN_DAYS):
        d = today + timedelta(days=offset)
        if weekday(d) not in user.gym_days or d in taken:
            continue
        if not starts_after(d, user.gym_time, now):
            continue
        create_workout(db, user.id, d, user.gym_time, _next_template(db, user.id, d))
        db.flush()  # so the next _next_template sees it
        created += 1
    return created


def reschedule(db: Session, user: User) -> None:
    """After onboarding or a schedule change: replace future planned workouts, then top up.

    Kept: anything already started or finished, workouts with logged sets, and workouts
    the Comeback Coach moved there. The caller commits.
    """
    now = config.now_ist()
    moved_targets = select(Workout.moved_to_id).where(
        Workout.user_id == user.id, Workout.moved_to_id.is_not(None)
    )
    with_sets = select(WorkoutExercise.workout_id).join(
        WorkoutSet, WorkoutSet.workout_exercise_id == WorkoutExercise.id
    )
    future = or_(
        Workout.date > now.date(),
        and_(Workout.date == now.date(), Workout.time > now.strftime("%H:%M")),
    )
    ids = list(
        db.scalars(
            select(Workout.id).where(
                Workout.user_id == user.id,
                Workout.status == "planned",
                future,
                Workout.id.not_in(moved_targets),
                Workout.id.not_in(with_sets),
            )
        )
    )
    if ids:
        db.execute(delete(WorkoutExercise).where(WorkoutExercise.workout_id.in_(ids)))
        db.execute(delete(Workout).where(Workout.id.in_(ids)))
    top_up(db, user)


# ---------- Missed detection ----------
def refresh_missed(db: Session, user_id: str) -> None:
    """A planned workout becomes missed 3 hours after it starts, or when its date ends.

    Call this before loading workouts.
    """
    now = config.now_ist()
    today = now.date()
    overdue = [Workout.date < today]
    cutoff = now - MISSED_AFTER
    if cutoff.date() == today:
        overdue.append(and_(Workout.date == today, Workout.time <= cutoff.strftime("%H:%M")))
    db.execute(
        update(Workout)
        .where(Workout.user_id == user_id, Workout.status == "planned", or_(*overdue))
        .values(status="missed")
        .execution_options(synchronize_session=False)
    )
    # Always commit: on SQLite even an update that changes nothing holds the write lock, and
    # sarvam.charge would then wait for it from its own connection.
    db.commit()


# ---------- Serialising ----------
def _set_out(s: WorkoutSet) -> WorkoutSetOut:
    return WorkoutSetOut(set_number=s.set_number, reps=s.reps, seconds=s.seconds, weight_kg=s.weight_kg)


def serialize(db: Session, user: User, workouts: list[Workout]) -> list[WorkoutOut]:
    """Workouts in the API shape, in the user's language, with last time's sets.

    Loads the user's whole history in three queries, which is small at this scale.
    """
    if not workouts:
        return []
    history = list(db.scalars(select(Workout).where(Workout.user_id == user.id)))
    order = {w.id: (w.date, w.time, w.id) for w in history}
    all_exercises = list(
        db.scalars(
            select(WorkoutExercise)
            .where(WorkoutExercise.workout_id.in_(list(order)))
            .order_by(WorkoutExercise.position)
        )
    )
    sets_by_exercise: dict[str, list[WorkoutSet]] = {}
    if all_exercises:
        for s in db.scalars(
            select(WorkoutSet)
            .where(WorkoutSet.workout_exercise_id.in_([e.id for e in all_exercises]))
            .order_by(WorkoutSet.set_number)
        ):
            sets_by_exercise.setdefault(s.workout_exercise_id, []).append(s)

    exercises_by_workout: dict[str, list[WorkoutExercise]] = {}
    # For "last time": per slug, the logged sets of each workout, oldest first.
    logged_by_slug: dict[str, list[tuple[tuple, list[WorkoutSet]]]] = {}
    for e in all_exercises:
        exercises_by_workout.setdefault(e.workout_id, []).append(e)
        logged = sets_by_exercise.get(e.id)
        if logged:
            logged_by_slug.setdefault(e.exercise_slug, []).append((order[e.workout_id], logged))
    for entries in logged_by_slug.values():
        entries.sort(key=lambda item: item[0])

    def last_time(slug: str, before: tuple) -> list[WorkoutSetOut]:
        previous = [sets for key, sets in logged_by_slug.get(slug, []) if key < before]
        return [_set_out(s) for s in previous[-1]] if previous else []

    lang = user.lang
    out = []
    for w in workouts:
        key = order[w.id]
        out.append(
            WorkoutOut(
                id=w.id,
                date=w.date,
                time=w.time,
                title=localized(templates()[w.title_key]["title"], lang),
                duration_min=w.duration_min,
                place=w.place,
                status=w.status,
                exercises=[
                    WorkoutExerciseOut(
                        id=e.id,
                        exercise_slug=e.exercise_slug,
                        name=localized(exercises()[e.exercise_slug]["name"], lang),
                        target_sets=e.target_sets,
                        target_reps=e.target_reps,
                        target_seconds=e.target_seconds,
                        rest_seconds=e.rest_seconds,
                        sets=[_set_out(s) for s in sets_by_exercise.get(e.id, [])],
                        last_time=last_time(e.exercise_slug, key),
                    )
                    for e in exercises_by_workout.get(w.id, [])
                ],
            )
        )
    return out
