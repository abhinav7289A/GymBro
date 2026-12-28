"""Sankalp: read, make and delete the promise. Rules are in services/sankalp.py."""

from fastapi import APIRouter, Response
from sqlalchemy import delete

from app.auth import DB, CurrentUser
from app.models import Sankalp
from app.schemas import SankalpIn, SankalpOut, SankalpResult
from app.services import sankalp

router = APIRouter(prefix="/api", tags=["sankalp"])


@router.get("/sankalp", response_model=SankalpOut | None)
def get_sankalp(user: CurrentUser, db: DB) -> SankalpOut | None:
    s = db.get(Sankalp, user.id)
    return sankalp.out(s, user.lang) if s else None


@router.put("/sankalp", response_model=SankalpResult)
def put_sankalp(payload: SankalpIn, user: CurrentUser, db: DB) -> SankalpResult:
    return sankalp.make(db, user, payload.promise, payload.obstacle, payload.reason)


@router.delete("/sankalp", status_code=204)
def delete_sankalp(user: CurrentUser, db: DB) -> Response:
    db.execute(delete(Sankalp).where(Sankalp.user_id == user.id))
    db.commit()
    return Response(status_code=204)
