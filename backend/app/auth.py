"""Bearer tokens for users and X-Admin-Token for admin endpoints."""

import hashlib
import hmac
import secrets
from typing import Annotated

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.errors import unauthorized
from app.models import User


def new_token() -> str:
    """32 random bytes, URL-safe text."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def current_user(
    db: Annotated[Session, Depends(get_db)],
    authorization: Annotated[str | None, Header()] = None,
) -> User:
    if not authorization:
        raise unauthorized()
    scheme, _, token = authorization.partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token:
        raise unauthorized()
    from app.services.accounts import user_for_token  # here, because accounts needs this module

    user = user_for_token(db, token)
    if user is None:
        raise unauthorized()
    return user


def require_admin(x_admin_token: Annotated[str | None, Header()] = None) -> None:
    expected = settings.admin_token
    if not expected or not x_admin_token:
        raise unauthorized("Admin token missing or admin disabled")
    if not hmac.compare_digest(x_admin_token.encode("utf-8"), expected.encode("utf-8")):
        raise unauthorized("Admin token wrong")


CurrentUser = Annotated[User, Depends(current_user)]
DB = Annotated[Session, Depends(get_db)]
