"""Voice: POST /api/transcribe and GET /api/speech/{id}.mp3."""

import re
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Header, Response, UploadFile
from pydantic import BaseModel

from app.auth import CurrentUser
from app.errors import ApiError, error_response, invalid_request, not_found
from app.services import audio as audio_service
from app.services import sarvam
from app.services.food import food_keyterms

router = APIRouter(prefix="/api", tags=["voice"])

MAX_AUDIO_BYTES = 5 * 1024 * 1024
MAX_AUDIO_SECONDS = 25
# Recordings stopped automatically at 25 s can decode a few milliseconds longer.
DURATION_TOLERANCE = 0.5

# Accepted types, with the file suffix ffmpeg gets and the type Sarvam gets.
AUDIO_TYPES = {
    "audio/webm": (".webm", "audio/webm"),
    "audio/mp4": (".mp4", "audio/mp4"),
    "audio/ogg": (".ogg", "audio/ogg"),
    "audio/wav": (".wav", "audio/wav"),
    "audio/x-wav": (".wav", "audio/wav"),
    "audio/wave": (".wav", "audio/wav"),
    "audio/vnd.wave": (".wav", "audio/wav"),
}

SPEECH_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


class TranscribeOut(BaseModel):
    text: str


def clean_mime(raw: str | None) -> str:
    """'audio/webm;codecs=opus' -> 'audio/webm'."""
    return (raw or "").split(";", 1)[0].strip().lower()


@router.post("/transcribe", response_model=TranscribeOut)
def transcribe(
    user: CurrentUser,
    audio: Annotated[UploadFile, File()],
    context: Annotated[Literal["coach", "food"], Form()],
) -> TranscribeOut:
    mime = clean_mime(audio.content_type)
    if mime not in AUDIO_TYPES:
        raise invalid_request("Audio must be webm, mp4, ogg or wav")
    suffix, sarvam_mime = AUDIO_TYPES[mime]

    data = audio.file.read(MAX_AUDIO_BYTES + 1)
    if len(data) > MAX_AUDIO_BYTES:
        raise ApiError(413, "audio_too_long", "Audio is over 5 MB")
    if not data:
        raise ApiError(422, "no_speech", "Audio is empty")

    seconds = audio_service.audio_duration(data, suffix)
    if seconds > MAX_AUDIO_SECONDS + DURATION_TOLERANCE:
        raise ApiError(413, "audio_too_long", "Audio is over 25 seconds")

    keyterms = food_keyterms(user.lang) if context == "food" else []
    sarvam.charge(user.id)
    text = sarvam.get_sarvam().transcribe(data, f"audio{suffix}", sarvam_mime, user.lang, keyterms)
    if not text.strip():
        raise ApiError(422, "no_speech", "No words were heard")
    return TranscribeOut(text=text.strip())


INVALID_RANGE = (-1, -1)


def parse_range(header: str | None, total: int) -> tuple[int, int] | None:
    """(start, end) inclusive, INVALID_RANGE, or None to send the whole file."""
    if not header:
        return None
    match = re.fullmatch(r"\s*bytes=(\d*)-(\d*)\s*", header)
    if not match:
        return None  # several ranges or another unit: send the whole file
    first, last = match.groups()
    if not first and not last:
        return None
    if not first:  # the last N bytes
        length = int(last)
        if length == 0:
            return INVALID_RANGE
        return max(0, total - length), total - 1
    start = int(first)
    end = min(int(last), total - 1) if last else total - 1
    if start >= total or start > end:
        return INVALID_RANGE
    return start, end


@router.api_route("/speech/{speech_id}.mp3", methods=["GET", "HEAD"], response_class=Response)
def speech(speech_id: str, range_header: Annotated[str | None, Header(alias="range")] = None) -> Response:
    if not SPEECH_ID.fullmatch(speech_id):
        raise not_found()
    data = audio_service.ensure_audio(speech_id)
    total = len(data)
    headers = {"Accept-Ranges": "bytes", "Cache-Control": "private, max-age=86400"}

    byte_range = parse_range(range_header, total)
    if byte_range is None:
        return Response(content=data, media_type="audio/mpeg", headers=headers)
    if byte_range == INVALID_RANGE:
        return error_response(
            416, "invalid_request", "Range not satisfiable",
            headers={**headers, "Content-Range": f"bytes */{total}"},
        )
    start, end = byte_range
    headers["Content-Range"] = f"bytes {start}-{end}/{total}"
    return Response(content=data[start : end + 1], status_code=206, media_type="audio/mpeg", headers=headers)
