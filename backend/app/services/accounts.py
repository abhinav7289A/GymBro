"""Accounts: an email and password, or Google. Demo users have none.

Email addresses aren't confirmed, because the app has no way to send email. So Google never signs
someone in to an account that was made with a password, even when the address is the same: whoever
typed that address first may not own it.
"""

import base64
import hashlib
import hmac
import logging
import os
import re
import uuid

import httpx
from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import config
from app.auth import hash_token, new_token
from app.errors import ApiError, invalid_request
from app.models import Account, Login, User

log = logging.getLogger("gymbro.accounts")

EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
GOOGLE_URL = "https://oauth2.googleapis.com/tokeninfo"
GOOGLE_ISSUERS = ("accounts.google.com", "https://accounts.google.com")
SCRYPT = (2**14, 8, 5)  # OWASP's setting for 16 MB of memory


# ---------- Passwords ----------
def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, maxmem=64 * 1024 * 1024)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    b64 = [base64.b64encode(x).decode() for x in (salt, _scrypt(password, salt, *SCRYPT))]
    return "$".join([*map(str, SCRYPT), *b64])


def password_matches(password: str, stored: str) -> bool:
    n, r, p, salt, digest = stored.split("$")
    return hmac.compare_digest(_scrypt(password, base64.b64decode(salt), int(n), int(r), int(p)), base64.b64decode(digest))


# ---------- Signing in ----------
def _email_taken() -> ApiError:
    return ApiError(409, "email_taken", "This email already has an account that signs in another way")


def clean_email(email: str) -> str:
    email = email.strip().lower()
    if not EMAIL.fullmatch(email):
        raise invalid_request("email isn't valid")
    return email


def open_session(db: Session, user: User) -> str:
    """A new token for this device. Other devices stay signed in. The caller commits."""
    token = new_token()
    db.add(Login(token_hash=hash_token(token), user_id=user.id, created_at=config.now_ist()))
    return token


def _create(db: Session, lang: str, name: str | None = None, **account) -> tuple[User, str]:
    now = config.now_ist()
    # users.token_hash is only used by demo sessions; here it belongs to a token nobody has.
    user = User(id=str(uuid.uuid4()), token_hash=hash_token(new_token()), name=name, lang=lang, gym_days=[],
                targets_custom=False, is_demo=False, created_at=now)
    db.add(user)
    db.add(Account(user_id=user.id, created_at=now, **account))
    token = open_session(db, user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _email_taken() from None
    return user, token


def sign_up(db: Session, email: str, password: str, lang: str) -> tuple[User, str]:
    email = clean_email(email)
    if db.scalar(select(Account).where(Account.email == email)):
        raise _email_taken()
    return _create(db, lang, email=email, password_hash=hash_password(password))


def sign_in(db: Session, email: str, password: str) -> tuple[User, str]:
    account = db.scalar(select(Account).where(Account.email == email.strip().lower()))
    if account is None or account.password_hash is None:
        hash_password(password)  # take as long as a real check, so timing doesn't reveal who has an account
        ok = False
    else:
        ok = password_matches(password, account.password_hash)
    if not ok:
        raise ApiError(401, "wrong_login", "Email or password is wrong")
    user = db.get(User, account.user_id)
    token = open_session(db, user)
    db.commit()
    return user, token


def sign_out(db: Session, token: str) -> None:
    db.execute(delete(Login).where(Login.token_hash == hash_token(token)))
    db.commit()


# ---------- Google ----------
def google_claims(credential: str) -> dict:
    """Google checks the token's signature and expiry; we check that it was made for this app."""
    failed = ApiError(401, "google_failed", "Google didn't accept this sign-in")
    if not config.settings.google_client_id:
        raise failed
    try:
        r = httpx.post(GOOGLE_URL, data={"id_token": credential}, timeout=10)  # POST keeps the token out of logs
    except httpx.HTTPError as e:
        log.warning("Google sign-in check failed: %s", type(e).__name__)
        raise ApiError(503, "google_failed", "Google can't be reached", retryable=True) from None
    if r.status_code >= 500:
        raise ApiError(503, "google_failed", "Google can't be reached", retryable=True)
    if r.status_code != 200:
        raise failed
    claims = r.json()
    if (claims.get("aud") != config.settings.google_client_id or claims.get("iss") not in GOOGLE_ISSUERS
            or str(claims.get("email_verified")).lower() != "true" or not claims.get("sub") or not claims.get("email")):
        raise failed
    return claims


def google(db: Session, credential: str, lang: str) -> tuple[User, str]:
    """Sign in, or make an account the first time."""
    claims = google_claims(credential)
    email = claims["email"].strip().lower()
    account = db.scalar(select(Account).where(Account.google_sub == claims["sub"]))
    if account is not None:
        user = db.get(User, account.user_id)
        token = open_session(db, user)
        db.commit()
        return user, token
    if db.scalar(select(Account).where(Account.email == email)):
        raise _email_taken()
    name = (claims.get("name") or "").strip()[:50] or None
    return _create(db, lang, name, email=email, google_sub=claims["sub"])


def delete_account(db: Session, user_id: str) -> None:
    """For "Delete my data". The caller commits."""
    db.execute(delete(Login).where(Login.user_id == user_id))
    db.execute(delete(Account).where(Account.user_id == user_id))


def user_for_token(db: Session, token: str) -> User | None:
    hashed = hash_token(token)
    signed_in = select(Login.user_id).where(Login.token_hash == hashed)
    return db.scalar(select(User).where(or_(User.token_hash == hashed, User.id.in_(signed_in))))
