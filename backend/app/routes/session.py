"""Sessions and profile: /api/session, /api/me, /api/languages."""

import threading
import time
import uuid
from collections import defaultdict, deque

from fastapi import APIRouter, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth import DB, CurrentUser, hash_token, new_token
from app.config import LANGUAGE_NAMES, now_ist, settings
from app.errors import ApiError, invalid_request
from app.models import (
    Account,
    AiUsage,
    Checkin,
    Sankalp,
    FoodEntry,
    LessonRead,
    Profile,
    Report,
    Speech,
    User,
    Workout,
    WorkoutExercise,
    WorkoutSet,
)
from app.schemas import DAY_ORDER, Language, MePatch, SessionIn, SessionOut, UserOut
from app.services import accounts, community, demo, planner
from app.services import targets as targets_service

router = APIRouter(prefix="/api", tags=["session"])


# ---------- Rate limit for new sessions ----------
class RateLimiter:
    """At most `limit` events per `window` seconds per key, kept in memory."""

    def __init__(self, limit: int, window: float) -> None:
        self.limit = limit
        self.window = window
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            events = self._events[key]
            while events and now - events[0] >= self.window:
                events.popleft()
            if len(events) >= self.limit:
                return False
            events.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


session_limiter = RateLimiter(limit=20, window=3600)


def client_ip(request: Request) -> str:
    """The visitor's address. Behind Vercel the connection itself is Vercel's, shared by everyone.

    Someone calling the backend directly can fake these headers, so use this only for rate limits.
    """
    if settings.trust_proxy:
        for header in ("x-vercel-forwarded-for", "x-real-ip"):
            ip = request.headers.get(header, "").split(",")[0].strip()
            if ip:
                return ip[:64]
    return request.client.host if request.client else "unknown"


def limit_new_users(request: Request) -> None:
    if not session_limiter.allow(client_ip(request)):
        raise ApiError(429, "too_many_tries", "Too many new users from this address")


# ---------- Helpers ----------
def is_set_up(user: User) -> bool:
    return bool(user.goal and user.gym_days and user.gym_time and user.diet)


def user_out(db: Session, user: User) -> UserOut:
    account, profile = db.get(Account, user.id), db.get(Profile, user.id)
    return UserOut(
        id=user.id,
        name=user.name,
        handle=profile.handle if profile else None,
        email=account.email if account else None,
        lang=user.lang,
        goal=user.goal,
        gym_days=user.gym_days or [],
        gym_time=user.gym_time,
        diet=user.diet,
        body=user.body,
        targets=user.targets,
        onboarded=is_set_up(user) and profile is not None,
        is_demo=user.is_demo,
    )


def sort_days(days: list[str]) -> list[str]:
    return sorted(set(days), key=DAY_ORDER.index)


def refresh_targets(user: User) -> None:
    """Recalculate targets unless the user set their own; then check custom ones."""
    if user.targets_custom:
        if user.targets and user.targets["kcal"] < targets_service.minimum_kcal(user.body):
            limit = "your BMR" if user.body else "1500 kcal"
            raise invalid_request(f"Custom kcal target is below {limit}")
        return
    if user.body:
        user.targets = targets_service.calculate(user.body, user.goal, user.gym_days or [])
    else:
        user.targets = None


# ---------- Routes ----------
@router.post("/session", status_code=201, response_model=SessionOut)
def create_session(payload: SessionIn, request: Request, db: DB) -> SessionOut:
    """Demo only. Everyone else has an account: routes/account.py."""
    limit_new_users(request)
    community.ensure_samples(db)
    token = new_token()
    user = User(
        id=str(uuid.uuid4()),
        token_hash=hash_token(token),
        lang=payload.lang,
        gym_days=[],
        targets_custom=False,
        is_demo=True,
        created_at=now_ist(),
    )
    demo.apply_profile(user)
    db.add(user)
    db.flush()
    demo.build(db, user)
    community.join_demo(db, user)
    db.commit()
    return SessionOut(token=token, user=user_out(db, user))


@router.get("/me", response_model=UserOut)
def get_me(user: CurrentUser, db: DB) -> UserOut:
    return user_out(db, user)


@router.patch("/me", response_model=UserOut)
def patch_me(payload: MePatch, user: CurrentUser, db: DB) -> UserOut:
    data = payload.model_dump(exclude_unset=True)
    was_set_up = is_set_up(user)
    old_schedule = (list(user.gym_days or []), user.gym_time)

    for required in ("lang", "gym_days"):
        if required in data and data[required] is None:
            raise invalid_request(f"{required} can't be null")

    if "name" in data:
        user.name = (data["name"] or "").strip() or None
        profile = db.get(Profile, user.id)
        if profile and user.name:
            profile.name = user.name
    if "lang" in data:
        user.lang = data["lang"]
    if "goal" in data:
        user.goal = data["goal"]
    if "gym_days" in data:
        user.gym_days = sort_days(data["gym_days"])
    if "gym_time" in data:
        user.gym_time = data["gym_time"]
    if "diet" in data:
        user.diet = data["diet"]
    if "body" in data:
        user.body = data["body"]
    if "targets" in data:
        if data["targets"] is None:
            user.targets_custom = False
        else:
            user.targets_custom = True
            user.targets = targets_service.round_nutrition(data["targets"])

    refresh_targets(user)
    # Create the next 14 days of workouts when the last answer is in or the schedule changes.
    schedule_changed = (list(user.gym_days or []), user.gym_time) != old_schedule
    if is_set_up(user) and (not was_set_up or schedule_changed):
        planner.reschedule(db, user)
    db.commit()
    return user_out(db, user)


@router.delete("/me", status_code=204)
def delete_me(user: CurrentUser, db: DB) -> Response:
    uid = user.id
    workout_ids = select(Workout.id).where(Workout.user_id == uid)
    exercise_ids = select(WorkoutExercise.id).where(WorkoutExercise.workout_id.in_(workout_ids))
    db.execute(delete(WorkoutSet).where(WorkoutSet.workout_exercise_id.in_(exercise_ids)))
    db.execute(delete(WorkoutExercise).where(WorkoutExercise.workout_id.in_(workout_ids)))
    db.execute(delete(Workout).where(Workout.user_id == uid))
    for model in (FoodEntry, Checkin, Sankalp, Speech, Report, LessonRead, AiUsage):
        db.execute(delete(model).where(model.user_id == uid))
    community.delete_everything(db, uid)
    accounts.delete_account(db, uid)
    db.execute(delete(User).where(User.id == uid))
    db.commit()
    return Response(status_code=204)


@router.get("/languages", response_model=list[Language])
def languages() -> list[Language]:
    return [Language(id=lang, name=name) for lang, name in LANGUAGE_NAMES.items()]
