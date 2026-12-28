"""Feature 2: /api/transcribe and /api/speech."""

import threading

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.db import Base, SessionLocal
from app.services import audio as audio_service
from tests.fakes import FAKE_MP3, FakeSarvam, make_wav
from tests.test_base import assert_error


def post_audio(client, headers, data, mime="audio/webm;codecs=opus", context="coach"):
    return client.post(
        "/api/transcribe",
        headers=headers,
        files={"audio": ("clip", data, mime)},
        data={"context": context},
    )


# ---------- Transcribe ----------
def test_transcribe_returns_text(client, new_user, fake_sarvam):
    headers, _ = new_user(lang="hi")
    r = post_audio(client, headers, make_wav(2))
    assert r.status_code == 200, r.text
    assert r.json() == {"text": "aaj office mein late ho gaya"}
    # Codec details are stripped before the type goes to Sarvam.
    assert fake_sarvam.last["transcribe"]["mime"] == "audio/webm"
    assert fake_sarvam.last["transcribe"]["lang"] == "hi"


def test_transcribe_accepts_each_type(client, new_user, fake_sarvam):
    headers, _ = new_user()
    for mime in ("audio/webm", "audio/mp4", "audio/ogg", "audio/wav", "audio/x-wav"):
        assert post_audio(client, headers, make_wav(1), mime=mime, context="food").status_code == 200
    assert fake_sarvam.calls["transcribe"] == 5


def test_transcribe_rejects_other_types(client, new_user, fake_sarvam):
    headers, _ = new_user()
    assert_error(post_audio(client, headers, make_wav(1), mime="audio/mpeg"), 400, "invalid_request")
    assert_error(post_audio(client, headers, make_wav(1), mime="text/plain"), 400, "invalid_request")
    assert fake_sarvam.calls["transcribe"] == 0


def test_transcribe_rejects_over_5_mb(client, new_user, fake_sarvam):
    headers, _ = new_user()
    big = b"\x00" * (5 * 1024 * 1024 + 1)
    assert_error(post_audio(client, headers, big), 413, "audio_too_long")
    assert fake_sarvam.calls["transcribe"] == 0


def test_transcribe_rejects_over_25_seconds(client, new_user, fake_sarvam):
    headers, _ = new_user()
    assert post_audio(client, headers, make_wav(25)).status_code == 200
    assert_error(post_audio(client, headers, make_wav(27)), 413, "audio_too_long")
    assert fake_sarvam.calls["transcribe"] == 1


def test_transcribe_rejects_audio_that_cannot_be_decoded(client, new_user, fake_sarvam):
    headers, _ = new_user()
    assert_error(post_audio(client, headers, b"this is not audio at all"), 400, "invalid_request")
    assert_error(post_audio(client, headers, b""), 422, "no_speech")
    assert fake_sarvam.calls["transcribe"] == 0


def test_transcribe_no_speech(client, new_user, fake_sarvam):
    headers, _ = new_user()
    fake_sarvam.transcript = "   "
    assert_error(post_audio(client, headers, make_wav(1)), 422, "no_speech")


def test_transcribe_ai_unavailable_is_retryable(client, new_user, fake_sarvam):
    headers, _ = new_user()
    fake_sarvam.fail.add("transcribe")
    r = post_audio(client, headers, make_wav(1))
    assert_error(r, 503, "ai_unavailable")
    assert r.json()["error"]["retryable"] is True


def test_transcribe_bad_context_and_auth(client, new_user):
    headers, _ = new_user()
    assert_error(post_audio(client, headers, make_wav(1), context="chat"), 400, "invalid_request")
    assert_error(post_audio(client, {}, make_wav(1)), 401, "unauthorized")


def test_daily_limit_per_user(client, new_user, fake_sarvam, monkeypatch):
    monkeypatch.setattr(settings, "ai_calls_per_user", 2)
    headers_a, _ = new_user()
    headers_b, _ = new_user()
    assert post_audio(client, headers_a, make_wav(1)).status_code == 200
    assert post_audio(client, headers_a, make_wav(1)).status_code == 200
    assert_error(post_audio(client, headers_a, make_wav(1)), 429, "daily_limit")
    # Another user has their own allowance.
    assert post_audio(client, headers_b, make_wav(1)).status_code == 200
    assert fake_sarvam.calls["transcribe"] == 3


