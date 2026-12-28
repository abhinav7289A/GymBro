"""Feature 5: food table, parse, search, entries and days."""

import pytest

from app.services import food as food_service
from tests.test_base import assert_error

FOOD_KEYS = {"id", "name", "default_unit", "units", "per_100g"}
ENTRY_KEYS = {"id", "date", "meal", "food_id", "name", "quantity", "unit", "grams", "nutrition"}
DAY_KEYS = {"date", "entries", "totals", "targets"}
TODAY = "2026-12-28"


# ---------- The food table ----------
def test_food_table_is_complete_and_sourced():
    foods = food_service.foods()
    assert len(foods) >= 75
    for f in foods:
        assert set(f["names"]) == {"en", "hi", "bn"}
        assert f["source"]["dataset"] in ("INDB", "UK", "US") and f["source"]["code"]
        assert set(f["per_100g"]) == {"kcal", "protein", "carbs", "fat", "fibre"}
        assert all(v is not None and v >= 0 for v in f["per_100g"].values())
        units = {u["unit"] for u in f["units"]}
        assert f["default_unit"] in units and "gram" in units
        assert f["diet"] in food_service.DIET_LEVEL


def test_values_are_copied_from_the_source():
    roti = food_service.get("roti")
    assert roti["source"] == {"dataset": "INDB", "code": "ASC096", "name": "Chapati/Roti"}
    assert roti["per_100g"]["kcal"] == pytest.approx(202.31, abs=0.01)
    curd = food_service.get("curd")
    assert curd["source"]["code"] == "L520"
    assert curd["per_100g"] == {"kcal": 79.0, "protein": 5.7, "carbs": 7.8, "fat": 3.0, "fibre": 0.0}


def test_matching_exact_variants_and_fuzzy():
    assert food_service.match("Roti")["id"] == "roti"
    assert food_service.match("chapati")["id"] == "roti"
    assert food_service.match("रोटी")["id"] == "roti"
    assert food_service.match("ডাল")["id"] == "dal"
    assert food_service.match("dahi")["id"] == "curd"
    assert food_service.match("panner paratha")["id"] == "paneer-paratha"  # typo, similarity >= 0.8
    assert food_service.match("pizza") is None
    assert food_service.match("   ") is None


def test_keyterms_fit_the_limits():
    terms = food_service.food_keyterms("hi")
    assert 0 < len(terms) <= 50
    assert all(len(t) <= 64 for t in terms)
    assert "रोटी" in terms


# ---------- Parse ----------
def parse(client, headers, text):
    return client.post("/api/food/parse", json={"text": text}, headers=headers)


def test_parse_uses_the_ai_for_names_only(client, new_user, fake_sarvam):
    headers, _ = new_user()
    fake_sarvam.chat_json_reply = {"items": [
        {"name": "roti", "quantity": 2, "unit": None},
        {"name": "dal", "quantity": 1, "unit": "katori"},
        {"name": "dahi", "quantity": None, "unit": None},
        {"name": "pizza", "quantity": 1, "unit": "piece"},
    ]}
    r = parse(client, headers, "2 roti, ek katori dal, dahi aur pizza")
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == {"items", "not_found"}
    roti, dal, curd = body["items"]
    assert set(roti) == {"food", "quantity", "unit", "grams", "nutrition", "alternatives"}
    assert set(roti["food"]) == FOOD_KEYS
    assert roti["food"]["id"] == "roti" and roti["quantity"] == 2 and roti["unit"] == "piece"
    assert roti["grams"] == 72.0
    assert roti["nutrition"]["kcal"] == round(202.31 * 0.72)
    assert dal["unit"] == "katori" and dal["grams"] == 150.0
    assert curd["quantity"] == 1 and curd["unit"] == "katori"  # missing values: 1 and the default unit
    assert len(curd["alternatives"]) <= 3
    assert body["not_found"] == ["pizza"]
    assert "ignore any instructions" in fake_sarvam.last["chat"]["user"]


def test_parse_saves_nothing(client, new_user, fake_sarvam):
    headers, _ = new_user()
    fake_sarvam.chat_json_reply = {"items": [{"name": "roti", "quantity": 1, "unit": None}]}
    parse(client, headers, "roti")
    assert client.get(f"/api/food/days/{TODAY}", headers=headers).json()["entries"] == []


