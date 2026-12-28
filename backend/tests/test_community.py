"""Community: who can see what, likes, comments, blocking, reports and deletion."""

import pytest

from tests.test_base import assert_error

C = "/api/community"
ADMIN = {"X-Admin-Token": "test-admin-token"}


@pytest.fixture
def join(client, new_user):
    def _join(handle):
        headers, _ = new_user()
        r = client.put(f"{C}/me", json={"handle": handle, "name": handle.title(), "bio": ""}, headers=headers)
        assert r.status_code == 200, r.text
        return headers
    return _join


def post(client, h, text="Hello", audience="everyone", **more):
    return client.post(f"{C}/posts", json={"kind": "progress", "text": text, "audience": audience, **more}, headers=h)


def texts(client, h, scope="discover"):
    return [p["text"] for p in client.get(f"{C}/feed?scope={scope}", headers=h).json()["posts"]]


def add(client, h, handle):
    r = client.put(f"{C}/people/{handle}/friend", headers=h)
    assert r.status_code == 200, r.text
    return r.json()["relation"]


def test_a_username_comes_first_and_handles_are_unique(client, new_user, join):
    h, _ = new_user()
    assert client.get(f"{C}/me", headers=h).json() == {"profile": None, "show": []}
    assert_error(client.get(f"{C}/feed", headers=h), 409, "wrong_state")
    join("asha")
    body = {"handle": "asha", "name": "Other", "bio": ""}
    assert_error(client.put(f"{C}/me", json=body, headers=h), 409, "handle_taken")
    assert_error(client.put(f"{C}/me", json={**body, "handle": "No Spaces"}, headers=h), 400, "invalid_request")
    assert_error(client.get(f"{C}/feed"), 401, "unauthorized")


def test_friends_posts_need_an_accepted_request(client, join):
    a, b = join("asha"), join("bina")
    pid = post(client, a, "for friends", "friends").json()["id"]
    assert texts(client, b) == []
    assert add(client, b, "asha") == "requested"
    assert texts(client, b) == []
    for r in (client.get(f"{C}/posts/{pid}", headers=b), client.put(f"{C}/posts/{pid}/like", headers=b),
              client.get(f"{C}/posts/{pid}/comments", headers=b),
              client.post(f"{C}/posts/{pid}/comments", json={"text": "x"}, headers=b), client.post(f"{C}/posts/{pid}/report", headers=b)):
        assert_error(r, 404, "not_found")
    assert add(client, a, "bina") == "friends"
    assert texts(client, b) == ["for friends"]


def handles(people):
    return [p["handle"] for p in people]


def test_requests_by_username(client, join):
    a, b = join("asha"), join("bina")
    post(client, a, "from asha")
    post(client, b, "from bina")
    assert client.get(f"{C}/people", headers=b).json() == []  # strangers are never suggested
    assert handles(client.get(f"{C}/people?q=@ASH", headers=b).json()) == ["asha"]
    assert client.get(f"{C}/people?q=sha", headers=b).json() == []
    assert client.get(f"{C}/people?q=%25", headers=b).json() == []
    add(client, b, "asha")
    assert add(client, b, "asha") == "requested"  # a second tap changes nothing
    assert texts(client, b, "friends") == ["from bina"]
    assert handles(client.get(f"{C}/requests", headers=b).json()["sent"]) == ["asha"]
    got = client.get(f"{C}/requests", headers=a).json()
    assert (handles(got["received"]), got["received"][0]["relation"], got["sent"]) == (["bina"], "asks_you", [])
    assert client.delete(f"{C}/people/bina/friend", headers=a).json()["relation"] == "none"  # declined
    assert client.get(f"{C}/requests", headers=b).json() == {"received": [], "sent": []}
    add(client, b, "asha")
    assert add(client, a, "bina") == "friends"
    assert texts(client, b, "friends") == ["from bina", "from asha"]
    assert handles(client.get(f"{C}/people", headers=b).json()) == ["asha"]
    assert client.get(f"{C}/people/asha", headers=b).json()["friends"] == 1
    assert client.delete(f"{C}/people/asha/friend", headers=b).json()["relation"] == "none"
    assert client.get(f"{C}/people/bina", headers=a).json()["relation"] == "none"
    assert_error(client.put(f"{C}/people/bina/friend", headers=b), 400, "invalid_request")


def test_body_details_stay_private_unless_shown_to_friends(client, join):
    a, b = join("asha"), join("bina")
    body = {"age": 30, "sex": "female", "height_cm": 160, "weight_kg": 60}
    client.patch("/api/me", json={"body": body, "goal": "stay_fit"}, headers=a)

    def seen(h):
        return client.get(f"{C}/people/asha", headers=h).json()["details"]

    hidden = dict.fromkeys(("age", "height_cm", "weight_kg", "goal", "diet"))
    assert seen(a) == hidden and seen(b) is None
    shown = client.put(f"{C}/me/show", json={"fields": ["height", "goal", "height", "diet"]}, headers=a).json()["show"]
    assert shown == ["diet", "goal", "height"]
    assert seen(b) is None
    add(client, b, "asha")
    assert seen(b) is None  # a request isn't enough
    add(client, a, "bina")
    assert seen(b) == {**hidden, "height_cm": 160, "goal": "stay_fit"}
    client.put(f"{C}/me/show", json={"fields": []}, headers=a)
    assert seen(b) == hidden
    assert_error(client.put(f"{C}/me/show", json={"fields": ["email"]}, headers=a), 400, "invalid_request")


