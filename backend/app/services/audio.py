"""ffmpeg helpers and stored speech.

Uploaded audio is written to a temporary file only so ffmpeg can decode it, and deleted
straight away. It is never saved or logged.
"""

import os
import re
import secrets
import subprocess
import tempfile
import threading
import zlib
from pathlib import Path

import imageio_ffmpeg
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.config import BRO_VOICES
from app.db import SessionLocal
from app.errors import invalid_request, not_found
from app.models import Speech
from app.services import sarvam

FFMPEG_TIMEOUT = 15
_TIME = re.compile(rb"time=(\d+):(\d{2}):(\d{2}(?:\.\d+)?)")


def ffmpeg_exe() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def audio_duration(data: bytes, suffix: str) -> float:
    """Decode the whole recording and return its length in seconds.

    Decoding, rather than reading the header, matters because browser recordings
    (webm from MediaRecorder) often have no duration in their header.
    """
    fd, path = tempfile.mkstemp(suffix=suffix)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        try:
            result = subprocess.run(
                [ffmpeg_exe(), "-hide_banner", "-nostdin", "-stats", "-i", path, "-vn", "-f", "null", "-"],
                capture_output=True,
                timeout=FFMPEG_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            raise invalid_request("Audio took too long to decode") from None
    finally:
        try:
            os.remove(path)
        except OSError:
            pass

    times = _TIME.findall(result.stderr)
    if result.returncode != 0 or not times:
        raise invalid_request("Audio could not be decoded")
    hours, minutes, seconds = times[-1]
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def join_mp3(parts: list[bytes]) -> bytes:
    """Join MP3 parts into one file with ffmpeg's concat demuxer, without re-encoding."""
    if len(parts) == 1:
        return parts[0]
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        lines = []
        for i, part in enumerate(parts):
            part_path = folder / f"part{i}.mp3"
            part_path.write_bytes(part)
            lines.append(f"file '{part_path.as_posix()}'")
        list_path = folder / "list.txt"
        list_path.write_text("\n".join(lines), encoding="utf-8")
        out_path = folder / "joined.mp3"
        result = subprocess.run(
            [ffmpeg_exe(), "-hide_banner", "-nostdin", "-y", "-f", "concat", "-safe", "0",
             "-i", str(list_path), "-c", "copy", str(out_path)],
            capture_output=True,
            timeout=60,
        )
        if result.returncode == 0 and out_path.exists():
            return out_path.read_bytes()
    # MP3 frames can also be played back to back, so this is a safe fallback.
    return b"".join(parts)


# ---------- Stored speech ----------
def speech_url(speech_id: str) -> str:
    return f"/api/speech/{speech_id}.mp3"


def create_speech(db: Session, *, user_id: str | None, lang: str, text: str, voice: str | None = None) -> Speech:
    """Instant: the audio is made on the first request for it. The caller commits."""
    row = Speech(
        id=secrets.token_urlsafe(16),
        user_id=user_id,
        lang=lang,
        voice=voice or BRO_VOICES[lang],
        text=text,
        audio=None,
    )
    db.add(row)
    return row


# Striped locks: two requests for the same speech wait for each other, so Sarvam is paid once.
# This covers one server process, which is how the app is deployed.
_LOCKS = [threading.Lock() for _ in range(64)]


def _lock_for(speech_id: str) -> threading.Lock:
    return _LOCKS[zlib.crc32(speech_id.encode()) % len(_LOCKS)]


def ensure_audio(speech_id: str, session_factory: sessionmaker[Session] = SessionLocal) -> bytes:
    with session_factory() as db:
        row = db.get(Speech, speech_id)
        if row is None:
            raise not_found()
        if row.audio is not None:
            return row.audio

    with _lock_for(speech_id):
        with session_factory() as db:
            row = db.get(Speech, speech_id)
            if row is None:
                raise not_found()
            if row.audio is not None:  # made while we waited
                return row.audio

            # The same words in the same voice were recorded before (fixed messages): reuse them.
            audio = db.scalar(
                select(Speech.audio)
                .where(
                    Speech.lang == row.lang,
                    Speech.voice == row.voice,
                    Speech.text == row.text,
                    Speech.audio.is_not(None),
                )
                .limit(1)
            )
            if audio is None:
                sarvam.charge(row.user_id, session_factory)
                audio = join_mp3(sarvam.get_sarvam().speak(row.text, row.lang, row.voice))
            row.audio = audio
            db.commit()
            return audio
