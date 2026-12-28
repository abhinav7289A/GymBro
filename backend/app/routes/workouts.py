"""Workouts: list, read, log sets, complete."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Path, Query
from sqlalchemy import func, select

from app import config
from app.auth import DB, CurrentUser
from app.errors import ApiError, invalid_request, not_found
from app.models import Workout, WorkoutExercise, WorkoutSet
from app.schemas import SetIn, WorkoutOut
from app.services import planner

router = APIRouter(prefix="/api", tags=["workouts"])

MAX_RANGE_DAYS = 31


def wrong_state(message: str) -> ApiError:
    return ApiError(409, "wrong_state", message)


def load_workout(db: DB, user_id: str, workout_id: str) -> Workout:
    planner.refresh_missed(db, user_id)
    workout = db.scalar(select(Workout).where(Workout.id == workout_id, Workout.user_id == user_id))
    if workout is None:
        raise not_found("Workout not found")
    return workout


def one(db: DB, user, workout: Workout) -> WorkoutOut:
    return planner.serialize(db, user, [workout])[0]


@router.get("/workouts", response_model=list[WorkoutOut])
def list_workouts(
    user: CurrentUser,
    db: DB,
    from_: Annotated[date, Query(alias="from")],
    to: Annotated[date, Query()],
) -> list[WorkoutOut]:
    if to < from_:
        raise invalid_request("'to' is before 'from'")
    if (to - from_).days + 1 > MAX_RANGE_DAYS:
        raise invalid_request("At most 31 days")
    planner.refresh_missed(db, user.id)
    workouts = list(
        db.scalars(
            select(Workout)
            .where(Workout.user_id == user.id, Workout.date >= from_, Workout.date <= to)
            .order_by(Workout.date, Workout.time)
        )
    )
    return planner.serialize(db, user, workouts)


@router.get("/workouts/{workout_id}", response_model=WorkoutOut)
def get_workout(workout_id: str, user: CurrentUser, db: DB) -> WorkoutOut:
    return one(db, user, load_workout(db, user.id, workout_id))


@router.put("/workouts/{workout_id}/exercises/{exercise_id}/sets/{set_number}", response_model=WorkoutOut)
def put_set(
    workout_id: str,
    exercise_id: str,
    set_number: Annotated[int, Path(ge=1, le=20)],
    payload: SetIn,
    user: CurrentUser,
    db: DB,
) -> WorkoutOut:
    workout = load_workout(db, user.id, workout_id)
    exercise = db.scalar(
        select(WorkoutExercise).where(
            WorkoutExercise.id == exercise_id, WorkoutExercise.workout_id == workout.id
        )
    )
    if exercise is None:
        raise not_found("Exercise not found")
    if workout.status in ("moved", "rested"):
        raise wrong_state(f"Workout is {workout.status}")
    if workout.date > config.today_ist():
        raise wrong_state("Workout is in the future")
    if exercise.target_reps is not None and payload.reps is None:
        raise invalid_request("reps is required for this exercise")
    if exercise.target_seconds is not None and payload.seconds is None:
        raise invalid_request("seconds is required for this exercise")

    weight = round(payload.weight_kg, 2) if payload.weight_kg is not None else None
    row = db.get(WorkoutSet, (exercise.id, set_number))
    if row is None:
        row = WorkoutSet(workout_exercise_id=exercise.id, set_number=set_number)
        db.add(row)
    row.reps = payload.reps
    row.seconds = payload.seconds
    row.weight_kg = weight
    db.commit()
    return one(db, user, workout)


@router.post("/workouts/{workout_id}/complete", response_model=WorkoutOut)
def complete_workout(workout_id: str, user: CurrentUser, db: DB) -> WorkoutOut:
    workout = load_workout(db, user.id, workout_id)
    if workout.status not in ("planned", "missed"):
        raise wrong_state(f"Workout is {workout.status}")
    if workout.date > config.today_ist():
        raise wrong_state("Workout is in the future")
    logged = db.scalar(
        select(func.count())
        .select_from(WorkoutSet)
        .join(WorkoutExercise, WorkoutSet.workout_exercise_id == WorkoutExercise.id)
        .where(WorkoutExercise.workout_id == workout.id)
    )
    if not logged:
        raise wrong_state("Log at least one set first")
    workout.status = "completed"
    workout.completed_at = config.now_ist()
    db.commit()
    return one(db, user, workout)
