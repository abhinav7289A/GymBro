"""Feature 1: sessions, profile, errors and /healthz."""

USER_KEYS = {
    "id", "name", "handle", "email", "lang", "goal", "gym_days", "gym_time", "diet",
    "body", "targets", "onboarded", "is_demo",
}
NUTRITION_KEYS = {"kcal", "protein", "carbs", "fat", "fibre"}

BODY = {"age": 30, "sex": "male", "height_cm": 180, "weight_kg": 80}


def assert_error(r, status: int, code: str) -> None:
    assert r.status_code == status, r.text
    body = r.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "retryable"}
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["retryable"], bool)


# ---------- Health and errors ----------
def test_healthz(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"ok": True}


def test_unknown_api_path_uses_error_shape(client):
    assert_error(client.get("/api/does-not-exist"), 404, "not_found")


def test_validation_error_uses_error_shape(client):
    assert_error(client.post("/api/session", json={"lang": "fr", "demo": False}), 400, "invalid_request")
    assert_error(client.post("/api/session", content=b"not json"), 400, "invalid_request")


def test_missing_and_unknown_tokens(client):
    assert_error(client.get("/api/me"), 401, "unauthorized")
    assert_error(client.get("/api/me", headers={"Authorization": "Bearer nope"}), 401, "unauthorized")
    assert_error(client.get("/api/me", headers={"Authorization": "Basic abc"}), 401, "unauthorized")


# ---------- Session ----------
def test_sign_up_shape(client):
    assert_error(client.post("/api/session", json={"lang": "hi", "demo": False}), 400, "invalid_request")
    r = client.post("/api/account/signup", json={"email": " Asha@Example.com ", "password": "12345678", "lang": "hi"})
    assert r.status_code == 201
    data = r.json()
    assert set(data) == {"token", "user"}
    user = data["user"]
    assert set(user) == USER_KEYS
    assert user["lang"] == "hi"
    assert user["name"] is None and user["handle"] is None
    assert user["email"] == "asha@example.com"
    assert user["gym_days"] == []
    assert user["body"] is None and user["targets"] is None
    assert user["onboarded"] is False
    assert user["is_demo"] is False


def test_token_is_not_stored_in_plain_text(client, new_user):
    from app.db import SessionLocal
    from app.models import Account, Login, User

    headers, _ = new_user()
    token = headers["Authorization"].split(" ", 1)[1]
    with SessionLocal() as db:
        stored = db.query(User).one()
        login = db.query(Login).one()
        assert token not in (stored.token_hash, login.token_hash)
        assert len(login.token_hash) == 64
        assert "correct horse" not in db.query(Account).one().password_hash


def test_demo_session(new_user):
    _, user = new_user(demo=True)
    assert user["is_demo"] is True
    assert user["name"] == "Aarav"
    assert user["onboarded"] is True
    assert len(user["gym_days"]) == 4
    assert user["targets"] == {"kcal": 2100, "protein": 90.0, "carbs": 270.0, "fat": 70.0, "fibre": 30.0}


def test_session_rate_limit(client):
    for _ in range(20):
        assert client.post("/api/session", json={"lang": "en", "demo": True}).status_code == 201
    assert_error(client.post("/api/session", json={"lang": "en", "demo": True}), 429, "too_many_tries")
    body = {"email": "a@example.com", "password": "12345678", "lang": "en"}
    assert_error(client.post("/api/account/signup", json=body), 429, "too_many_tries")


def test_languages(client):
    r = client.get("/api/languages")
    assert r.status_code == 200
    assert r.json() == [
        {"id": "en", "name": "English"},
        {"id": "hi", "name": "हिन्दी"},
        {"id": "bn", "name": "বাংলা"},
    ]


# ---------- Profile ----------
def test_get_me(client, new_user):
    headers, user = new_user(lang="bn")
    r = client.get("/api/me", headers=headers)
    assert r.status_code == 200
    assert r.json() == user


def test_onboarding_fields_set_onboarded(client, new_user):
    headers, _ = new_user()
    profile = {"handle": "asha", "name": "Asha", "bio": ""}
    assert client.put("/api/community/me", json=profile, headers=headers).status_code == 200
    assert client.get("/api/me", headers=headers).json()["name"] == "Asha"
    steps = [
        {"goal": "build_muscle"},
        {"gym_days": ["fri", "mon", "wed", "mon"]},
        {"gym_time": "19:00"},
        {"diet": "eggetarian"},
    ]
    for i, step in enumerate(steps):
        r = client.patch("/api/me", json=step, headers=headers)
        assert r.status_code == 200, r.text
        assert r.json()["onboarded"] is (i == len(steps) - 1)
    user = r.json()
    assert user["gym_days"] == ["mon", "wed", "fri"]  # sorted, duplicates removed
    assert user["targets"] is None  # no body, no targets


