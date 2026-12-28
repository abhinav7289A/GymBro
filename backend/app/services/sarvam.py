"""All Sarvam calls, behind one small class so tests can replace it.

Signatures checked against sarvamai 0.1.52. The SDK's own retries are switched off
(max_retries=0) because it doesn't retry timeouts; call_with_retry retries once on a
timeout, a network error, 408, 429 or 5xx, then raises AiUnavailable.

Never log user text, transcripts or audio here. Logs carry the job name and status only.
"""

import base64
import logging
import math
from collections.abc import Callable
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError
from sarvamai.core.api_error import ApiError as SarvamApiError
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.config import LANG_CODES, settings, today_ist
from app.db import SessionLocal
from app.errors import AiUnavailable, daily_limit
from app.models import AiUsage
from app.services.text import split_text

log = logging.getLogger("gymbro.sarvam")

# Timeouts in seconds.
STT_TIMEOUT = 15
PRISM_TIMEOUT = 5
CHAT_TIMEOUT = 20
TTS_TIMEOUT = 20
LESSON_TIMEOUT = 120

# Request limits.
TTS_SPLIT = 2400
TRANSLATE_SPLIT = 950
MAX_KEYTERMS = 50
MAX_KEYTERM_LENGTH = 64

CHAT_MODEL = "sarvam-105b"
PRISM_MODEL = "sarvam-prism"
STT_MODEL = "saaras:v4"
TTS_MODEL = "bulbul:v4-flash"
TRANSLATE_MODEL = "mayura:v1"

T = TypeVar("T", bound=BaseModel)


def _retryable(status: int) -> bool:
    return status in (408, 429) or status >= 500


def call_with_retry(job: str, fn: Callable[[dict], Any], timeout: float) -> Any:
    """Run fn(request_options), retrying once on a temporary failure."""
    options = {"timeout_in_seconds": max(1, math.ceil(timeout)), "max_retries": 0}
    for attempt in (1, 2):
        try:
            return fn(options)
        except httpx.TransportError as exc:  # includes timeouts
            log.warning("Sarvam %s attempt %d failed: %s", job, attempt, type(exc).__name__)
        except SarvamApiError as exc:
            status = exc.status_code or 0
            log.warning("Sarvam %s attempt %d failed with HTTP %s", job, attempt, status)
            if status == 402:
                raise AiUnavailable("Sarvam credits have run out. Add credits in the Sarvam dashboard, then try again") from None
            if not _retryable(status):
                break
        except Exception as exc:  # unexpected SDK or parsing error: don't retry
            log.warning("Sarvam %s failed: %s", job, type(exc).__name__)
            break
    raise AiUnavailable(f"Sarvam {job} failed")


def _json_part(content: str) -> str:
    """The text between the first { and the last }, so code fences don't break parsing."""
    start, end = content.find("{"), content.rfind("}")
    return content[start : end + 1] if start >= 0 and end > start else content


def json_schema(schema: type[BaseModel]) -> dict:
    """The schema in strict form: every field is required and nothing extra is allowed."""
    def strict(node: Any) -> Any:
        if isinstance(node, list):
            return [strict(n) for n in node]
        if not isinstance(node, dict):
            return node
        out = {k: strict(v) for k, v in node.items() if k != "default"}
        if isinstance(out.get("properties"), dict):
            out.update(required=list(out["properties"]), additionalProperties=False)
        return out

    return strict(schema.model_json_schema())


