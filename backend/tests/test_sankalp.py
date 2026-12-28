"""Sankalp: making a promise, safety, privacy, and hearing it again from Bro."""

import pytest

from app.models import User
from app.services import coach, sankalp
from tests.test_base import assert_error
from tests.test_coach import MESSAGES, missed, proposed, start  # noqa: F401  (missed is a fixture)

WORDS = "I want to play with my daughter without getting tired"
TIDY = {"promise": "I want to play with my daughter without getting tired.", "reminder": "You want to play with your daughter without getting tired."}


def make(client, h, promise=WORDS, **more):
    return client.put("/api/sankalp", json={"promise": promise, **(more or {"obstacle": "late office"})}, headers=h)


@pytest.fixture
def h(client, new_user, fake_sarvam):
    fake_sarvam.chat_by_schema["Tidy"] = TIDY
    return new_user()[0]


def test_make_read_replace_and_delete(client, h, new_user, fake_sarvam):
    assert client.get("/api/sankalp", headers=h).json() is None
    r = make(client, h).json()
    s = r["sankalp"]
    assert (s["promise"], s["reason"], s["plan"]) == (TIDY["promise"], "no_time", "If I run out of time, I'll do 10 minutes at home.")
    assert r["safety"] == "none" and r["bro"]["text"].endswith(s["plan"])
    assert "late office" in fake_sarvam.last["decide"]["state"]
    assert client.get("/api/sankalp", headers=h).json() == s
    assert client.get("/api/home", headers=h).json()["sankalp"] == s["promise"]
    assert client.get("/api/sankalp", headers=new_user()[0]).json() is None  # only its owner sees it
    assert make(client, h, reason="low_motivation").json()["sankalp"]["plan"].endswith("just 5 minutes.")
    assert client.delete("/api/sankalp", headers=h).status_code == 204
    assert client.get("/api/home", headers=h).json()["sankalp"] is None


@pytest.mark.parametrize("scores,safety,phone", [
    ({"urgent": 0.9}, "urgent", "112"), ({"distress": 0.9}, "support", "14416"), ({"unsafe": 0.9}, "unsafe", None)])
def test_unsafe_promises_are_never_saved(client, h, fake_sarvam, scores, safety, phone):
    fake_sarvam.scores |= scores
    r = make(client, h, "lose 20 kg in a month by not eating").json()
    assert (r["sankalp"], r["safety"], (r["help_line"] or {}).get("phone")) == (None, safety, phone)
    assert fake_sarvam.calls["chat"] == 0
    assert client.get("/api/sankalp", headers=h).json() is None


def test_bad_input_and_ai_failures(client, h, fake_sarvam):
    for more in ({"obstacle": " "}, {"obstacle": "x", "reason": "no_time"}, {"reason": "lazy"}):
        assert_error(make(client, h, **more), 400, "invalid_request")
    assert_error(make(client, h, " "), 400, "invalid_request")
    fake_sarvam.chat_by_schema["Tidy"] = {**TIDY, "promise": "I will lose 15 kg."}  # a number they never said
    assert make(client, h).json()["sankalp"]["promise"] == WORDS
    fake_sarvam.fail = {"chat"}
    assert sankalp.tidy(User(id="x", lang="en"), WORDS + ".").reminder == f'You told me: "{WORDS}."'
    long = make(client, h, "word " * 99).json()["sankalp"]["promise"]
    assert len(long) <= 160 and long.endswith("…")
    fake_sarvam.fail = {"decide"}
    assert_error(make(client, h, "something new"), 503, "ai_unavailable")  # not saved without the safety check
    assert client.get("/api/sankalp", headers=h).json()["promise"] == long


@pytest.mark.parametrize("lang", ["en", "hi", "bn"])
def test_bro_brings_it_back_without_ai(client, missed, fake_sarvam, lang):  # noqa: F811
    headers, monday = missed(lang)
    fake_sarvam.chat_by_schema["Tidy"] = TIDY
    make(client, headers)
    c = start(client, headers, monday["id"]).json()
    assert c["sankalp"] is None
    fake_sarvam.fail = {"chat", "decide"}
    c = client.post(f"/api/checkins/{c['id']}/reply", json={"reason": "no_time"}, headers=headers).json()
    assert c["bro"]["text"] == f"{TIDY['reminder']} {MESSAGES[lang]['sankalp']['expected'].format(minutes=10)}"
    assert c["sankalp"] == TIDY["promise"]


def test_the_ai_reply_gets_the_promise_but_a_safety_reply_never_does(client, missed, fake_sarvam):  # noqa: F811
    headers, monday = missed()
    fake_sarvam.chat_by_schema["Tidy"] = TIDY
    make(client, headers)
    fake_sarvam.chat_reply = "For your daughter! " + "We planned for this. " * 9 + "10 minutes."  # longer than 200
    c = proposed(client, headers, monday["id"])
    assert c["bro"]["text"] == fake_sarvam.chat_reply
    assert '"they_expected_this": true' in fake_sarvam.last["chat"]["user"] and "their_promise" in fake_sarvam.last["chat"]["system"]
    client.post(f"/api/checkins/{c['id']}/choose", json={"choice": "move"}, headers=headers)

    headers, monday = missed()
    make(client, headers)
    fake_sarvam.scores |= {"urgent": 0.9}
    c = proposed(client, headers, monday["id"], "chest pain")
    assert (c["sankalp"], c["bro"]["text"]) == (None, MESSAGES["en"]["urgent"])


def test_every_language_has_every_message_and_the_demo_has_a_promise(client, new_user):
    keys = {lang: (set(m["sankalp"]), set(m["sankalp"]["if_then"])) for lang, m in coach.messages().items()}
    assert keys["en"] == keys["hi"] == keys["bn"]
    for lang in keys:
        r = client.post("/api/session", json={"lang": lang, "demo": True}).json()
        auth = {"Authorization": f"Bearer {r['token']}"}
        assert client.get("/api/home", headers=auth).json()["sankalp"] == MESSAGES[lang]["sankalp"]["demo"]["promise"]
        assert client.delete("/api/me", headers=auth).status_code == 204
