"""Photos in posts: checking, privacy, limits and deletion."""

import base64

import pytest

from app.errors import ApiError
from app.services import community, photos
from tests.test_base import assert_error
from tests.test_community import ADMIN, C, add, join, post  # noqa: F401  (join is a fixture)


def seg(marker, body):
    return bytes([0xFF, marker]) + (len(body) + 2).to_bytes(2, "big") + body


def jpeg(width=40, height=30, hidden=b""):
    size = b"\x08" + height.to_bytes(2, "big") + width.to_bytes(2, "big") + b"\x01\x01\x11\x00"
    return (b"\xff\xd8" + seg(0xE0, b"JFIF\0") + hidden + seg(0xC0, size)
            + seg(0xDA, b"\x01\x01\x00\x00\x3f\x00") + b"ab\xff\x00c\xff\xd0d" + b"\xff\xd9")


def b64(raw):
    return base64.b64encode(raw).decode()


def test_hidden_data_is_removed_and_the_picture_is_kept():
    icc = seg(0xE2, b"ICC_PROFILE\0colours")
    raw = jpeg(hidden=seg(0xE1, b"Exif\0GPS 22.57 N") + seg(0xFE, b"a comment") + icc) + b"extra data"
    assert photos.clean(b64(raw)) == (jpeg(hidden=icc), 40, 30)


@pytest.mark.parametrize("bad", [b"", b"<svg onload=alert(1)>", b"\x89PNG\r\n", b"\xff\xd8", b"\xff\xd8\xff\xd9", jpeg()[:-2], jpeg()[:20],
                                 jpeg(0, 5), jpeg(5000, 5), b"\xff\xd8" + b"\xff" * 50, b"\xff\xd8\xff\xc0\x00\x02\xff\xd9",
                                 jpeg() + b"x" * photos.MAX_BYTES])
def test_anything_but_a_normal_jpeg_is_refused(bad):
    with pytest.raises(ApiError):
        photos.clean(b64(bad))
    with pytest.raises(ApiError):
        photos.clean("not base64!")


def test_photos_follow_the_post(client, join):  # noqa: F811
    a, b = join("asha"), join("bina")
    p = post(client, a, "", "friends", photos=[b64(jpeg()), b64(jpeg(50, 60))]).json()
    assert [(x["width"], x["height"]) for x in p["photos"]] == [(40, 30), (50, 60)]
    url = f"{C}/photos/{p['photos'][0]['id']}"
    assert_error(client.get(url), 401, "unauthorized")
    assert_error(client.get(url, headers=b), 404, "not_found")
    add(client, b, "asha")
    add(client, a, "bina")
    r = client.get(url, headers=b)
    assert (r.content, r.headers["content-type"]) == (jpeg(), "image/jpeg")
    assert r.headers["cache-control"].startswith("private")
    assert client.get(f"{C}/feed", headers=b).json()["posts"][0]["photos"] == p["photos"]
    client.post(f"{C}/posts/{p['id']}/report", headers=b)
    assert client.get("/api/admin/reports", headers=ADMIN).json()[0]["photos"] == p["photos"]
    admin_url = f"/api/admin/photos/{p['photos'][0]['id']}"
    assert client.get(admin_url, headers=ADMIN).content == jpeg()
    assert client.get(admin_url, headers=a).status_code in (401, 403)
    client.delete(f"{C}/posts/{p['id']}", headers=a)
    assert_error(client.get(url, headers=a), 404, "not_found")


def test_photo_limits(client, join, monkeypatch):  # noqa: F811
    a, one = join("asha"), b64(jpeg())
    assert_error(post(client, a, "", photos=[]), 400, "invalid_request")
    assert_error(post(client, a, "x", photos=[one] * 5), 400, "invalid_request")
    assert_error(post(client, a, "x", photos=["AAAA"]), 400, "invalid_request")
    assert_error(client.post(f"{C}/posts", json={"kind": "article", "title": "T", "text": "", "audience": "friends", "photos": [one]}, headers=a),
                 400, "invalid_request")
    monkeypatch.setattr(community, "PHOTOS_PER_DAY", 3)
    assert post(client, a, "x", photos=[one] * 2).status_code == 201
    assert_error(post(client, a, "x", photos=[one] * 2), 429, "too_many")
    assert post(client, a, "x", photos=[one]).status_code == 201
    monkeypatch.setattr(community, "PHOTOS_PER_DAY", 99)
    monkeypatch.setattr(community, "PHOTO_SPACE", 10)
    assert_error(post(client, a, "x", photos=[one]), 507, "photos_full")
    assert post(client, a, "words still work").status_code == 201


def test_delete_my_data_removes_photos(client, join):  # noqa: F811
    from sqlalchemy import func, select

    from app.db import SessionLocal
    from app.models import PostPhoto

    a = join("asha")
    post(client, a, "x", photos=[b64(jpeg())])
    client.delete("/api/me", headers=a)
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(PostPhoto)) == 0