class SarvamService:
    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = settings.sarvam_api_key if api_key is None else api_key
        self._client: Any = None

    @property
    def client(self) -> Any:
        if self._client is None:
            if not self._api_key:
                raise AiUnavailable("SARVAM_API_KEY is not set")
            from sarvamai import SarvamAI

            self._client = SarvamAI(api_subscription_key=self._api_key)
        return self._client

    # ---------- Speech to text ----------
    def transcribe(
        self, audio: bytes, filename: str, mime: str, lang: str, keyterms: list[str] | None = None
    ) -> str:
        client = self.client
        kwargs: dict[str, Any] = {
            "file": (filename, audio, mime),
            "model": STT_MODEL,
            "mode": "codemix",
            "language_code": LANG_CODES[lang],
        }
        terms = [t.strip()[:MAX_KEYTERM_LENGTH] for t in (keyterms or []) if t.strip()][:MAX_KEYTERMS]
        if terms:
            kwargs["keyterms"] = terms
        result = call_with_retry(
            "speech_to_text",
            lambda o: client.speech_to_text.transcribe(**kwargs, request_options=o),
            STT_TIMEOUT,
        )
        return (result.transcript or "").strip()

    # ---------- Prism ----------
    def decide(self, state: Any, questions: dict, timeout: float = PRISM_TIMEOUT) -> dict[str, Any]:
        """Returns {id: probability of yes} for noul questions and
        {id: {"choice": str, "probabilities": {option: p}}} for choice questions."""
        client = self.client
        result = call_with_retry(
            "prism",
            lambda o: client.decisions.create(
                model=PRISM_MODEL, state=state, questions=questions, request_options=o
            ),
            timeout,
        )
        answers: dict[str, Any] = {}
        for key, answer in result.answers.items():
            if answer.type == "noul":
                answers[key] = float(answer.noul)
            elif answer.type == "choice":
                answers[key] = {"choice": answer.choice, "probabilities": dict(answer.probabilities)}
            else:
                answers[key] = answer.model_dump()
        return answers

    # ---------- Chat ----------
    def chat_json(
        self,
        *,
        system: str,
        user: str,
        schema: type[T],
        max_tokens: int,
        timeout: float = CHAT_TIMEOUT,
    ) -> T:
        """Ask for JSON, validate it with `schema`, and ask once more if it's invalid."""
        client = self.client
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        # json_object only promises valid JSON; json_schema also promises these fields.
        shape = {"type": "json_schema", "json_schema": {
            "name": schema.__name__, "schema": json_schema(schema), "strict": True}}
        for attempt in (1, 2):
            result = call_with_retry(
                "chat",
                lambda o: client.chat.completions(
                    messages=messages,
                    model=CHAT_MODEL,
                    reasoning_effort=None,  # sent as null: reasoning off
                    max_tokens=max_tokens,
                    response_format=shape,
                    request_options=o,
                ),
                timeout,
            )
            content = result.choices[0].message.content if result.choices else None
            try:
                return schema.model_validate_json(_json_part(content or ""))
            except ValidationError as exc:
                # Places and rules only: the reply itself may repeat what a user said.
                problems = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'reply'}: {e['type']}" for e in exc.errors()[:5])
                log.warning("Sarvam chat returned invalid %s JSON (attempt %d): %s", schema.__name__, attempt, problems)
                messages = messages[:2] + [
                    {"role": "assistant", "content": content or "{}"},
                    {"role": "user", "content": f"That reply had the wrong shape ({problems}). Send the whole JSON again, corrected."}]
        raise AiUnavailable("Sarvam chat returned invalid JSON twice")

    # ---------- Translate ----------
    def translate(self, text: str, source: str, target: str, timeout: float = LESSON_TIMEOUT) -> str:
        client = self.client
        parts = []
        for chunk in split_text(text, TRANSLATE_SPLIT):
            result = call_with_retry(
                "translate",
                lambda o, c=chunk: client.text.translate(
                    input=c,
                    source_language_code=LANG_CODES[source],
                    target_language_code=LANG_CODES[target],
                    model=TRANSLATE_MODEL,
                    mode="modern-colloquial",
                    numerals_format="international",
                    request_options=o,
                ),
                timeout,
            )
            parts.append(result.translated_text.strip())
        return " ".join(parts)

    # ---------- Text to speech ----------
    def speak(self, text: str, lang: str, voice: str, timeout: float = TTS_TIMEOUT) -> list[bytes]:
        """MP3 parts, one or more per chunk of text. Join them with audio.join_mp3."""
        client = self.client
        parts: list[bytes] = []
        for chunk in split_text(text, TTS_SPLIT):
            result = call_with_retry(
                "text_to_speech",
                lambda o, c=chunk: client.text_to_speech.convert(
                    text=c,
                    language_code=LANG_CODES[lang],
                    speaker=voice,
                    model=TTS_MODEL,
                    speech_sample_rate=24000,
                    output_audio_codec="mp3",
                    request_options=o,
                ),
                timeout,
            )
            parts.extend(base64.b64decode(a) for a in result.audios)
        if not parts:
            raise AiUnavailable("Sarvam text_to_speech returned no audio")
        return parts


# ---------- The shared instance; tests swap in a fake with use() ----------
_instance: Any = None


def get_sarvam() -> Any:
    global _instance
    if _instance is None:
        _instance = SarvamService()
    return _instance


def use(service: Any) -> None:
    global _instance
    _instance = service


# ---------- Daily AI limits ----------
SYSTEM_USER = "_system"  # lesson jobs: counted, but not limited


def charge(user_id: str | None, session_factory: sessionmaker[Session] = SessionLocal) -> None:
    """Count one AI call for today, or raise daily_limit. Uses its own database session."""
    today = today_ist()
    key = user_id or SYSTEM_USER
    with session_factory() as db:
        if user_id:
            total = db.scalar(
                select(func.coalesce(func.sum(AiUsage.count), 0)).where(
                    AiUsage.date == today, AiUsage.user_id != SYSTEM_USER
                )
            )
            if total >= settings.ai_calls_total:
                raise daily_limit("The app's AI limit for today is reached")
            used = db.scalar(
                select(AiUsage.count).where(AiUsage.user_id == key, AiUsage.date == today)
            )
            if (used or 0) >= settings.ai_calls_per_user:
                raise daily_limit()

        increment = (
            update(AiUsage)
            .where(AiUsage.user_id == key, AiUsage.date == today)
            .values(count=AiUsage.count + 1)
        )
        if db.execute(increment).rowcount == 0:
            db.add(AiUsage(user_id=key, date=today, count=1))
        try:
            db.commit()
        except IntegrityError:  # another request created today's row first
            db.rollback()
            db.execute(increment)
            db.commit()
