"""Real Sarvam calls, run by hand. Tests never call Sarvam; this script does.

From the backend folder, with the virtual environment active and SARVAM_API_KEY in .env:

    python scripts/smoke.py

It saves MP3 files in scripts/smoke_output/ so you can listen to every voice.
It never prints the API key.
"""

import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from pydantic import BaseModel  # noqa: E402

from app.config import BRO_VOICES, LESSON_VOICES, settings  # noqa: E402
from app.services.audio import audio_duration, join_mp3  # noqa: E402
from app.services.sarvam import SarvamService  # noqa: E402

OUT = BACKEND_DIR / "scripts" / "smoke_output"

BRO_LINES = {
    "en": "Hey, I'm Bro. Missed the gym yesterday? No stress, let's sort it out together.",
    "hi": "अरे, मैं Bro हूँ। कल gym छूट गया? कोई बात नहीं, चलो साथ में देखते हैं।",
    "bn": "আরে, আমি Bro। কাল gym মিস হয়ে গেছে? চিন্তা নেই, চলো একসাথে দেখি।",
}
LESSON_LINES = {
    "en": "Protein helps your muscles recover after a workout. Dal, paneer, curd and eggs are good sources.",
    "hi": "Protein workout के बाद muscles को recover करने में मदद करता है। दाल, पनीर, दही और अंडे अच्छे स्रोत हैं।",
    "bn": "Protein workout-এর পরে muscles-কে recover করতে সাহায্য করে। ডাল, পনির, দই আর ডিম ভালো উৎস।",
}

results: list[tuple[str, bool]] = []


def step(name: str, fn):
    start = time.perf_counter()
    try:
        value = fn()
    except Exception as exc:  # report and carry on with the other checks
        print(f"FAIL  {name}  ({type(exc).__name__}: {getattr(exc, 'message', exc)})")
        results.append((name, False))
        return None
    print(f"OK    {name}  ({time.perf_counter() - start:.1f} s)")
    results.append((name, True))
    return value


def main() -> int:
    if not settings.sarvam_api_key:
        print("SARVAM_API_KEY is not set. Add it to backend/.env first.")
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    s = SarvamService()

    print("\n--- Text to speech (bulbul:v4-flash): listen to the files and confirm the voices ---")
    for lang in ("en", "hi", "bn"):
        for kind, voices, lines in (("bro", BRO_VOICES, BRO_LINES), ("lesson", LESSON_VOICES, LESSON_LINES)):
            voice = voices[lang]
            audio = step(f"speech {kind} {lang} ({voice})", lambda: join_mp3(s.speak(lines[lang], lang, voice)))
            if audio:
                path = OUT / f"{kind}_{lang}_{voice}.mp3"
                path.write_bytes(audio)
                print(f"      saved {path.relative_to(BACKEND_DIR)} ({len(audio) // 1024} KB, "
                      f"{audio_duration(audio, '.mp3'):.1f} s)")

    print("\n--- Speech to text (saaras:v4, codemix): transcribe Bro's Hindi line back ---")
    hindi = OUT / f"bro_hi_{BRO_VOICES['hi']}.mp3"
    if hindi.exists():
        text = step("transcribe hi", lambda: s.transcribe(hindi.read_bytes(), "bro.mp3", "audio/mpeg", "hi"))
        if text is not None:
            print(f"      transcript: {text}")

    print("\n--- Prism (sarvam-prism): the chest pain example should score high on urgent ---")
    answers = step("decide", lambda: s.decide(
        "Kal gym nahi gaya. Seene mein dard hai aur saans lene mein dikkat ho rahi thi.",
        {
            "urgent": {"type": "noul", "instructions": "Does the person describe chest pain, fainting, "
                       "trouble breathing or another possible emergency?"},
            "reason": {"type": "choice", "instructions": "Why did the person miss their workout?",
                       "criteria": {
                           "illness_injury": "They were ill, injured or in pain",
                           "no_time": "They had no time because of work, study, travel or family",
                           "low_energy": "They felt tired, drained or slept badly",
                           "low_motivation": "They didn't feel like going or lacked motivation",
                           "other": "Any other reason",
                       }},
        },
    ))
    if answers:
        reason = answers["reason"]
        print(f"      urgent = {answers['urgent']:.2f}; reason = {reason['choice']} "
              f"({reason['probabilities'][reason['choice']]:.2f})")

    print("\n--- Chat (sarvam-105b, reasoning off, JSON) ---")

    class Reply(BaseModel):
        reply: str

    reply = step("chat_json", lambda: s.chat_json(
        system="You are Bro, a warm, lightly funny fitness buddy. Answer only with JSON: {\"reply\": \"...\"}.",
        user="Write one short sentence in Hindi telling the user that a 10 minute home workout is ready.",
        schema=Reply,
        max_tokens=200,
    ))
    if reply:
        print(f"      reply: {reply.reply}")

    print("\n--- Translate (mayura:v1, modern-colloquial) ---")
    for target in ("hi", "bn"):
        text = step(f"translate en -> {target}", lambda: s.translate(
            "Sleep at least 7 hours so your muscles can recover.", "en", target, timeout=30))
        if text:
            print(f"      {text}")

    passed = sum(ok for _, ok in results)
    print(f"\n{passed} of {len(results)} checks passed.")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