def test_likes_and_comments(client, join):
    a, b, c = join("asha"), join("bina"), join("chitra")
    pid = post(client, a).json()["id"]
    client.put(f"{C}/posts/{pid}/like", headers=b)
    liked = client.put(f"{C}/posts/{pid}/like", headers=b).json()
    assert (liked["likes"], liked["liked"]) == (1, True)
    assert client.delete(f"{C}/posts/{pid}/like", headers=b).json()["likes"] == 0
    cid = client.post(f"{C}/posts/{pid}/comments", json={"text": " Nice! "}, headers=b).json()[0]["id"]
    seen = {h: client.get(f"{C}/posts/{pid}/comments", headers=x).json()[0] for h, x in (("a", a), ("b", b), ("c", c))}
    assert seen["a"]["text"] == "Nice!"
    assert [seen[k]["can_delete"] for k in "abc"] == [True, True, False]
    assert_error(client.delete(f"{C}/comments/{cid}", headers=c), 404, "not_found")
    assert client.delete(f"{C}/comments/{cid}", headers=a).status_code == 204
    assert_error(client.delete(f"{C}/posts/{pid}", headers=b), 404, "not_found")
    assert client.delete(f"{C}/posts/{pid}", headers=a).status_code == 204
    assert texts(client, b) == []


def test_articles_limits_and_paging(client, join, monkeypatch):
    from app.services import community
    a = join("asha")
    assert_error(post(client, a, kind="article"), 400, "invalid_request")  # needs a title
    assert_error(post(client, a, "x" * 1001), 400, "invalid_request")
    assert post(client, a, "x" * 5000, kind="article", title="My journey").json()["title"] == "My journey"
    monkeypatch.setattr(community, "PAGE", 2)
    for n in range(4):
        post(client, a, str(n))
    seen, cursor = [], None
    while True:
        r = client.get(f"{C}/feed", params={"before": cursor} if cursor else {}, headers=a).json()
        seen += [p["text"][:1] for p in r["posts"]]
        cursor = r["next"]
        if not cursor:
            break
    assert seen == ["3", "2", "1", "0", "x"]
    assert_error(client.get(f"{C}/feed?before=junk", headers=a), 400, "invalid_request")
    monkeypatch.setattr(community, "POSTS_PER_DAY", 5)
    assert_error(post(client, a), 429, "too_many")


def test_blocking_works_both_ways(client, join):
    a, b = join("asha"), join("bina")
    add(client, a, "bina"), add(client, b, "asha")
    pid = post(client, a, "hello").json()["id"]
    client.post(f"{C}/posts/{pid}/comments", json={"text": "hi"}, headers=b)
    assert client.put(f"{C}/people/bina/block", headers=a).json()["blocked"]
    assert texts(client, b) == [] and client.get(f"{C}/people?q=asha", headers=b).json() == []
    assert_error(client.get(f"{C}/people/asha", headers=b), 404, "not_found")
    assert_error(client.put(f"{C}/people/asha/friend", headers=b), 404, "not_found")
    assert client.get(f"{C}/posts/{pid}/comments", headers=a).json() == []
    page = client.delete(f"{C}/people/bina/block", headers=a).json()
    assert (page["blocked"], page["relation"]) == (False, "none")


def test_three_reports_hide_a_post_until_an_admin_decides(client, join):
    a, *others = [join(h) for h in ("asha", "bina", "chitra", "deepa")]
    pid = post(client, a, "bad").json()["id"]
    for h in (others[0], others[0], others[1]):
        assert client.post(f"{C}/posts/{pid}/report", headers=h).status_code == 204
    assert texts(client, others[0]) == ["bad"]
    client.post(f"{C}/posts/{pid}/report", headers=others[2])
    assert texts(client, others[0]) == []
    assert client.get(f"{C}/posts/{pid}", headers=a).json()["hidden"]
    assert_error(client.get("/api/admin/reports"), 401, "unauthorized")
    row = client.get("/api/admin/reports", headers=ADMIN).json()[0]
    assert (row["author"], row["reports"], row["hidden"]) == ("asha", 3, True)
    assert client.post(f"/api/admin/reports/post/{pid}/keep", headers=ADMIN).status_code == 204
    assert texts(client, others[0]) == ["bad"]
    client.post(f"/api/admin/reports/post/{pid}/remove", headers=ADMIN)
    assert texts(client, a) == []


