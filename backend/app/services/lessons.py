"""Lessons and exercise guides: reading published content.

Content lives in backend/content/{kind}/{slug}.json, with audio in {slug}.{lang}.mp3 beside it.
Reading never calls Sarvam. The pipeline that makes content is in services/pipeline.py.
"""

import json
import re
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.errors import ApiError, invalid_request, not_found
from app.models import LessonRead, User
from app.schemas import ContentCardOut

CONTENT_DIR = Path(__file__).resolve().parent.parent.parent / "content"
KINDS = ("lessons", "exercises")
LANGS = ("en", "hi", "bn")
SLUG = re.compile(r"[a-z0-9-]+")
WORDS_PER_MINUTE = 180


def check_slug(kind: str, slug: str) -> None:
    """Only [a-z0-9-]+ slugs and known kinds, so paths can't escape the content folder."""
    if kind not in KINDS:
        raise not_found("Unknown kind")
    if not SLUG.fullmatch(slug) or len(slug) > 80:
        raise invalid_request("Slug must match [a-z0-9-]+")


def item_path(kind: str, slug: str) -> Path:
    check_slug(kind, slug)
    return CONTENT_DIR / kind / f"{slug}.json"


def audio_path(kind: str, slug: str, lang: str) -> Path:
    check_slug(kind, slug)
    if lang not in LANGS:
        raise not_found("Unknown language")
    return CONTENT_DIR / kind / f"{slug}.{lang}.mp3"


def audio_url(kind: str, slug: str, lang: str) -> str:
    return f"/api/content/{kind}/{slug}/{lang}.mp3"


def load(kind: str, slug: str) -> dict | None:
    path = item_path(kind, slug)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def all_items(kind: str) -> list[dict]:
    folder = CONTENT_DIR / kind
    if not folder.exists():
        return []
    items = []
    for path in sorted(folder.glob("*.json")):
        if SLUG.fullmatch(path.stem):
            items.append(json.loads(path.read_text(encoding="utf-8")))
    return items


def published(kind: str) -> list[dict]:
    """Published items, oldest publish date first."""
    items = [i for i in all_items(kind) if i.get("status") == "published" and i.get("publish_date")]
    return sorted(items, key=lambda i: (i["publish_date"], i["slug"]))


def text_for(item: dict, lang: str) -> dict:
    """{title, summary, sections: [{heading, text}]} in the given language."""
    if lang != "en":
        local = (item.get("translations") or {}).get(lang)
        if local:
            return local
    english = item["english"]
    return {
        "title": english["title"],
        "summary": english["summary"],
        "sections": [
            {"heading": s["heading"], "text": " ".join(x["text"] for x in s["sentences"])}
            for s in english["sections"]
        ],
    }


def read_minutes(text: dict) -> int:
    words = len(" ".join([text["summary"], *[s["text"] for s in text["sections"]]]).split())
    return max(1, round(words / WORDS_PER_MINUTE))


def is_read(db: Session, user: User, kind: str, slug: str) -> bool:
    if kind != "lessons":
        return False
    return db.get(LessonRead, (user.id, slug)) is not None


def card(db: Session, user: User, item: dict) -> ContentCardOut:
    text = text_for(item, user.lang)
    return ContentCardOut(
        slug=item["slug"], title=text["title"], summary=text["summary"],
        read_minutes=read_minutes(text), read=is_read(db, user, item["kind"], item["slug"]),
    )


def today_item(kind: str, today: date) -> dict | None:
    """Lessons: the one dated today, else older ones in rotation. Guides rotate daily."""
    items = [i for i in published(kind) if date.fromisoformat(i["publish_date"]) <= today]
    if not items:
        return None
    if kind == "lessons":
        for i in items:
            if i["publish_date"] == today.isoformat():
                return i
    return items[today.toordinal() % len(items)]


def today_card(db: Session, user: User) -> ContentCardOut | None:
    item = today_item("lessons", config.today_ist())
    return card(db, user, item) if item else None


def nothing_published() -> ApiError:
    return ApiError(404, "nothing_published", "No lesson or exercise is published yet")


def mark_read(db: Session, user: User, slug: str) -> None:
    item = load("lessons", slug)
    if item is None or item.get("status") != "published":
        raise not_found("Lesson not found")
    if db.get(LessonRead, (user.id, slug)) is None:
        db.add(LessonRead(user_id=user.id, slug=slug, read_at=config.now_ist()))
        db.commit()
