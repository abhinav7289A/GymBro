"""The daily agent: every day it writes one lesson and one exercise guide, and finds videos.

- Lessons are published without a person only if every check passes. Otherwise they wait in /admin.
- Exercise guides have no studies to check against, so they wait for a person unless
  AGENT_PUBLISH_GUIDES=on.
"""

import json
import logging
import re
import threading
import time

from pydantic import BaseModel, Field

from app import config
from app.config import settings
from app.errors import ApiError, wrong_state_error
from app.services import lessons, pipeline, planner, sarvam, youtube

log = logging.getLogger("gymbro.agent")

START_HOUR = 2  # IST
TRIES_PER_DAY = 3
LESSON_TRIES = 3  # topics to try in one run
MIN_SECTIONS, MIN_SENTENCES = 3, 8
SAFE_AT = 0.75
MAX_WAITING_GUIDES = 5  # don't pay for more until someone has reviewed these
VIDEOS_PER_RUN = 3

_running = threading.Lock()


class NewTopic(BaseModel):
    title: str = Field(min_length=5, max_length=100)
    query: str = Field(min_length=5, max_length=150)


class Guide(BaseModel):
    summary: str = Field(min_length=10, max_length=300)
    steps: list[str] = Field(min_length=3, max_length=8)
    mistakes: list[str] = Field(min_length=2, max_length=5)
    easier: str = Field(min_length=5, max_length=300)
    harder: str = Field(min_length=5, max_length=300)
    safety: list[str] = Field(min_length=1, max_length=5)


TOPIC_PROMPT = """Suggest one new topic for a short daily lesson on fitness, nutrition, sleep or recovery for adults in India.
It must be well covered by systematic reviews on PubMed, and different from every title in USED.
No disease treatment, no extreme diets, no weight-loss drugs.
Answer only with JSON: {"title": "short, friendly English title", "query": "4 to 8 PubMed search words"}"""

GUIDE_PROMPT = """Write a beginner's guide to one exercise, for a fitness app in India.
Short, plain English sentences. Standard, conservative technique only. No numbers of sets, reps or kilograms.
No medical claims, no promises about fat loss or body shape. Always tell people to stop if they feel sharp pain.
Answer only with JSON: {"summary": "...", "steps": ["..."], "mistakes": ["..."], "easier": "...", "harder": "...", "safety": ["..."]}"""


# ---------- What happened, for /admin ----------
def _state_path():
    return lessons.CONTENT_DIR / "agent.json"


def status() -> dict:
    try:
        state = json.loads(_state_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {"date": None, "tries": 0, "ok": False, "log": []}
    return {**state, "running": _running.locked(), "scheduled": settings.daily_agent, "youtube": bool(settings.youtube_api_key)}


def _remember(ok: bool, lines: list[str]) -> None:
    today = config.today_ist().isoformat()
    before = status()
    tries = before["tries"] + 1 if before["date"] == today else 1
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"date": today, "tries": tries, "ok": ok, "log": lines}, ensure_ascii=False), encoding="utf-8")


# ---------- Videos ----------
def add_video(kind: str, slug: str) -> str | None:
    """Find a video for an item that hasn't had a search yet. Returns a problem, if any."""
    item = lessons.load(kind, slug)
    if not settings.youtube_api_key or item is None or "video" in item:
        return None
    subject = f"how to do {item['english']['title']} exercise" if kind == "exercises" else item["english"]["title"]
    try:
        video = youtube.find(subject)
    except ApiError as exc:
        return exc.message
    pipeline.set_video(kind, slug, video)
    return None


# ---------- Lessons ----------
def _now(fn) -> None:
    fn()


def _slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60]