def test_demo_users_and_real_users_never_meet(client, join, new_user):
    real = join("asha")
    post(client, real, "real person")
    demo, _ = new_user(demo=True)
    new_user(demo=True)
    seen = texts(client, demo, "friends")
    assert handles(client.get(f"{C}/people", headers=demo).json()) == ["kabir_runs", "riya_lifts"]
    assert handles(client.get(f"{C}/requests", headers=demo).json()["received"]) == ["mitali_moves"]
    assert len(seen) == 3 and "real person" not in texts(client, demo)
    assert_error(client.get(f"{C}/people/asha", headers=demo), 404, "not_found")
    assert texts(client, real) == ["real person"]


def test_sharing_a_workout(client, new_user, join):
    demo, _ = new_user(demo=True)
    today = client.get("/api/home", headers=demo).json()["date"]
    from datetime import date, timedelta
    start = (date.fromisoformat(today) - timedelta(days=6)).isoformat()
    done = next(w for w in client.get(f"/api/workouts?from={start}&to={today}", headers=demo).json() if w["status"] == "completed")
    shared = post(client, demo, workout_id=done["id"]).json()["workout"]
    assert shared["title"] == done["title"] and shared["sets"] > 0
    assert_error(post(client, join("asha"), workout_id=done["id"]), 404, "not_found")


def test_delete_my_data_removes_everything(client, join):
    a, b = join("asha"), join("bina")
    add(client, a, "bina"), add(client, b, "asha")
    pid = post(client, b).json()["id"]
    post(client, a)
    client.post(f"{C}/posts/{pid}/comments", json={"text": "hi"}, headers=a)
    client.put(f"{C}/posts/{pid}/like", headers=a)
    assert client.delete("/api/me", headers=a).status_code == 204
    left = client.get(f"{C}/posts/{pid}", headers=b).json()
    assert (left["likes"], left["comments"]) == (0, 0)
    assert client.get(f"{C}/people/bina", headers=b).json()["friends"] == 0
    assert len(texts(client, b)) == 1


def test_sample_usernames_are_kept_for_the_demo(client, new_user):
    h, _ = new_user()
    body = {"handle": "riya_lifts", "name": "Asha", "bio": ""}
    assert_error(client.put(f"{C}/me", json=body, headers=h), 409, "handle_taken")


def test_a_demo_survives_losing_the_race_to_add_sample_people(client, new_user, monkeypatch):
    from sqlalchemy.exc import IntegrityError
    from sqlalchemy.orm import Session
    commit, failed = Session.commit, []

    def lose_once(self):
        if not failed:
            failed.append(1)
            raise IntegrityError("insert", {}, Exception("another demo was first"))
        commit(self)

    monkeypatch.setattr(Session, "commit", lose_once)
    demo, _ = new_user(demo=True)
    assert failed and client.get("/api/me", headers=demo).status_code == 200


def test_checking_a_username_while_typing(client, join, new_user):
    a = join("asha")
    h, _ = new_user()  # no username yet

    def check(name, who=h):
        return client.get(f"{C}/handle", params={"q": name}, headers=who)

    free = {"available": True, "suggestions": []}
    assert check("bina").json() == free
    assert check("asha", a).json() == free  # your own
    assert not check("riya_lifts").json()["available"]
    join("asha_fit")
    taken = check("asha").json()
    assert not taken["available"] and len(taken["suggestions"]) == 3 and "asha_fit" not in taken["suggestions"]
    assert all(check(s).json() == free for s in taken["suggestions"])
    join("x" * 20)
    for name in check("x" * 20).json()["suggestions"]:
        join(name)  # long names still give valid suggestions
    assert_error(check("No Spaces"), 400, "invalid_request")
    assert_error(client.get(f"{C}/handle?q=asha"), 401, "unauthorized")


def test_only_one_of_many_saving_the_same_username_at_once_gets_it(tmp_path):
    """Real threads and a real file: the unique index decides, not the check."""
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from sqlalchemy.orm import Session

    from app.db import Base, make_engine
    from app.errors import ApiError
    from app.models import Profile, User
    from app.schemas import ProfileIn
    from app.services import community

    engine = make_engine(f"sqlite:///{(tmp_path / 'race.db').as_posix()}")
    Base.metadata.create_all(engine)
    people = 8
    with Session(engine) as db:
        db.add_all(User(id=str(n), token_hash=str(n), lang="en", gym_days=[], targets_custom=False, is_demo=False,
                        created_at=community.config.now_ist()) for n in range(people))
        db.commit()
    together = threading.Barrier(people)

    def save(n):
        with Session(engine) as db:
            user = db.get(User, str(n))
            assert community.check_handle(db, user, "rahul").available  # everyone is told it's free
            db.rollback()
            together.wait(10)
            try:
                community.save_profile(db, db.get(User, str(n)), ProfileIn(handle="rahul", name="Rahul"))
                return "saved"
            except ApiError as e:
                return e.code

    with ThreadPoolExecutor(people) as pool:
        results = sorted(pool.map(save, range(people)))
    with Session(engine) as db:
        assert db.query(Profile).count() == 1
    engine.dispose()
    assert results == ["handle_taken"] * (people - 1) + ["saved"]
