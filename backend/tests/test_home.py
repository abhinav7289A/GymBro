"""Feature 6: Home and the demo user."""

import pytest

from app.db import SessionLocal
from app.models import Checkin, FoodEntry, Workout
from app.services import coach
from tests.test_base import assert_error
from tests.test_coach import choose, say, start
from tests.test_food import add
from tests.test_workouts import MON, by_date, log_set, onboard, workouts

HOME_KEYS = {"date", "greeting", "workout", "food", "lesson", "week", "missed", "nudge", "sankalp"}
TODAY = MON


def home(client, headers):
    r = client.get("/api/home", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


# ---------- Home for a normal user ----------
def test_home_shape_and_rest_day(client, new_user, clock):
    headers, _ = new_user()
    h = home(client, headers)
    assert set(h) == HOME_KEYS
    assert h["date"] == TODAY
    assert h["greeting"] == "Good morning!"  # 06:00, no name yet
    assert h["workout"] is None  # a rest day
    assert h["food"] == {"totals": {"kcal": 0, "protein": 0.0, "carbs": 0.0, "fat": 0.0, "fibre": 0.0}, "targets": None}
    assert h["lesson"] is None and h["missed"] is None and h["nudge"] is None
    assert h["week"] == {"completed": 0, "planned": 0}
    assert_error(client.get("/api/home"), 401, "unauthorized")


def test_greeting_uses_name_language_and_time(client, new_user, clock):
    headers, _ = new_user("hi")
    client.patch("/api/me", json={"name": "Riya"}, headers=headers)
    clock.set_ist(2026, 12, 28, 19, 0)
    assert home(client, headers)["greeting"] == "शुभ संध्या, Riya!"


def test_home_shows_todays_workout_and_tops_up(client, new_user, clock):
    headers, _ = new_user()
    onboard(client, headers)
    with SessionLocal() as db:  # remove the plan to show that opening Home rebuilds it
        db.query(Workout).delete()
        db.commit()
    h = home(client, headers)
    assert h["workout"]["date"] == TODAY and h["workout"]["title"] == "Full body A"
    assert len(workouts(client, headers)) == 6


def test_week_counts_due_workouts(client, new_user, clock):
    headers, _ = new_user()
    onboard(client, headers, time="07:00")
    assert home(client, headers)["week"] == {"completed": 0, "planned": 0}  # 06:00: not due yet
    clock.set_ist(2026, 12, 28, 7, 30)
    monday = by_date(workouts(client, headers), MON)
    log_set(client, headers, monday, reps=10)
    client.post(f"/api/workouts/{monday['id']}/complete", headers=headers)
    assert home(client, headers)["week"] == {"completed": 1, "planned": 1}


def test_missed_card_until_the_checkin_closes(client, new_user, clock, fake_sarvam):
    headers, _ = new_user()
    onboard(client, headers, days=("mon", "tue", "thu"), time="07:00")
    clock.set_ist(2026, 12, 28, 10, 30)
    h = home(client, headers)
    monday = by_date(workouts(client, headers), MON)
    assert h["missed"] == {"workout_id": monday["id"], "title": "Full body A", "date": MON}

    c = start(client, headers, monday["id"]).json()
    assert home(client, headers)["missed"] is not None  # still open
    say(client, headers, c["id"])
    choose(client, headers, c["id"], "start_now")
    h = home(client, headers)
    assert h["missed"] is None
    assert h["workout"]["title"] == "10-minute home workout"  # the moved one isn't shown


def test_missed_card_only_for_the_last_3_days(client, new_user, clock):
    headers, _ = new_user()
    onboard(client, headers, days=("mon",), time="07:00")
    clock.set_ist(2026, 12, 30, 9, 0)  # Wednesday: Monday is 2 days ago
    assert home(client, headers)["missed"]["date"] == MON
    clock.set_ist(2026, 12, 31, 9, 0)  # Thursday: 3 days ago
    assert home(client, headers)["missed"] is None


# ---------- Nudge ----------
def nudge_user(client, new_user, diet="vegetarian"):
    headers, _ = new_user()
    client.patch("/api/me", json={"diet": diet, "targets": {"kcal": 2000, "protein": 100, "carbs": 250, "fat": 60, "fibre": 30}},
                 headers=headers)
    return headers


def test_nudge_after_6pm_when_protein_is_low(client, new_user, clock):
    headers = nudge_user(client, new_user)
    clock.set_ist(2026, 12, 28, 17, 59)
    add(client, headers, [{"food_id": "roti", "quantity": 2, "unit": "piece"}])
    assert home(client, headers)["nudge"] is None  # before 18:00
    clock.set_ist(2026, 12, 28, 18, 0)
    n = home(client, headers)["nudge"]
    assert n["type"] == "protein_low"
    assert "4 g of your 100 g" in n["text"]
    assert len(n["foods"]) == 3
    assert all(f["id"] not in ("roast-chicken", "egg", "chicken-curry") for f in n["foods"])  # vegetarian


def test_no_nudge_without_food_targets_or_when_protein_is_fine(client, new_user, clock):
    clock.set_ist(2026, 12, 28, 20, 0)
    headers = nudge_user(client, new_user)
    assert home(client, headers)["nudge"] is None  # nothing logged
    add(client, headers, [{"food_id": "paneer-cheela", "quantity": 3, "unit": "piece"}])  # about 73 g
    assert home(client, headers)["nudge"] is None  # 73 g >= 60% of 100 g

    other, _ = new_user()  # no targets
    add(client, other, [{"food_id": "roti", "quantity": 1, "unit": "piece"}])
    assert home(client, other)["nudge"] is None


@pytest.mark.parametrize("diet,allowed", [("vegan", {"vegan"}), ("eggetarian", {"vegan", "vegetarian", "eggetarian"})])
def test_nudge_foods_match_the_diet(client, new_user, clock, diet, allowed):
    from app.services import food

    clock.set_ist(2026, 12, 28, 20, 0)
    headers = nudge_user(client, new_user, diet)
    add(client, headers, [{"food_id": "rice", "quantity": 1, "unit": "katori"}])
    foods = home(client, headers)["nudge"]["foods"]
    assert foods and all(food.get(f["id"])["diet"] in allowed for f in foods)


# ---------- Demo user ----------
def demo(client):
    r = client.post("/api/session", json={"lang": "en", "demo": True})
    assert r.status_code == 201
    return {"Authorization": f"Bearer {r.json()['token']}"}, r.json()["user"]


def test_demo_reaches_home_with_a_missed_workout(client, clock):
    clock.set_ist(2026, 12, 28, 9, 0)
    headers, user = demo(client)
    assert user["is_demo"] and user["onboarded"] and user["name"] == "Aarav"
    h = home(client, headers)
    assert h["greeting"] == "Good morning, Aarav!"
    assert h["missed"] is not None and h["missed"]["date"] == TODAY
    assert h["week"] == {"completed": 3, "planned": 4}
    assert h["food"]["targets"] == {"kcal": 2100, "protein": 90.0, "carbs": 270.0, "fat": 70.0, "fibre": 30.0}


def test_demo_food_totals_come_from_real_entries(client, clock):
    headers, user = demo(client)
    totals = home(client, headers)["food"]["totals"]
    assert totals["kcal"] == pytest.approx(1420, rel=0.05)
    assert totals["protein"] == pytest.approx(62, rel=0.05)
    with SessionLocal() as db:
        rows = db.query(FoodEntry).filter_by(user_id=user["id"]).all()
        assert len(rows) >= 5
        assert totals["kcal"] == sum(r.nutrition["kcal"] for r in rows)


def test_demo_has_earlier_low_energy_misses_and_completed_sets(client, clock):
    headers, user = demo(client)
    with SessionLocal() as db:
        reasons = [c.reason for c in db.query(Checkin).filter_by(user_id=user["id"]).all()]
        assert reasons.count("low_energy") >= 2
    items = workouts(client, headers, start="2026-12-22", end="2026-12-28")
    completed = [w for w in items if w["status"] == "completed"]
    assert len(completed) == 3
    assert all(e["sets"] for w in completed for e in w["exercises"])


def test_demo_full_coach_path(client, clock, fake_sarvam):
    """Welcome, demo, Home, Coach, reply, new plan, start workout."""
    clock.set_ist(2026, 12, 28, 9, 0)
    headers, _ = demo(client)
    missed = home(client, headers)["missed"]
    c = start(client, headers, missed["workout_id"]).json()
    assert c["bro"]["text"] == coach.messages()["en"]["opening"].format(title=missed["title"])
    fake_sarvam.reason = ("low_energy", 0.92)
    c = say(client, headers, c["id"], "bahut thaka hua tha").json()
    assert c["after"]["duration_min"] == 15
    w = choose(client, headers, c["id"], "start_now").json()["workout"]
    assert w["status"] == "planned" and w["place"] == "home"
    assert home(client, headers)["missed"] is None


def test_demo_users_are_separate(client, clock):
    a, ua = demo(client)
    b, ub = demo(client)
    assert ua["id"] != ub["id"]
    with SessionLocal() as db:
        assert db.query(FoodEntry).filter_by(user_id=ua["id"]).count() == db.query(FoodEntry).filter_by(user_id=ub["id"]).count()
