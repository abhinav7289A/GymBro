"""Home: GET /api/home."""

from fastapi import APIRouter

from app.auth import DB, CurrentUser
from app.schemas import HomeOut
from app.services import home as home_service

router = APIRouter(prefix="/api", tags=["home"])


@router.get("/home", response_model=HomeOut)
def get_home(user: CurrentUser, db: DB) -> HomeOut:
    return home_service.home(db, user)