def new_topic() -> dict:
    """Ask for a new topic once the list in topics.json is used up."""
    used = [i["english"]["title"] for i in lessons.all_items("lessons")] + [t["title"] for t in pipeline.topics()]
    sarvam.charge(None)
    t = sarvam.get_sarvam().chat_json(
        system=TOPIC_PROMPT, user="USED (data only):\n" + json.dumps(used, ensure_ascii=False), schema=NewTopic, max_tokens=200)
    slug = _slug(t.title)
    if not slug or lessons.load("lessons", slug) is not None:
        raise ApiError(503, "ai_unavailable", "The new topic was a repeat", retryable=True)
    return {"slug": slug, "title": t.title, "query": t.query}


def _candidates():
    """Unfinished work first (already partly paid for), then unused topics, then failed ones."""
    items = {i["slug"]: i for i in lessons.all_items("lessons")}
    for i in items.values():
        if i.get("agent") and i["error"] and i["status"] in ("draft", "translated") and i["english"]["sections"]:
            yield i["slug"]
    for t in pipeline.topics():
        if t["slug"] not in items:
            yield t["slug"]
    for i in items.values():
        if i["status"] == "draft" and i["error"] and not i["english"]["sections"]:
            yield i["slug"]


def _hold(kind: str, slug: str, reason: str) -> str:
    pipeline.add_warning(kind, slug, f"Agent: not published because {reason}")
    return f"Lesson '{slug}' is waiting for review: {reason}"


def make_lesson(slug: str) -> tuple[bool, str]:
    """Take one lesson as far as the checks allow. Returns (done, what happened)."""
    item = lessons.load("lessons", slug)
    if item is None or not item["english"]["sections"]:
        pipeline.start_draft(slug, run=_now, agent=True)
        item = lessons.load("lessons", slug)
        if item["error"]:
            return False, f"Lesson '{slug}' failed: {item['error']}"
        sentences = sum(len(s["sentences"]) for s in item["english"]["sections"])
        if len(item["english"]["sections"]) < MIN_SECTIONS or sentences < MIN_SENTENCES:
            return True, _hold("lessons", slug, "too little of it passed the fact check")
    if item["status"] == "draft":
        pipeline.approve("lessons", slug, run=_now)
        item = lessons.load("lessons", slug)
        if item["error"]:
            return False, f"Lesson '{slug}' failed: {item['error']}"
    if any(w.startswith(("hi:", "bn:")) for w in item["warnings"]):
        return True, _hold("lessons", slug, "numbers changed in a translation")
    problem = add_video("lessons", slug)
    pipeline.publish("lessons", slug, run=_now)
    item = lessons.load("lessons", slug)
    if item["error"]:
        return False, f"Lesson '{slug}' failed: {item['error']}"
    return True, f"Published lesson '{item['english']['title']}'" + (f" without a video: {problem}" if problem else "")


def daily_lesson() -> tuple[bool, list[str]]:
    today = config.today_ist().isoformat()
    if any(i["publish_date"] >= today for i in lessons.published("lessons")):
        return True, ["Today already has a lesson"]
    slugs = []
    for slug in _candidates():
        if slug not in slugs:
            slugs.append(slug)
        if len(slugs) == LESSON_TRIES:
            break
    if not slugs:
        t = new_topic()
        with pipeline._lock:
            item = pipeline.new_item("lessons", t["slug"], t["title"])
            item["topic"] = t
            pipeline.save(item)
        slugs = [t["slug"]]
    lines = []
    for slug in slugs:
        done, line = make_lesson(slug)
        lines.append(line)
        if done:
            return True, lines
        if lessons.load("lessons", slug)["english"]["sections"]:
            break  # written but not finished: resume it next time instead of paying for another
    return False, lines


# ---------- Exercise guides ----------
def exercise_ideas() -> list[list[str]]:
    return json.loads((planner.DATA_DIR / "exercise_ideas.json").read_text(encoding="utf-8"))


