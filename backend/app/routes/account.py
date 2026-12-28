"""Accounts: /api/account. Rules are in services/accounts.py."""

from typing import Annotated

from fastapi import APIRouter, Header, Request, Response

from app.auth import DB, CurrentUser
from app.config import settings
from app.errors import ApiError
from app.routes.session import RateLimiter, client_ip, limit_new_users, user_out
from app.schemas import AccountOptions, GoogleIn, SessionOut, SignInIn, SignUpIn
from app.services import accounts

router = APIRouter(prefix="/api/account", tags=["account"])

sign_in_limiter = RateLimiter(limit=10, window=900)
email_limiter = RateLimiter(limit=30, window=900)  # from all addresses together, since an address can be faked


@router.get("/options", response_model=AccountOptions)
def options() -> AccountOptions:
    return AccountOptions(google_client_id=settings.google_client_id or None)


@router.post("/signup", status_code=201, response_model=SessionOut)
def sign_up(payload: SignUpIn, request: Request, db: DB) -> SessionOut:
    limit_new_users(request)
    user, token = accounts.sign_up(db, payload.email, payload.password, payload.lang)
    return SessionOut(token=token, user=user_out(db, user))


@router.post("/signin", response_model=SessionOut)
def sign_in(payload: SignInIn, request: Request, db: DB) -> SessionOut:
    email = payload.email.strip().lower()
    if not (sign_in_limiter.allow(f"{client_ip(request)}|{email}") and email_limiter.allow(email)):
        raise ApiError(429, "too_many_tries", "Too many sign-in attempts")
    user, token = accounts.sign_in(db, payload.email, payload.password)
    return SessionOut(token=token, user=user_out(db, user))


@router.post("/google", response_model=SessionOut)
def google(payload: GoogleIn, db: DB) -> SessionOut:
    user, token = accounts.google(db, payload.credential, payload.lang)
    return SessionOut(token=token, user=user_out(db, user))


@router.post("/signout", status_code=204)
def sign_out(_: CurrentUser, db: DB, authorization: Annotated[str, Header()]) -> Response:
    accounts.sign_out(db, authorization.partition(" ")[2].strip())
    return Response(status_code=204)
