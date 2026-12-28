"""Feature 3: planner, sets, complete and missed detection."""

from datetime import date

from app import config
from app.services import planner
from tests.test_base import assert_error

MON, TUE, WED, FRI = "2026-12-28", "2026-12-29", "2026-12-30", "2027-01-01"
WORKOUT_KEYS = {"id", "date", "time", "title", "duration_min", "place", "status", "exercises"}
EXERCISE_KEYS = {
    "id", "exercise_slug", "name", "target_sets", "target_reps", "target_seconds",
    "rest_seconds", "sets", "last_time",
}
SET_KEYS = {"set_number", "reps", "seconds", "weight_kg"}


def onboard(client, headers, days=("mon", "wed", "fri"), time="19:00"):
    r = client.patch(
        "/api/me",
        json={"goal": "stay_fit", "gym_days": list(days), "gym_time": time, "diet": "vegetarian"},
        headers=headers,
    )
    assert r.status_code == 200, r.text


def workouts(client, headers, start="2026-12-28", end="2027-01-10"):
    r = client.get("/api/workouts", params={"from": start, "to": end}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def by_date(items, day):
    return next(w for w in items if w["date"] == day)


def log_set(client, headers, workout, exercise_index=0, set_number=1, **values):
    exercise = workout["exercises"][exercise_index]
    body = {"reps": None, "seconds": None, "weight_kg": None, **values}
    return client.put(
        f"/api/workouts/{workout['id']}/exercises/{exercise['id']}/sets/{set_number}",
        json=body,
        headers=headers,
    )


# ---------- Data files ----------
def test_data_files_are_consistent():
    exercises = planner.exercises()
    templates = planner.templates()
    assert len(exercises) == 10
    assert set(templates) == {"A", "B", "home_10", "light_15", "start_5"}
    for slug, ex in exercises.items():
        assert set(ex["name"]) == {"en", "hi", "bn"}, slug
        assert ex["measure"] in ("reps", "seconds")
    for key, t in templates.items():
        assert set(t["title"]) == {"en", "hi", "bn"}
        for item in t["exercises"]:
            ex = exercises[item["slug"]]  # every slug exists
            if ex["measure"] == "reps":
                assert item.get("reps") and "seconds" not in item, (key, item)
            else:
                assert item.get("seconds") and "reps" not in item, (key, item)
    for key in ("A", "B"):
        assert templates[key]["duration_min"] == 45 and templates[key]["place"] == "gym"
    for key, minutes in (("home_10", 10), ("light_15", 15), ("start_5", 5)):
        assert templates[key]["duration_min"] == minutes and templates[key]["place"] == "home"
        assert all(exercises[i["slug"]]["equipment"] == "none" for i in templates[key]["exercises"])


# ---------- Planning ----------
def test_onboarding_plans_14_days_alternating(client, new_user, clock):
    headers, _ = new_user()
    assert workouts(client, headers) == []  # nothing before onboarding is finished
    onboard(client, headers)

    items = workouts(client, headers)
    assert [w["date"] for w in items] == [MON, WED, FRI, "2027-01-04", "2027-01-06", "2027-01-08"]
    assert [w["title"] for w in items] == ["Full body A", "Full body B"] * 3
    w = items[0]
    assert set(w) == WORKOUT_KEYS
    assert w["time"] == "19:00" and w["status"] == "planned"
    assert w["duration_min"] == 45 and w["place"] == "gym"
    assert set(w["exercises"][0]) == EXERCISE_KEYS
    plank = w["exercises"][-1]
    assert plank["exercise_slug"] == "plank"
    assert plank["target_reps"] is None and plank["target_seconds"] == 30
    assert all(e["sets"] == [] and e["last_time"] == [] for e in w["exercises"])


def test_no_workout_today_if_it_has_already_started(client, new_user, clock):
    clock.set_ist(2026, 12, 28, 19, 30)
    headers, _ = new_user()
    onboard(client, headers)
    items = workouts(client, headers)
    assert items[0]["date"] == WED
    assert items[0]["title"] == "Full body A"


def test_names_follow_language(client, new_user, clock):
    headers, _ = new_user(lang="hi")
    onboard(client, headers)
    w = workouts(client, headers)[0]
    assert w["title"] == "फुल बॉडी A"
    assert w["exercises"][0]["name"] == "गॉब्लेट स्क्वाट"


def test_other_profile_changes_keep_the_plan(client, new_user, clock):
    headers, _ = new_user()
    onboard(client, headers)
    before = [w["id"] for w in workouts(client, headers)]
    client.patch("/api/me", json={"name": "Riya", "goal": "build_muscle"}, headers=headers)
    assert [w["id"] for w in workouts(client, headers)] == before


def test_schedule_change_replaces_only_future_planned(client, new_user, clock):
    headers, _ = new_user()
    onboard(client, headers)
    monday = by_date(workouts(client, headers), MON)

    # Do Monday's workout.
    clock.set_ist(2026, 12, 28, 19, 30)
    assert log_set(client, headers, monday, reps=10, weight_kg=12).status_code == 200
    assert client.post(f"/api/workouts/{monday['id']}/complete", headers=headers).status_code == 200

    # Then switch to Tuesdays and Thursdays at 07:00.
    clock.set_ist(2026, 12, 28, 21, 0)
    onboard(client, headers, days=("tue", "thu"), time="07:00")
    items = workouts(client, headers)
    assert by_date(items, MON)["status"] == "completed"  # kept
    assert [w["date"] for w in items] == [MON, TUE, "2026-12-31", "2027-01-05", "2027-01-07"]
    assert [w["title"] for w in items] == ["Full body A", "Full body B", "Full body A", "Full body B", "Full body A"]
    assert all(w["time"] == "07:00" for w in items[1:])


# ---------- Missed detection ----------
def test_missed_three_hours_after_start(client, new_user, clock):
    headers, _ = new_user()
    onboard(client, headers)
    clock.set_ist(2026, 12, 28, 21, 59)
    assert by_date(workouts(client, headers), MON)["status"] == "planned"
    clock.set_ist(2026, 12, 28, 22, 0)
    assert by_date(workouts(client, headers), MON)["status"] == "missed"


def test_missed_when_the_date_ends_either_side_of_midnight_ist(client, new_user, clock):
    headers, _ = new_user()
    onboard(client, headers, time="22:30")

    # 18:29:59 UTC is 23:59:59 IST on Monday: still Monday, still planned.
    clock.set_utc(2026, 12, 28, 18, 29, 59)
    assert config.today_ist() == date(2026, 12, 28)
    assert by_date(workouts(client, headers), MON)["status"] == "planned"

    # 18:30 UTC is 00:00 IST on Tuesday: Monday has ended, so it's missed.
    clock.set_utc(2026, 12, 28, 18, 30, 0)
    assert config.today_ist() == date(2026, 12, 29)
    assert by_date(workouts(client, headers), MON)["status"] == "missed"


def test_completed_workouts_are_never_marked_missed(client, new_user, clock):
    headers, _ = new_user()
    onboard(client, headers)
    clock.set_ist(2026, 12, 28, 19, 10)
    monday = by_date(workouts(client, headers), MON)
    log_set(client, headers, monday, reps=10)
    client.post(f"/api/workouts/{monday['id']}/complete", headers=headers)
    clock.set_ist(2026, 12, 29, 9, 0)
    assert by_date(workouts(client, headers), MON)["status"] == "completed"


# ---------- Sets ----------
def test_log_and_update_a_set(client, new_user, clock):
    headers, _ = new_user()
    onboard(client, headers)
    monday = by_date(workouts(client, headers), MON)

    r = log_set(client, headers, monday, reps=10, weight_kg=12.5)
    assert r.status_code == 200
    sets = r.json()["exercises"][0]["sets"]
    assert sets == [{"set_number": 1, "reps": 10, "seconds": None, "weight_kg": 12.5}]
    assert set(sets[0]) == SET_KEYS

    r = log_set(client, headers, monday, reps=8, weight_kg=15)  # same set again: updated
    assert r.json()["exercises"][0]["sets"] == [{"set_number": 1, "reps": 8, "seconds": None, "weight_kg": 15.0}]

    r = log_set(client, headers, monday, exercise_index=4, seconds=35)  # plank is timed
    assert r.json()["exercises"][4]["sets"][0]["seconds"] == 35

    # Survives a refresh.
    again = client.get(f"/api/workouts/{monday['id']}", headers=headers).json()
    assert again["exercises"][0]["sets"][0]["reps"] == 8


def test_set_validation(client, new_user, clock):
    headers, _ = new_user()
    onboard(client, headers)
    items = workouts(client, headers)
    monday, wednesday = by_date(items, MON), by_date(items, WED)

    assert_error(log_set(client, headers, monday, seconds=30), 400, "invalid_request")  # counted needs reps
    assert_error(log_set(client, headers, monday, exercise_index=4, reps=10), 400, "invalid_request")  # timed needs seconds
    assert_error(log_set(client, headers, monday, set_number=0, reps=10), 400, "invalid_request")
    assert_error(log_set(client, headers, monday, reps=-1), 400, "invalid_request")
    exercise = monday["exercises"][0]["id"]
    r = client.put(f"/api/workouts/{monday['id']}/exercises/{exercise}/sets/1", json={"reps": 10}, headers=headers)
    assert_error(r, 400, "invalid_request")  # every key must be sent
    r = client.put(f"/api/workouts/{monday['id']}/exercises/nope/sets/1",
                   json={"reps": 10, "seconds": None, "weight_kg": None}, headers=headers)
    assert_error(r, 404, "not_found")
    assert_error(log_set(client, headers, wednesday, reps=10), 409, "wrong_state")  # future


# ---------- Complete ----------
def test_complete_needs_a_logged_set(client, new_user, clock):
    headers, _ = new_user()
    onboard(client, headers)
    monday = by_date(workouts(client, headers), MON)
    url = f"/api/workouts/{monday['id']}/complete"

    assert_error(client.post(url, headers=headers), 409, "wrong_state")
    log_set(client, headers, monday, reps=10)
    r = client.post(url, headers=headers)
    assert r.status_code == 200
    assert r.json()["status"] == "completed"
    assert_error(client.post(url, headers=headers), 409, "wrong_state")  # already completed


def test_missed_workout_can_still_be_completed(client, new_user, clock):
    headers, _ = new_user()
    onboard(client, headers)
    clock.set_ist(2026, 12, 29, 9, 0)
    monday = by_date(workouts(client, headers), MON)
    assert monday["status"] == "missed"
    log_set(client, headers, monday, reps=10)
    assert client.post(f"/api/workouts/{monday['id']}/complete", headers=headers).json()["status"] == "completed"


def test_future_workout_cannot_be_completed(client, new_user, clock):
    headers, _ = new_user()
    onboard(client, headers)
    wednesday = by_date(workouts(client, headers), WED)
    assert_error(client.post(f"/api/workouts/{wednesday['id']}/complete", headers=headers), 409, "wrong_state")


def test_last_time_shows_previous_sets(client, new_user, clock):
    headers, _ = new_user()
    onboard(client, headers)
    clock.set_ist(2026, 12, 28, 19, 15)
    monday = by_date(workouts(client, headers), MON)
    log_set(client, headers, monday, reps=10, weight_kg=12)
    log_set(client, headers, monday, set_number=2, reps=9, weight_kg=12)
    client.post(f"/api/workouts/{monday['id']}/complete", headers=headers)

    friday = by_date(workouts(client, headers), FRI)  # next A workout
    squat = friday["exercises"][0]
    assert squat["exercise_slug"] == "goblet-squat"
    assert squat["last_time"] == [
        {"set_number": 1, "reps": 10, "seconds": None, "weight_kg": 12.0},
        {"set_number": 2, "reps": 9, "seconds": None, "weight_kg": 12.0},
    ]
    assert friday["exercises"][1]["last_time"] == []  # bench press wasn't logged
    # Monday itself has no earlier workout.
    assert by_date(workouts(client, headers), MON)["exercises"][0]["last_time"] == []


# ---------- Ranges and isolation ----------
def test_range_rules(client, new_user):
    headers, _ = new_user()
    get = lambda **p: client.get("/api/workouts", params=p, headers=headers)  # noqa: E731
    assert get(**{"from": "2026-12-01", "to": "2026-12-31"}).status_code == 200  # 31 days
    assert_error(get(**{"from": "2026-12-01", "to": "2027-01-01"}), 400, "invalid_request")  # 32 days
    assert_error(get(**{"from": "2026-12-10", "to": "2026-12-01"}), 400, "invalid_request")
    assert_error(get(**{"from": "28-12-2026", "to": "2026-12-31"}), 400, "invalid_request")
    assert_error(get(**{"from": "2026-12-01"}), 400, "invalid_request")


def test_users_cannot_see_or_change_each_others_workouts(client, new_user, clock):
    headers_a, _ = new_user()
    headers_b, _ = new_user()
    onboard(client, headers_a)
    monday = by_date(workouts(client, headers_a), MON)

    assert workouts(client, headers_b) == []
    assert_error(client.get(f"/api/workouts/{monday['id']}", headers=headers_b), 404, "not_found")
    assert_error(log_set(client, headers_b, monday, reps=10), 404, "not_found")
    assert_error(client.post(f"/api/workouts/{monday['id']}/complete", headers=headers_b), 404, "not_found")
    assert workouts(client, headers_a)[0]["exercises"][0]["sets"] == []


def test_delete_me_removes_workouts(client, new_user, clock):
    from app.db import SessionLocal
    from app.models import Workout, WorkoutExercise

    headers, _ = new_user()
    onboard(client, headers)
    client.delete("/api/me", headers=headers)
    with SessionLocal() as db:
        assert db.query(Workout).count() == 0
        assert db.query(WorkoutExercise).count() == 0


def test_refresh_missed_never_leaves_a_transaction_open(client, new_user):
    from app.db import SessionLocal
    from app.services import planner

    _, user = new_user(demo=True)
    with SessionLocal() as db:
        planner.refresh_missed(db, user["id"])  # nothing to change
        assert not db.in_transaction()
