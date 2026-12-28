"""A fake Sarvam service. Tests never call the real one."""

import io
import threading
import time
import wave
from collections import Counter

from app.errors import AiUnavailable

FAKE_MP3 = b"ID3" + bytes(range(256)) * 4


class FakeSarvam:
    def __init__(self) -> None:
        self.calls: Counter[str] = Counter()
        self.last: dict[str, dict] = {}
        self.fail: set[str] = set()
        self.transcript = "aaj office mein late ho gaya"
        self.speak_delay = 0.0
        # Prism: the top reason with its probability, and the yes/no scores.
        self.reason = ("no_time", 0.9)
        self.scores = {"unwell": 0.02, "urgent": 0.01, "distress": 0.01, "unsafe": 0.01}
        self.chat_reply = "Busy day? This 10 minute home workout has your back."
        self.chat_json_reply: dict | None = None
        self.chat_by_schema: dict[str, dict] = {}  # schema class name -> JSON reply
        self.decide_handler = None  # (state, questions) -> answers
        self.translate_handler = None  # (text, target) -> text
        self._lock = threading.Lock()

    def _record(self, name: str, **kwargs) -> None:
        with self._lock:
            self.calls[name] += 1
            self.last[name] = kwargs
        if name in self.fail:
            raise AiUnavailable(f"fake {name} failure")

    def transcribe(self, audio, filename, mime, lang, keyterms=None):
        self._record("transcribe", filename=filename, mime=mime, lang=lang, keyterms=keyterms)
        return self.transcript

    def decide(self, state, questions, timeout=None):
        self._record("decide", state=state, questions=questions)
        if self.decide_handler is not None:
            return self.decide_handler(state, questions)
        top, p = self.reason
        others = [r for r in questions["reason"]["criteria"] if r != top]
        probabilities = {top: p, **{r: (1 - p) / len(others) for r in others}}
        return {"reason": {"choice": top, "probabilities": probabilities}, **self.scores}

    def translate(self, text, source, target, timeout=None):
        self._record("translate", text=text, source=source, target=target)
        if f"translate_{target}" in self.fail:
            raise AiUnavailable("fake translate failure")
        return self.translate_handler(text, target) if self.translate_handler else f"[{target}] {text}"

    def chat_json(self, *, system, user, schema, max_tokens, timeout=None):
        self._record("chat", system=system, user=user, max_tokens=max_tokens)
        if schema.__name__ in self.chat_by_schema:
            return schema.model_validate(self.chat_by_schema[schema.__name__])
        if self.chat_json_reply is not None:  # a full JSON object for this schema
            return schema.model_validate(self.chat_json_reply)
        if "reply" not in schema.model_fields:  # like the real service after two invalid answers
            raise AiUnavailable("fake chat has no reply for this schema")
        return schema(reply=self.chat_reply)

    def speak(self, text, lang, voice, timeout=None):
        self._record("speak", text=text, lang=lang, voice=voice)
        time.sleep(self.speak_delay)
        return [FAKE_MP3]


def make_wav(seconds: float, rate: int = 8000) -> bytes:
    """Silent mono WAV of the given length."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(seconds * rate))
    return buf.getvalue()
