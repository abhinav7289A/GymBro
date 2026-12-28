"""Feature 8: the weekly report."""

from app.services import coach
from tests.test_base import assert_error
from tests.test_food import add
from tests.test_home import demo
from tests.test_workouts import MON

REPORT_KEYS = {"from", "to", "workouts", "days", "food", "reasons", "summary", "suggestion", "audio_url"}
REPORT_EN = coach.messages()["en"]["report"]


def get_report(client, headers):
    r = client.get("/api/report", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_report_shape_for_a_new_user(client, new_user, clock, fake_sarvam):
    headers, _ = new_user()
    fake_sarvam.fail.add("chat")
    r = get_report(client, headers)
    assert set(r) == REPORT_KEYS
    assert r["from"] == "2026-12-22" and r["to"] == MON
    assert len(r["days"]) == 7 and r["days"][-1]["date"] == MON
    assert all(d == {"date": d["date"], "workout": None, "kcal": None, "protein": None} for d in r["days"])
    assert r["food"] == {"days_logged": 0, "average": None, "targets": None}
    assert r["reasons"] == []
    assert r["workouts"] == {"completed": 0, "planned": 0}
    assert r["summary"] == f"{REPORT_EN['no_workouts']} {REPORT_EN['no_food']}"
    assert r["suggestion"] == REPORT_EN["suggestion"]["default"]
    assert r["audio_url"].startswith("/api/speech/")
    assert_error(client.get("/api/report"), 401, "unauthorized")


def test_days_not_logged_are_null_and_averages_use_logged_days(client, new_user, clock, fake_sarvam):
    headers, _ = new_user()
    add(client, headers, [{"food_id": "roti", "quantity": 2, "unit": "piece"}], date="2026-12-27")
    add(client, headers, [{"food_id": "roti", "quantity": 4, "unit": "piece"}], date=MON)
    r = get_report(client, headers)
    by_date = {d["date"]: d for d in r["days"]}
    assert by_date["2026-12-26"]["kcal"] is None and by_date["2026-12-26"]["protein"] is None
    two, four = by_date["2026-12-27"]["kcal"], by_date[MON]["kcal"]
    assert two > 0 and four > two
    assert r["food"]["days_logged"] == 2
    assert r["food"]["average"]["kcal"] == round((two + four) / 2)


def test_demo_report_shows_the_low_energy_pattern(client, clock, fake_sarvam):
    fake_sarvam.fail.add("chat")
    headers, _ = demo(client)
    r = get_report(client, headers)
    assert r["workouts"] == {"completed": 3, "planned": 4}
    assert r["reasons"][0]["reason"] == "low_energy" and r["reasons"][0]["count"] >= 2
    statuses = [d["workout"] for d in r["days"]]
    assert statuses.count("completed") == 3 and statuses[-1] == "missed"
    assert r["food"]["days_logged"] == 1
    assert REPORT_EN["reasons"]["low_energy"] in r["summary"]
    assert r["suggestion"] == REPORT_EN["suggestion"]["low_energy"]


def test_ai_text_is_used_when_its_numbers_are_facts(client, clock, fake_sarvam):
    headers, _ = demo(client)
    fake_sarvam.chat_json_reply = {"summary": "3 of 4 workouts done this week, nice!", "suggestion": "Snack before tired sessions."}
    r = get_report(client, headers)
    assert r["summary"] == "3 of 4 workouts done this week, nice!"
    assert '"workouts_completed": 3' in fake_sarvam.last["chat"]["user"]


def test_ai_text_with_an_invented_number_is_rejected(client, clock, fake_sarvam):
    headers, _ = demo(client)
    fake_sarvam.chat_json_reply = {"summary": "You burned 900 calories this week!", "suggestion": "Keep it up."}
    r = get_report(client, headers)
    assert "900" not in r["summary"]
    assert r["summary"].startswith(REPORT_EN["workouts"].format(completed=3, planned=4))


def test_report_is_cached_by_day_language_and_facts(client, new_user, clock, fake_sarvam):
    headers, _ = new_user()
    fake_sarvam.chat_json_reply = {"summary": "Quiet week.", "suggestion": "Start small."}
    first = get_report(client, headers)
    get_report(client, headers)
    assert fake_sarvam.calls["chat"] == 1  # reopening costs nothing
    assert get_report(client, headers)["audio_url"] == first["audio_url"]

    add(client, headers, [{"food_id": "roti", "quantity": 1, "unit": "piece"}], date=MON)  # facts change
    get_report(client, headers)
    assert fake_sarvam.calls["chat"] == 2

    client.patch("/api/me", json={"lang": "hi"}, headers=headers)  # language changes
    get_report(client, headers)
    assert fake_sarvam.calls["chat"] == 3
    assert "Hindi" in fake_sarvam.last["chat"]["system"]


def test_reasons_only_cover_28_days(client, clock, fake_sarvam):
    fake_sarvam.fail.add("chat")
    headers, _ = demo(client)  # low-energy misses 9, 13 and 20 days ago
    clock.set_ist(2027, 1, 11, 9, 0)  # 14 days later: 23, 27 and 34 days ago
    r = get_report(client, headers)
    assert r["reasons"] == [{"reason": "low_energy", "count": 2}]
