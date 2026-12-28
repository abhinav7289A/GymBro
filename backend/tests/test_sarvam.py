"""Feature 2: the Sarvam wrapper's retries, JSON handling and helpers. No real calls."""

import base64
from types import SimpleNamespace

import httpx
import pytest
from pydantic import BaseModel
from sarvamai.core.api_error import ApiError as SarvamApiError

from app.errors import AiUnavailable
from app.services import audio as audio_service
from app.services import sarvam
from app.services.sarvam import SarvamService, call_with_retry
from app.services.text import split_text
from tests.fakes import make_wav


def flaky(*failures):
    """A function that raises each failure in turn, then returns 'ok'."""
    calls = {"n": 0, "options": []}

    def fn(options):
        calls["options"].append(options)
        calls["n"] += 1
        if calls["n"] <= len(failures):
            raise failures[calls["n"] - 1]
        return "ok"

    return fn, calls


# ---------- Retries ----------
def test_retries_once_after_timeout():
    fn, calls = flaky(httpx.ReadTimeout("slow"))
    assert call_with_retry("job", fn, 5) == "ok"
    assert calls["n"] == 2
    assert calls["options"][0] == {"timeout_in_seconds": 5, "max_retries": 0}


def test_retries_once_after_429_and_5xx():
    for status in (429, 500, 503):
        fn, calls = flaky(SarvamApiError(status_code=status))
        assert call_with_retry("job", fn, 5) == "ok"
        assert calls["n"] == 2


def test_gives_up_after_second_failure():
    fn, calls = flaky(httpx.ReadTimeout("slow"), httpx.ReadTimeout("slow"))
    with pytest.raises(AiUnavailable):
        call_with_retry("job", fn, 5)
    assert calls["n"] == 2


def test_does_not_retry_client_errors():
    fn, calls = flaky(SarvamApiError(status_code=400))
    with pytest.raises(AiUnavailable):
        call_with_retry("job", fn, 5)
    assert calls["n"] == 1


def test_missing_key_is_ai_unavailable():
    with pytest.raises(AiUnavailable):
        SarvamService(api_key="").transcribe(b"x", "a.wav", "audio/wav", "en")


# ---------- Service methods against a fake SDK client ----------
def service_with(client) -> SarvamService:
    s = SarvamService(api_key="test")
    s._client = client
    return s


class Reply(BaseModel):
    reply: str


def chat_client(*contents):
    sent = []
    replies = iter(contents)

    def completions(**kwargs):
        sent.append(kwargs)
        message = SimpleNamespace(content=next(replies))
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    return SimpleNamespace(chat=SimpleNamespace(completions=completions)), sent


def test_chat_json_settings_and_fences():
    client, sent = chat_client('```json\n{"reply": "Chalo!"}\n```')
    result = service_with(client).chat_json(system="s", user="u", schema=Reply, max_tokens=150)
    assert result.reply == "Chalo!"
    assert sent[0]["model"] == "sarvam-105b"
    assert sent[0]["reasoning_effort"] is None
    assert sent[0]["max_tokens"] == 150
    shape = sent[0]["response_format"]
    assert (shape["type"], shape["json_schema"]["strict"]) == ("json_schema", True)


def test_chat_json_asks_again_once_when_invalid():
    client, sent = chat_client("not json", '{"reply": "ok"}')
    assert service_with(client).chat_json(system="s", user="u", schema=Reply, max_tokens=50).reply == "ok"
    assert len(sent) == 2
    assert len(sent[0]["messages"]) == 2
    assert "wrong shape" in sent[1]["messages"][-1]["content"]  # the retry says what to fix

    client, sent = chat_client("nope", '{"wrong": 1}')
    with pytest.raises(AiUnavailable):
        service_with(client).chat_json(system="s", user="u", schema=Reply, max_tokens=50)
    assert len(sent) == 2


def test_decide_normalises_answers():
    answers = {
        "urgent": SimpleNamespace(type="noul", noul=0.42),
        "reason": SimpleNamespace(type="choice", choice="no_time", probabilities={"no_time": 0.8, "other": 0.2}),
    }
    client = SimpleNamespace(decisions=SimpleNamespace(create=lambda **kw: SimpleNamespace(answers=answers)))
    result = service_with(client).decide("state", {})
    assert result == {"urgent": 0.42, "reason": {"choice": "no_time", "probabilities": {"no_time": 0.8, "other": 0.2}}}


def test_speak_splits_long_text_and_decodes_mp3():
    sent = []

    def convert(**kwargs):
        sent.append(kwargs)
        return SimpleNamespace(audios=[base64.b64encode(b"mp3").decode()])

    client = SimpleNamespace(text_to_speech=SimpleNamespace(convert=convert))
    text = ("Ek chhota sa sentence hai. " * 200).strip()  # about 5,400 characters
    parts = service_with(client).speak(text, "hi", "kabir_hi_conversational")
    assert len(sent) == 3
    assert all(len(k["text"]) <= 2400 for k in sent)
    assert sent[0]["model"] == "bulbul:v4-flash"
    assert sent[0]["speech_sample_rate"] == 24000
    assert sent[0]["output_audio_codec"] == "mp3"
    assert sent[0]["language_code"] == "hi-IN"
    assert parts == [b"mp3", b"mp3", b"mp3"]


def test_translate_splits_at_950():
    sent = []

    def translate(**kwargs):
        sent.append(kwargs)
        return SimpleNamespace(translated_text="x")

    client = SimpleNamespace(text=SimpleNamespace(translate=translate))
    service_with(client).translate("Short sentence here. " * 100, "en", "bn")
    assert len(sent) == 3
    assert all(len(k["input"]) <= 950 for k in sent)
    assert sent[0]["mode"] == "modern-colloquial"
    assert sent[0]["numerals_format"] == "international"
    assert sent[0]["target_language_code"] == "bn-IN"


# ---------- Text splitting ----------
def test_split_text_keeps_short_text_whole():
    assert split_text("  Hello there.  ", 100) == ["Hello there."]
    assert split_text("   ", 100) == []


def test_split_text_at_sentence_ends_including_danda():
    text = "पहला वाक्य है। दूसरा वाक्य है। तीसरा वाक्य है।"
    chunks = split_text(text, 30)
    assert all(len(c) <= 30 for c in chunks)
    assert all(c.endswith("।") for c in chunks)
    assert " ".join(chunks) == text


def test_split_text_cuts_very_long_words():
    chunks = split_text("a" * 25 + " bb", 10)
    assert all(len(c) <= 10 for c in chunks)
    assert "".join(chunks).replace(" ", "") == "a" * 25 + "bb"


# ---------- ffmpeg ----------
def test_audio_duration_decodes_with_ffmpeg():
    assert audio_service.audio_duration(make_wav(2), ".wav") == pytest.approx(2.0, abs=0.1)


def test_join_mp3_single_part_unchanged():
    assert audio_service.join_mp3([b"abc"]) == b"abc"


def test_lesson_schema_demands_sources_for_every_sentence():
    """The real Sarvam once sent plain strings as sentences, without PMIDs."""
    from app.services.pipeline import Draft

    sentence = sarvam.json_schema(Draft)["$defs"]["DraftSentence"]
    assert sentence["required"] == ["text", "pmids"] and sentence["additionalProperties"] is False


def test_running_out_of_credits_says_so_and_is_not_retried():
    calls = []

    def fn(_):
        calls.append(1)
        raise SarvamApiError(status_code=402, body={})

    with pytest.raises(AiUnavailable, match="credits have run out"):
        call_with_retry("translate", fn, 5)
    assert len(calls) == 1
