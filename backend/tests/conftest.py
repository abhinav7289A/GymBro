import os
import uuid

# Set before the app is imported: an in-memory database, a known admin token and no Sarvam key.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["ADMIN_TOKEN"] = "test-admin-token"
os.environ["SARVAM_API_KEY"] = ""
for name in ("TRUST_PROXY", "GOOGLE_CLIENT_ID", "YOUTUBE_API_KEY", "DAILY_AGENT", "AGENT_PUBLISH_GUIDES"):
    os.environ[name] = ""  # whatever .env says, tests search nothing and schedule nothing

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import models  # noqa: E402,F401
from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.routes.account import email_limiter, sign_in_limiter  # noqa: E402
from app.routes.session import session_limiter  # noqa: E402
from app.services import accounts, sarvam  # noqa: E402
from tests.fakes import FakeSarvam  # noqa: E402

accounts.SCRYPT = (2, 8, 1)  # real password hashing is slow on purpose


@pytest.fixture(autouse=True)
def content_dir(tmp_path, monkeypatch):
    """Lessons and guides go to a temporary folder; background jobs run at once."""
    from app.services import lessons, pipeline

    folder = tmp_path / "content"
    monkeypatch.setattr(lessons, "CONTENT_DIR", folder)
    monkeypatch.setattr(pipeline, "run_job", lambda fn: fn())
    return folder


@pytest.fixture(autouse=True)
def fake_sarvam():
    """Every test gets a fresh fake, so no test can reach the real Sarvam."""
    fake = FakeSarvam()
    sarvam.use(fake)
    yield fake
    sarvam.use(FakeSarvam())


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    session_limiter.reset()
    sign_in_limiter.reset()
    email_limiter.reset()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def clock(monkeypatch):
    """A controllable clock. Starts on Monday 28 December 2026, 06:00 IST."""
    from datetime import datetime, timezone

    from app import config

    class Clock:
        def __init__(self) -> None:
            self.now = datetime(2026, 12, 28, 6, 0, tzinfo=config.IST)

        def set_ist(self, *args) -> None:
            self.now = datetime(*args, tzinfo=config.IST)

        def set_utc(self, *args) -> None:
            self.now = datetime(*args, tzinfo=timezone.utc)

    c = Clock()
    monkeypatch.setattr(config, "utc_now", lambda: c.now.astimezone(timezone.utc))
    return c


@pytest.fixture
def new_user(client):
    """Create a user and return (auth headers, user JSON)."""

    def _make(lang: str = "en", demo: bool = False):
        if demo:
            r = client.post("/api/session", json={"lang": lang, "demo": True})
        else:
            email = f"{uuid.uuid4().hex}@example.com"
            r = client.post("/api/account/signup", json={"email": email, "password": "correct horse", "lang": lang})
        assert r.status_code == 201, r.text
        data = r.json()
        return {"Authorization": f"Bearer {data['token']}"}, data["user"]

    return _make
