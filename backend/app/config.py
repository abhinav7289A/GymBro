"""Settings, read from environment variables and backend/.env."""

import logging
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger("gymbro")

BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BACKEND_DIR / ".env"


def _load_env_file(path: Path) -> None:
    """Load KEY=VALUE lines. Real environment variables win over the file."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


_load_env_file(ENV_FILE)


def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    return int(raw) if raw else default


def _on(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in ("on", "1", "true", "yes")


def google_client_id(value: str) -> str:
    """Every visitor's browser gets this, so refuse anything else, such as the client secret pasted by mistake."""
    value = value.strip()
    if value and not value.endswith(".apps.googleusercontent.com"):
        log.error("GOOGLE_CLIENT_ID is ignored: it must end in .apps.googleusercontent.com. Never put the client secret here.")
        return ""
    return value


class Settings:
    def __init__(self) -> None:
        self.sarvam_api_key = os.getenv("SARVAM_API_KEY", "").strip()
        self.admin_token = os.getenv("ADMIN_TOKEN", "").strip()
        self.database_url = os.getenv("DATABASE_URL", "").strip() or "sqlite:///./gymbro.db"
        self.ai_calls_per_user = _int("AI_CALLS_PER_USER", 40)
        self.ai_calls_total = _int("AI_CALLS_TOTAL", 1000)
        self.youtube_api_key = os.getenv("YOUTUBE_API_KEY", "").strip()
        self.trust_proxy = _on("TRUST_PROXY")  # on when Vercel passes requests on: see client_ip
        self.google_client_id = google_client_id(os.getenv("GOOGLE_CLIENT_ID", ""))  # empty hides the Google button
        # The agent spends AI credits by itself, so both are off until someone turns them on.
        self.daily_agent = _on("DAILY_AGENT")
        self.agent_publish_guides = _on("AGENT_PUBLISH_GUIDES")
        self.ncbi_email = os.getenv("NCBI_EMAIL", "").strip()


settings = Settings()

# ---------- Time ----------
# India has no daylight saving time, so a fixed offset is exact and needs no tz database.
IST = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")


def utc_now() -> datetime:
    """The real clock. Tests replace this to check behaviour around midnight IST."""
    return datetime.now(timezone.utc)


def now_ist() -> datetime:
    return utc_now().astimezone(IST)


def today_ist() -> date:
    return now_ist().date()


# ---------- Languages and voices ----------
LANGUAGE_NAMES = {"en": "English", "hi": "हिन्दी", "bn": "বাংলা"}
LANG_CODES = {"en": "en-IN", "hi": "hi-IN", "bn": "bn-IN"}
BRO_VOICES = {
    "en": "shubh_enhi_companion",
    "hi": "kabir_hi_conversational",
    "bn": "arnab_bn_conversation",
}
LESSON_VOICES = {
    "en": "simran_en_edtech",
    "hi": "ritu_hi_edtech",
    "bn": "roopa_bn_conversational",
}