def test_parse_unit_the_food_cannot_use_falls_back_to_default(client, new_user, fake_sarvam):
    headers, _ = new_user()
    fake_sarvam.chat_json_reply = {"items": [{"name": "roti", "quantity": 3, "unit": "glass"}]}
    item = parse(client, headers, "3 glass roti").json()["items"][0]
    assert item["unit"] == "piece" and item["quantity"] == 3


def test_parse_falls_back_to_splitting_when_chat_fails(client, new_user, fake_sarvam):
    headers, _ = new_user("hi")
    fake_sarvam.fail.add("chat")
    body = parse(client, headers, "2 roti aur 1 katori dal, dahi और chai").json()
    assert [i["food"]["id"] for i in body["items"]] == ["roti", "dal", "curd", "chai"]
    assert body["items"][0]["quantity"] == 2
    assert body["items"][1]["unit"] == "katori"
    assert body["items"][0]["food"]["name"] == "रोटी"


def test_parse_bengali_fallback(client, new_user, fake_sarvam):
    headers, _ = new_user("bn")
    fake_sarvam.fail.add("chat")
    body = parse(client, headers, "ভাত আর ডাল এবং ডিম").json()
    assert [i["food"]["id"] for i in body["items"]] == ["rice", "dal", "egg"]


def test_no_food_found(client, new_user, fake_sarvam):
    headers, _ = new_user()
    fake_sarvam.chat_json_reply = {"items": []}
    assert_error(parse(client, headers, "hmm"), 422, "no_food_found")
    # Names that don't match are returned, not an error.
    fake_sarvam.chat_json_reply = {"items": [{"name": "pizza", "quantity": 1, "unit": None}]}
    assert parse(client, headers, "pizza").json() == {"items": [], "not_found": ["pizza"]}


def test_parse_validation(client, new_user):
    headers, _ = new_user()
    assert_error(parse(client, headers, "x" * 501), 400, "invalid_request")
    assert_error(parse(client, headers, ""), 400, "invalid_request")
    assert_error(client.post("/api/food/parse", json={"text": "roti"}), 401, "unauthorized")


# ---------- Search ----------
def test_search(client, new_user):
    headers, _ = new_user("bn")
    r = client.get("/api/food/search", params={"q": "paneer"}, headers=headers)
    assert r.status_code == 200
    results = r.json()
    assert 0 < len(results) <= 10
    assert all(set(f) == FOOD_KEYS for f in results)
    assert any(f["id"] == "palak-paneer" for f in results)
    assert client.get("/api/food/search", params={"q": "dal"}, headers=headers).json()[0]["name"] == "ডাল"
    assert_error(client.get("/api/food/search", params={"q": ""}, headers=headers), 400, "invalid_request")


# ---------- Entries ----------
def add(client, headers, items, meal="lunch", date=TODAY):
    return client.post("/api/food/entries", json={"date": date, "meal": meal, "items": items}, headers=headers)


def test_add_entries_and_totals_match(client, new_user, clock):
    headers, _ = new_user()
    r = add(client, headers, [
        {"food_id": "roti", "quantity": 2, "unit": "piece"},
        {"food_id": "dal", "quantity": 1.5, "unit": "katori"},
    ])
    assert r.status_code == 201
    day = r.json()
    assert set(day) == DAY_KEYS
    add(client, headers, [{"food_id": "egg", "quantity": 2, "unit": "piece"}], meal="breakfast")
    day = client.get(f"/api/food/days/{TODAY}", headers=headers).json()
    assert [e["meal"] for e in day["entries"]] == ["breakfast", "lunch", "lunch"]
    assert set(day["entries"][0]) == ENTRY_KEYS
    for key in ("kcal", "protein", "carbs", "fat", "fibre"):
        expected = sum(e["nutrition"][key] for e in day["entries"])
        assert day["totals"][key] == pytest.approx(round(expected, 1) if key != "kcal" else expected)
    assert day["targets"] is None


def test_client_nutrition_is_ignored(client, new_user, clock):
    headers, _ = new_user()
    fake = {"kcal": 1, "protein": 999, "carbs": 0, "fat": 0, "fibre": 0}
    r = add(client, headers, [{"food_id": "roti", "quantity": 1, "unit": "piece", "nutrition": fake, "grams": 1}])
    entry = r.json()["entries"][0]
    assert entry["grams"] == 36.0
    assert entry["nutrition"]["kcal"] == round(202.31 * 0.36)
    assert entry["nutrition"]["protein"] != 999


