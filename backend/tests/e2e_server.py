"""The real app for browser tests (frontend/e2e): a fake Sarvam, a throwaway database and content folder.

Run by Playwright. Never touches .env's database, backend/content or the real Sarvam.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
WORK = Path(tempfile.mkdtemp(prefix="gymbro-e2e-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(WORK / 'e2e.db').as_posix()}"
os.environ["ADMIN_TOKEN"] = "e2e-admin"
os.environ["SARVAM_API_KEY"] = ""
os.environ["GOOGLE_CLIENT_ID"] = "e2e.apps.googleusercontent.com"
for name in ("TRUST_PROXY", "YOUTUBE_API_KEY", "DAILY_AGENT", "AGENT_PUBLISH_GUIDES"):
    os.environ[name] = ""

import uvicorn  # noqa: E402

from app import config  # noqa: E402
from app.main import app  # noqa: E402
from app.routes.session import session_limiter  # noqa: E402
from app.services import accounts, audio, lessons, pipeline, sarvam  # noqa: E402
from tests.fakes import FakeSarvam  # noqa: E402


def tone() -> bytes:
    """One second of real MP3, so the browser can play it."""
    return subprocess.run(
        [audio.ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "sine=440:duration=1",
         "-f", "mp3", "-"], capture_output=True, check=True).stdout


class E2ESarvam(FakeSarvam):
    """Decides from keywords, so each test can steer the Coach by what it types."""

    mp3 = tone()

    def decide(self, state, questions, timeout=None):
        text = str(state).lower()
        if "outage" in text and self.calls["outage"] == 0:
            self.calls["outage"] += 1
            raise sarvam.AiUnavailable("fake outage")
        self.scores = {"unwell": 0.9 if "fever" in text else 0.0, "urgent": 0.9 if "chest" in text else 0.0,
                       "distress": 0.9 if "hopeless" in text else 0.0,
                       "unsafe": 0.9 if "starve" in text else 0.0}
        self.reason = ("other", 0.3) if "dunno" in text else ("low_energy", 0.9) if "tired" in text.split("\"obstacle\"")[-1] else ("no_time", 0.9)
        return super().decide(state, questions)

    def speak(self, text, lang, voice, timeout=None):
        return [self.mp3]


def content() -> None:
    folder = WORK / "content"
    (folder / "lessons").mkdir(parents=True)
    shutil.copytree(BACKEND / "content" / "exercises", folder / "exercises")
    lessons.CONTENT_DIR = folder
    for path in (folder / "exercises").glob("*.json"):  # whatever is really published, tests start from drafts
        real = json.loads(path.read_text(encoding="utf-8"))
        real.update(status="draft", publish_date=None, translations={"hi": None, "bn": None}, translated_from={}, recorded_from={}, error=None)
        pipeline.save(real)
    today = config.today_ist().isoformat()
    lesson = pipeline.new_item("lessons", "test-lesson", "Test lesson about sleep")
    lesson["english"] = {"title": "Test lesson about sleep", "summary": "A lesson used only by browser tests.", "sections": [
        {"heading": f"Part {n}", "sentences": [
            {"text": "Sleep helps recovery. " * 40, "pmids": ["1"], "support": 0.9, "note": ""}]} for n in (1, 2, 3)]}
    lesson["studies"] = [{"pmid": "1", "title": "A test study", "journal": "Test Journal", "year": "2024",
                          "url": "https://pubmed.ncbi.nlm.nih.gov/1/", "abstract": ""}]
    guide = json.loads((folder / "exercises" / "goblet-squat.json").read_text(encoding="utf-8"))
    guide["video"] = {"id": "abcdefghijk", "title": "Test tutorial", "channel": "Test channel"}
    for item in (lesson, guide):
        source = lessons.text_for({**item, "translations": {}}, "en")
        item.update(status="published", publish_date=today, translations={"hi": source, "bn": source})
        pipeline.save(item)
        for lang in lessons.LANGS:
            lessons.audio_path(item["kind"], item["slug"], lang).write_bytes(E2ESarvam.mp3)


if __name__ == "__main__":
    session_limiter.limit = 10_000
    accounts.SCRYPT = (2, 8, 1)
    accounts.google_claims = lambda who: {"sub": who, "email": f"{who}@google.example.com", "name": "Gita"}
    sarvam.use(E2ESarvam())
    content()
    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]) if len(sys.argv) > 1 else 8010, log_level="warning")
