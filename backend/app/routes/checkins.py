"""Comeback Coach: start a check-in, reply, choose."""

from fastapi import APIRouter
from sqlalchemy import select

from app.auth import DB, CurrentUser
from app.errors import not_found
from app.models import Checkin
from app.schemas import CheckinOut, CheckinStart, ChooseIn, ChooseOut, ReplyIn
from app.services import coach, planner

router = APIRouter(prefix="/api", tags=["coach"])


def load_checkin(db: DB, user_id: str, checkin_id: str) -> Checkin:
    c = db.scalar(select(Checkin).where(Checkin.id == checkin_id, Checkin.user_id == user_id))
    if c is None:
        raise not_found("Check-in not found")
    return c


@router.post("/checkins", status_code=201, response_model=CheckinOut)
def start_checkin(payload: CheckinStart, user: CurrentUser, db: DB) -> CheckinOut:
    return coach.checkin_out(coach.start(db, user, payload.workout_id), user.lang)


@router.post("/checkins/{checkin_id}/reply", response_model=CheckinOut)
def reply_checkin(checkin_id: str, payload: ReplyIn, user: CurrentUser, db: DB) -> CheckinOut:
    c = load_checkin(db, user.id, checkin_id)
    return coach.checkin_out(coach.reply(db, user, c, payload.text, payload.reason), user.lang)


@router.post("/checkins/{checkin_id}/choose", response_model=ChooseOut)
def choose_checkin(checkin_id: str, payload: ChooseIn, user: CurrentUser, db: DB) -> ChooseOut:
    planner.refresh_missed(db, user.id)
    c = load_checkin(db, user.id, checkin_id)
    c, workout = coach.choose(db, user, c, payload.choice)
    return ChooseOut(
        checkin=coach.checkin_out(c, user.lang),
        workout=planner.serialize(db, user, [workout])[0],
    )