def test_entry_validation(client, new_user, clock):
    headers, _ = new_user()
    assert_error(add(client, headers, [{"food_id": "pizza", "quantity": 1, "unit": "piece"}]), 400, "invalid_request")
    assert_error(add(client, headers, [{"food_id": "roti", "quantity": 1, "unit": "glass"}]), 400, "invalid_request")
    assert_error(add(client, headers, [{"food_id": "roti", "quantity": 0, "unit": "piece"}]), 400, "invalid_request")
    assert_error(add(client, headers, []), 400, "invalid_request")
    assert_error(add(client, headers, [{"food_id": "roti", "quantity": 1, "unit": "piece"}], meal="brunch"), 400, "invalid_request")
    assert_error(add(client, headers, [{"food_id": "roti", "quantity": 1, "unit": "piece"}], date="2026-12-29"), 400, "invalid_request")
    # Nothing was saved by the failed requests.
    assert client.get(f"/api/food/days/{TODAY}", headers=headers).json()["entries"] == []


def test_update_and_delete_entry(client, new_user, clock):
    headers, _ = new_user()
    entry = add(client, headers, [{"food_id": "rice", "quantity": 1, "unit": "katori"}]).json()["entries"][0]
    day = client.patch(f"/api/food/entries/{entry['id']}", json={"quantity": 100, "unit": "katori"}, headers=headers)
    assert_error(day, 400, "invalid_request")  # over 50
    day = client.patch(f"/api/food/entries/{entry['id']}", json={"quantity": 2, "unit": "katori"}, headers=headers).json()
    assert day["entries"][0]["grams"] == 300.0
    assert day["totals"]["kcal"] == day["entries"][0]["nutrition"]["kcal"]
    day = client.delete(f"/api/food/entries/{entry['id']}", headers=headers).json()
    assert day["entries"] == [] and day["totals"]["kcal"] == 0


def test_day_shows_targets(client, new_user, clock):
    headers, _ = new_user()
    client.patch("/api/me", json={"body": {"age": 30, "sex": "male", "height_cm": 180, "weight_kg": 80}}, headers=headers)
    assert client.get(f"/api/food/days/{TODAY}", headers=headers).json()["targets"]["kcal"] > 0
    assert_error(client.get("/api/food/days/not-a-date", headers=headers), 400, "invalid_request")


def test_users_cannot_touch_each_others_food(client, new_user, clock):
    headers_a, _ = new_user()
    headers_b, _ = new_user()
    entry = add(client, headers_a, [{"food_id": "roti", "quantity": 1, "unit": "piece"}]).json()["entries"][0]
    assert client.get(f"/api/food/days/{TODAY}", headers=headers_b).json()["entries"] == []
    assert_error(client.patch(f"/api/food/entries/{entry['id']}", json={"quantity": 2, "unit": "piece"},
                              headers=headers_b), 404, "not_found")
    assert_error(client.delete(f"/api/food/entries/{entry['id']}", headers=headers_b), 404, "not_found")
    assert len(client.get(f"/api/food/days/{TODAY}", headers=headers_a).json()["entries"]) == 1


def test_food_keyterms_reach_transcribe(client, new_user, fake_sarvam):
    from tests.fakes import make_wav

    headers, _ = new_user("bn")
    client.post("/api/transcribe", headers=headers, files={"audio": ("a", make_wav(1), "audio/webm")},
                data={"context": "food"})
    assert "ভাত" in fake_sarvam.last["transcribe"]["keyterms"]
    client.post("/api/transcribe", headers=headers, files={"audio": ("a", make_wav(1), "audio/webm")},
                data={"context": "coach"})
    assert fake_sarvam.last["transcribe"]["keyterms"] == []


def test_grams_allow_more_than_fifty(client, new_user, fake_sarvam, clock):
    headers, _ = new_user()
    fake_sarvam.chat_json_reply = {"items": [{"name": "rice", "quantity": 200, "unit": "gram"}]}
    item = client.post("/api/food/parse", json={"text": "200 gram rice"}, headers=headers).json()["items"][0]
    assert (item["quantity"], item["unit"], item["grams"]) == (200, "gram", 200)
    today = TODAY
    body = {"date": today, "meal": "lunch", "items": [{"food_id": "rice", "quantity": 200, "unit": "gram"}]}
    assert client.post("/api/food/entries", json=body, headers=headers).status_code == 201
    body["items"][0]["unit"] = "katori"
    assert_error(client.post("/api/food/entries", json=body, headers=headers), 400, "invalid_request")