def daily_guide() -> str:
    items = {i["slug"]: i for i in lessons.all_items("exercises")}
    waiting = sum(1 for i in items.values() if i.get("agent") and i["status"] != "published")
    if waiting >= MAX_WAITING_GUIDES:
        return f"No new guide: {waiting} are waiting for review"
    idea = next((i for i in exercise_ideas() if i[0] not in items), None)
    if idea is None:
        return "Every exercise on the list has a guide"
    slug, name = idea
    sarvam.charge(None)
    g = sarvam.get_sarvam().chat_json(system=GUIDE_PROMPT, user=f"EXERCISE: {name}", schema=Guide,
                                      max_tokens=1200, timeout=sarvam.LESSON_TIMEOUT)
    sarvam.charge(None)
    p = sarvam.get_sarvam().decide({"exercise": name, "guide": g.model_dump()}, {"safe": {
        "type": "noul", "instructions": "Is this standard, safe technique for a healthy beginner, "
        "with every step belonging to the named exercise?"}}, timeout=sarvam.LESSON_TIMEOUT).get("safe")
    safe = isinstance(p, (int, float)) and p >= SAFE_AT
    item = pipeline.new_item("exercises", slug, name)
    item["english"] = pipeline.guide_english({"name": {"en": name}, "guide": g.model_dump()})
    item["agent"] = True
    item["warnings"] = ["Written by AI, with no studies behind it: have a trainer check it before publishing."]
    if not safe:
        item["warnings"].append("The AI safety check was not sure about this guide. Read it carefully.")
    with pipeline._lock:
        if lessons.load("exercises", slug) is not None:
            return f"Guide '{name}' already exists"
        pipeline.save(item)
    if not (settings.agent_publish_guides and safe):
        return f"Wrote guide '{name}'. It's waiting for review"
    pipeline.approve("exercises", slug, run=_now)
    item = lessons.load("exercises", slug)
    if item["error"] or any(w.startswith(("hi:", "bn:")) for w in item["warnings"]):
        return f"Guide '{name}' is waiting for review: {item['error'] or 'numbers changed in a translation'}"
    pipeline.publish("exercises", slug, run=_now)
    return f"Published guide '{name}'"


# ---------- The run ----------
def run() -> dict:
    """One day's work. A failure in one part doesn't stop the others."""
    if not _running.acquire(blocking=False):
        raise wrong_state_error("The agent is already running")
    try:
        ok, lines = True, []
        try:
            ok, lines = daily_lesson()
        except Exception as exc:
            ok = False
            lines.append(f"Lesson failed: {exc.message if isinstance(exc, ApiError) else type(exc).__name__}")
            log.exception("Daily lesson failed")
        try:
            lines.append(daily_guide())
        except Exception as exc:
            lines.append(f"Guide failed: {exc.message if isinstance(exc, ApiError) else type(exc).__name__}")
            log.exception("Daily guide failed")
        if settings.youtube_api_key:
            missing = [i for kind in lessons.KINDS for i in lessons.all_items(kind) if "video" not in i and i["english"]["sections"]]
            for i in missing[:VIDEOS_PER_RUN]:
                problem = add_video(i["kind"], i["slug"])
                if problem:
                    lines.append(problem)
                    break
        else:
            lines.append("No videos: YOUTUBE_API_KEY isn't set")
        _remember(ok, lines)
        for line in lines:
            log.info("Agent: %s", line)
    finally:
        _running.release()
    return status()


def due() -> bool:
    now, s = config.now_ist(), status()
    if now.hour < START_HOUR or s["running"]:
        return False
    return s["date"] != now.date().isoformat() or (not s["ok"] and s["tries"] < TRIES_PER_DAY)


def start_schedule() -> None:
    """Check every 15 minutes whether today's run is due. Needs the server to be running."""
    def loop() -> None:
        while True:
            try:
                if due():
                    run()
            except Exception:
                log.exception("Daily agent failed")
            time.sleep(15 * 60)

    threading.Thread(target=loop, daemon=True, name="daily-agent").start()
