"""The daily agent and YouTube videos. YouTube is faked with httpx's own responses."""

import httpx
import pytest

from app.config import settings
from app.services import agent, lessons, pipeline, youtube
from tests.test_base import assert_error
from tests.test_lessons import ADMIN, DRAFT, decide, item, lesson_ai  # noqa: F401

LONG = {**DRAFT, "sections": [{"heading": f"Part {n}", "sentences": [
    {"text": f"Protein helps strength gains, part {n} {w}.", "pmids": ["111"]} for w in ("a", "b", "c")]} for n in "xyz"]}
GUIDE = {"summary": "A gentle core exercise.", "steps": ["Lie down.", "Lift your arms.", "Lower slowly."],
         "mistakes": ["Rushing.", "Arching."], "easier": "Move one arm.", "harder": "Hold longer.", "safety": ["Stop if it hurts."]}


@pytest.fixture
def ai(lesson_ai, clock):  # noqa: F811
    lesson_ai.chat_by_schema |= {"Draft": LONG, "Guide": GUIDE}
    lesson_ai.decide_handler = lambda s, q: {"safe": 0.9} if "safe" in q else decide(s, q)
    return lesson_ai


@pytest.fixture
def videos(monkeypatch):
    calls = []
    monkeypatch.setattr(settings, "youtube_api_key", "secret-key")

    def get(url, **kw):
        calls.append(kw)
        return httpx.Response(200, request=httpx.Request("GET", url), json={"items": [
            {"id": {"videoId": "abcdefghijk"}, "snippet": {"title": "Squats &amp; more", "channelTitle": "Coach", "description": ""}}]})

    monkeypatch.setattr(youtube.httpx, "get", get)
    return calls


def test_a_day_publishes_one_lesson_and_leaves_the_guide_for_review(client, new_user, ai):
    s = agent.run()
    assert s["ok"], s["log"]
    lesson = lessons.published("lessons")
    assert [i["publish_date"] for i in lesson] == ["2026-12-28"]
    guide = item(client, "exercises", "incline-push-up")
    assert guide["status"] == "draft" and "trainer" in guide["warnings"][0]
    headers, _ = new_user()
    assert client.get("/api/content/lessons/today", headers=headers).json()["video"] is None
    paid = ai.calls["speak"]
    agent.run()
    assert len(lessons.published("lessons")) == 1 and ai.calls["speak"] == paid


def test_a_new_day_gets_a_new_lesson(client, ai, clock):
    agent.run()
    assert not agent.due()
    clock.set_ist(2026, 12, 29, 1, 0)
    assert not agent.due()
    clock.set_ist(2026, 12, 29, 3, 0)
    assert agent.due()
    agent.run()
    assert [i["publish_date"] for i in lessons.published("lessons")] == ["2026-12-28", "2026-12-29"]


def test_thin_lessons_and_changed_numbers_wait_for_a_person(client, ai, clock):
    ai.chat_by_schema["Draft"] = DRAFT  # most of it fails the fact check
    agent.run()
    assert lessons.published("lessons") == []
    assert any("not published" in w for w in item(client, "lessons", "protein")["warnings"])
    ai.chat_by_schema["Draft"] = LONG
    ai.translate_handler = lambda text, target: text + " 7"
    clock.set_ist(2026, 12, 29, 6, 0)
    agent.run()
    assert lessons.published("lessons") == [] and item(client, "lessons", "carbs")["status"] == "translated"


def test_failures_retry_a_few_times_and_resume(client, ai):
    ai.fail = {"speak"}
    s = agent.run()
    assert not s["ok"] and agent.due()
    drafted = ai.calls["chat"]
    ai.fail = set()
    ai.chat_by_schema.pop("Guide")
    assert agent.run()["ok"]
    assert lessons.published("lessons")[0]["slug"] == "protein" and ai.calls["chat"] == drafted + 1  # only the guide


def test_new_topics_when_the_list_runs_out(client, ai, monkeypatch):
    monkeypatch.setattr(pipeline, "topics", lambda: [])
    ai.chat_by_schema["NewTopic"] = {"title": "Stretching: does it help?", "query": "stretching flexibility"}
    agent.run()
    assert lessons.published("lessons")[0]["slug"] == "stretching-does-it-help"


def test_guides_publish_only_when_allowed_and_safe(client, ai, monkeypatch, clock):
    monkeypatch.setattr(settings, "agent_publish_guides", True)
    agent.run()
    assert item(client, "exercises", "incline-push-up")["status"] == "published"
    ai.decide_handler = lambda s, q: {"safe": 0.3} if "safe" in q else decide(s, q)
    agent.run()
    assert item(client, "exercises", "reverse-lunge")["status"] == "draft"


def test_video_comes_only_from_youtube_results(client, new_user, ai, videos):
    ai.chat_by_schema["Pick"] = {"id": "abcdefghijk"}
    agent.run()
    headers, _ = new_user()
    assert client.get("/api/content/lessons/today", headers=headers).json()["video"] == {
        "id": "abcdefghijk", "title": "Squats & more", "channel": "Coach"}
    assert "secret-key" not in str(videos[0]["params"])
    ai.chat_by_schema["Pick"] = {"id": "madeupvideo"}
    assert youtube.find("squat") is None


def test_admin_pastes_or_removes_a_video(client, ai):
    url = "/api/admin/content/exercises/plank/video"
    for link in ("https://www.youtube.com/watch?v=abcdefghijk&t=5", "https://youtu.be/abcdefghijk", "https://youtube.com/shorts/abcdefghijk"):
        assert client.put(url, json={"url": link}, headers=ADMIN).json()["video"]["id"] == "abcdefghijk"
    for bad in ("https://evil.com/watch?v=abcdefghijk", "javascript:alert(1)", "https://youtube.com.evil.com/embed/abcdefghijk"):
        assert_error(client.put(url, json={"url": bad}, headers=ADMIN), 400, "invalid_request")
    assert client.put(url, json={"url": None}, headers=ADMIN).json()["video"] is None
    assert_error(client.put(url, json={"url": None}), 401, "unauthorized")


def test_admin_runs_the_agent(client, ai):
    assert_error(client.post("/api/admin/agent/run"), 401, "unauthorized")
    assert client.post("/api/admin/agent/run", headers=ADMIN).status_code == 202
    s = client.get("/api/admin/agent", headers=ADMIN).json()
    assert s["ok"] and not s["running"] and not s["youtube"] and s["log"]


def test_saving_waits_for_a_reader_on_windows(client, monkeypatch):
    real, tries = pipeline.os.replace, []

    def busy_twice(a, b):
        tries.append(a)
        if len(tries) < 3:
            raise PermissionError
        real(a, b)

    monkeypatch.setattr(pipeline.os, "replace", busy_twice)
    pipeline.add_warning("exercises", "plank", "still saved")
    assert "still saved" in lessons.load("exercises", "plank")["warnings"]
