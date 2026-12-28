"""Accounts: email and password, Google, signing out and deletion."""

import httpx
import pytest

from app.config import settings
from app.services import accounts
from tests.test_base import assert_error

A = "/api/account"
ASHA = {"email": "asha@example.com", "password": "correct horse"}


def bearer(r):
    assert r.status_code in (200, 201), r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def sign_up(client, **changes):
    return client.post(f"{A}/signup", json={**ASHA, "lang": "en", **changes})


@pytest.fixture
def google(monkeypatch):
    """Google's answer. Change `claims` or `status` to try others."""
    class Google:
        status = 200
        claims = {"aud": "our-app", "iss": "https://accounts.google.com", "sub": "g1", "email": "Bina@Example.com",
                  "email_verified": "true", "name": "Bina"}
        down = False

    def post(url, data, timeout):
        assert url == accounts.GOOGLE_URL and data == {"id_token": "cred"}
        if Google.down:
            raise httpx.ConnectError("down")
        return httpx.Response(Google.status, json=Google.claims)

    monkeypatch.setattr(accounts.httpx, "post", post)
    monkeypatch.setattr(settings, "google_client_id", "our-app")
    return Google


def by_google(client):
    return client.post(f"{A}/google", json={"credential": "cred", "lang": "bn"})


def test_sign_in_on_a_second_device_and_sign_out(client):
    first = bearer(sign_up(client))
    second = bearer(client.post(f"{A}/signin", json={**ASHA, "email": " ASHA@example.com"}))
    assert client.get("/api/me", headers=first).json() == client.get("/api/me", headers=second).json()
    assert client.post(f"{A}/signout", headers=second).status_code == 204
    assert_error(client.get("/api/me", headers=second), 401, "unauthorized")
    assert client.get("/api/me", headers=first).status_code == 200


def test_wrong_details_look_the_same(client):
    sign_up(client)
    a = client.post(f"{A}/signin", json={**ASHA, "password": "wrong"})
    b = client.post(f"{A}/signin", json={**ASHA, "email": "nobody@example.com"})
    assert_error(a, 401, "wrong_login")
    assert a.json() == b.json()


def test_sign_up_checks(client):
    sign_up(client)
    assert_error(sign_up(client, email="ASHA@example.com"), 409, "email_taken")
    for bad in ({"email": "nope"}, {"email": "a b@example.com"}, {"password": "short"}, {"password": "x" * 129}):
        assert_error(sign_up(client, **{"email": "new@example.com", **bad}), 400, "invalid_request")


def test_sign_in_tries_are_limited_per_email(client):
    sign_up(client)
    for _ in range(10):
        assert_error(client.post(f"{A}/signin", json={**ASHA, "password": "guess"}), 401, "wrong_login")
    assert_error(client.post(f"{A}/signin", json=ASHA), 429, "too_many_tries")
    assert_error(client.post(f"{A}/signin", json={**ASHA, "email": "b@example.com"}), 401, "wrong_login")


def test_google_makes_one_account_then_signs_in(client, google):
    assert client.get(f"{A}/options").json() == {"google_client_id": "our-app"}
    first = by_google(client).json()["user"]
    assert (first["name"], first["email"], first["lang"], first["onboarded"]) == ("Bina", "bina@example.com", "bn", False)
    google.claims = {**google.claims, "email": "moved@example.com"}  # the Google ID counts, not the address
    assert by_google(client).json()["user"]["id"] == first["id"]
    assert_error(client.post(f"{A}/signin", json={"email": "bina@example.com", "password": ""}), 401, "wrong_login")


def test_google_and_a_password_never_share_an_account(client, google):
    sign_up(client, email="bina@example.com")
    assert_error(by_google(client), 409, "email_taken")


@pytest.mark.parametrize("change", [
    {"aud": "another-app"}, {"iss": "https://evil.example"}, {"email_verified": "false"}, {"sub": ""}, {"email": None}])
def test_google_tokens_not_meant_for_us_are_refused(client, google, change):
    google.claims = {**google.claims, **change}
    assert_error(by_google(client), 401, "google_failed")


def test_google_refusals_and_outages(client, google, monkeypatch):
    google.status = 400
    assert_error(by_google(client), 401, "google_failed")
    google.down = True
    r = by_google(client)
    assert_error(r, 503, "google_failed")
    assert r.json()["error"]["retryable"]
    monkeypatch.setattr(settings, "google_client_id", "")
    assert client.get(f"{A}/options").json() == {"google_client_id": None}
    assert_error(by_google(client), 401, "google_failed")


def test_deleting_everything_frees_the_email_and_signs_out_everywhere(client):
    first, second = bearer(sign_up(client)), bearer(client.post(f"{A}/signin", json=ASHA))
    assert client.delete("/api/me", headers=first).status_code == 204
    assert_error(client.get("/api/me", headers=second), 401, "unauthorized")
    assert_error(client.post(f"{A}/signin", json=ASHA), 401, "wrong_login")
    assert sign_up(client).status_code == 201


def test_limits_follow_the_visitor_behind_vercel(client, monkeypatch):
    demo = {"lang": "en", "demo": True}

    def visit(ip):
        return client.post("/api/session", json=demo, headers={"X-Vercel-Forwarded-For": ip}).status_code

    monkeypatch.setattr(settings, "trust_proxy", True)
    assert [visit("1.1.1.1") for _ in range(21)][-2:] == [201, 429]
    assert visit("2.2.2.2") == 201
    monkeypatch.setattr(settings, "trust_proxy", False)  # without Vercel in front, the header means nothing
    assert [visit(f"3.3.3.{n}") for n in range(21)][-1] == 429


def test_faked_addresses_cannot_guess_one_password_forever(client, monkeypatch):
    sign_up(client)
    monkeypatch.setattr(settings, "trust_proxy", True)
    codes = [client.post(f"{A}/signin", json={**ASHA, "password": "guess"}, headers={"X-Real-IP": str(n)}).status_code
             for n in range(31)]
    assert codes == [401] * 30 + [429]


def test_a_client_secret_pasted_as_the_id_is_never_sent_out():
    from app.config import google_client_id

    assert google_client_id(" 123-abc.apps.googleusercontent.com ") == "123-abc.apps.googleusercontent.com"
    assert google_client_id("GOCSPX-not-a-real-secret") == google_client_id("") == ""