def test_daily_limit_total(client, new_user, fake_sarvam, monkeypatch):
    monkeypatch.setattr(settings, "ai_calls_total", 2)
    users = [new_user()[0] for _ in range(3)]
    assert post_audio(client, users[0], make_wav(1)).status_code == 200
    assert post_audio(client, users[1], make_wav(1)).status_code == 200
    assert_error(post_audio(client, users[2], make_wav(1)), 429, "daily_limit")


# ---------- Speech ----------
def make_speech(user_id=None, text="Chalo, 10 minute ka home workout karte hain.", lang="hi") -> str:
    with SessionLocal() as db:
        row = audio_service.create_speech(db, user_id=user_id, lang=lang, text=text)
        db.commit()
        return row.id


def test_speech_made_once_then_stored(client, fake_sarvam):
    speech_id = make_speech()
    for _ in range(3):
        r = client.get(f"/api/speech/{speech_id}.mp3")
        assert r.status_code == 200
        assert r.content == FAKE_MP3
        assert r.headers["content-type"] == "audio/mpeg"
        assert r.headers["cache-control"] == "private, max-age=86400"
        assert r.headers["accept-ranges"] == "bytes"
    assert fake_sarvam.calls["speak"] == 1
    assert fake_sarvam.last["speak"]["voice"] == "kabir_hi_conversational"


def test_speech_url_needs_no_auth_and_ids_are_random(client):
    first, second = make_speech(), make_speech()
    assert first != second
    assert len(first) >= 20
    assert audio_service.speech_url(first) == f"/api/speech/{first}.mp3"
    assert client.get(audio_service.speech_url(first)).status_code == 200


def test_same_words_reuse_audio(client, fake_sarvam):
    a, b = make_speech(), make_speech()
    assert client.get(f"/api/speech/{a}.mp3").status_code == 200
    assert client.get(f"/api/speech/{b}.mp3").status_code == 200
    assert fake_sarvam.calls["speak"] == 1


def test_speech_range_requests(client):
    speech_id = make_speech()
    total = len(FAKE_MP3)

    r = client.get(f"/api/speech/{speech_id}.mp3", headers={"Range": "bytes=0-9"})
    assert r.status_code == 206
    assert r.content == FAKE_MP3[:10]
    assert r.headers["content-range"] == f"bytes 0-9/{total}"

    r = client.get(f"/api/speech/{speech_id}.mp3", headers={"Range": "bytes=10-"})
    assert r.status_code == 206
    assert r.content == FAKE_MP3[10:]

    r = client.get(f"/api/speech/{speech_id}.mp3", headers={"Range": "bytes=-5"})
    assert r.status_code == 206
    assert r.content == FAKE_MP3[-5:]

    r = client.get(f"/api/speech/{speech_id}.mp3", headers={"Range": f"bytes={total}-"})
    assert_error(r, 416, "invalid_request")
    assert r.headers["content-range"] == f"bytes */{total}"


def test_unknown_speech(client):
    assert_error(client.get("/api/speech/doesnotexist.mp3"), 404, "not_found")
    assert_error(client.get("/api/speech/bad..id.mp3"), 404, "not_found")


def test_speech_failure_and_limit(client, new_user, fake_sarvam, monkeypatch):
    _, user = new_user()
    speech_id = make_speech(user_id=user["id"], text="One")
    fake_sarvam.fail.add("speak")
    assert_error(client.get(f"/api/speech/{speech_id}.mp3"), 503, "ai_unavailable")

    fake_sarvam.fail.clear()
    monkeypatch.setattr(settings, "ai_calls_per_user", 1)  # the failed attempt used it up
    assert_error(client.get(f"/api/speech/{speech_id}.mp3"), 429, "daily_limit")


def test_two_requests_at_once_make_one_sarvam_call(tmp_path, fake_sarvam):
    # A file database, so two threads can use real separate connections.
    engine = create_engine(f"sqlite:///{tmp_path / 'speech.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        speech_id = audio_service.create_speech(db, user_id=None, lang="en", text="Hello").id
        db.commit()

    fake_sarvam.speak_delay = 0.3
    results: list[bytes] = []
    errors: list[Exception] = []

    def fetch() -> None:
        try:
            results.append(audio_service.ensure_audio(speech_id, factory))
        except Exception as exc:  # pragma: no cover - reported below
            errors.append(exc)

    threads = [threading.Thread(target=fetch) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    engine.dispose()

    assert not errors
    assert results == [FAKE_MP3, FAKE_MP3]
    assert fake_sarvam.calls["speak"] == 1


def test_fake_is_isolated_per_test(fake_sarvam):
    assert isinstance(fake_sarvam, FakeSarvam)
    assert sum(fake_sarvam.calls.values()) == 0