def test_patch_rejects_bad_values(client, new_user):
    headers, _ = new_user()
    bad = [
        {"gym_time": "25:00"},
        {"gym_time": "7pm"},
        {"gym_days": []},
        {"gym_days": ["someday"]},
        {"gym_days": None},
        {"lang": None},
        {"goal": "get_huge"},
        {"body": {**BODY, "age": 12}},
        {"body": {**BODY, "height_cm": 250}},
        {"body": {**BODY, "weight_kg": 20}},
        {"unknown_field": 1},
    ]
    for payload in bad:
        assert_error(client.patch("/api/me", json=payload, headers=headers), 400, "invalid_request")


def test_name_is_trimmed_and_can_be_cleared(client, new_user):
    headers, _ = new_user()
    assert client.patch("/api/me", json={"name": "  Riya  "}, headers=headers).json()["name"] == "Riya"
    assert client.patch("/api/me", json={"name": None}, headers=headers).json()["name"] is None


def test_body_sets_targets_and_null_clears_them(client, new_user):
    headers, _ = new_user()
    user = client.patch("/api/me", json={"body": BODY, "goal": "stay_fit"}, headers=headers).json()
    assert set(user["targets"]) == NUTRITION_KEYS
    assert isinstance(user["targets"]["kcal"], int)

    user = client.patch("/api/me", json={"body": None}, headers=headers).json()
    assert user["body"] is None
    assert user["targets"] is None


def test_targets_recalculate_when_profile_changes(client, new_user):
    headers, _ = new_user()
    client.patch("/api/me", json={"body": BODY, "goal": "stay_fit", "gym_days": ["mon"]}, headers=headers)
    before = client.get("/api/me", headers=headers).json()["targets"]["kcal"]
    after = client.patch(
        "/api/me", json={"gym_days": ["mon", "tue", "thu", "sat"]}, headers=headers
    ).json()["targets"]["kcal"]
    assert after > before


def test_custom_targets(client, new_user):
    headers, _ = new_user()
    custom = {"kcal": 2500, "protein": 120, "carbs": 300, "fat": 80, "fibre": 35}

    user = client.patch("/api/me", json={"targets": custom}, headers=headers).json()
    assert user["targets"]["kcal"] == 2500

    # Kept when the profile changes.
    user = client.patch("/api/me", json={"body": BODY}, headers=headers).json()
    assert user["targets"]["kcal"] == 2500

    # Sending null goes back to calculated targets.
    user = client.patch("/api/me", json={"targets": None}, headers=headers).json()
    assert user["targets"]["kcal"] != 2500


def test_custom_kcal_below_minimum_is_rejected(client, new_user):
    headers, _ = new_user()
    low = {"kcal": 1400, "protein": 60, "carbs": 150, "fat": 50, "fibre": 20}
    # Without body details the minimum is 1,500.
    assert_error(client.patch("/api/me", json={"targets": low}, headers=headers), 400, "invalid_request")
    # With body details the minimum is BMR (1,780 for this body).
    client.patch("/api/me", json={"body": BODY}, headers=headers)
    mid = {**low, "kcal": 1700}
    assert_error(client.patch("/api/me", json={"targets": mid}, headers=headers), 400, "invalid_request")
    # Nothing was saved by the failed requests.
    assert client.get("/api/me", headers=headers).json()["targets"]["kcal"] != 1700


def test_delete_me(client, new_user):
    headers, _ = new_user()
    r = client.delete("/api/me", headers=headers)
    assert r.status_code == 204
    assert r.content == b""
    assert_error(client.get("/api/me", headers=headers), 401, "unauthorized")


def test_users_cannot_touch_each_other(client, new_user):
    headers_a, user_a = new_user()
    headers_b, user_b = new_user()
    assert user_a["id"] != user_b["id"]

    client.patch("/api/me", json={"name": "A"}, headers=headers_a)
    assert client.get("/api/me", headers=headers_b).json()["name"] is None

    client.delete("/api/me", headers=headers_a)
    assert client.get("/api/me", headers=headers_b).status_code == 200
