"""Lessons and exercise guides for users. Reading never calls Sarvam."""

from typing import Annotated

from fastapi import APIRouter, Header, Response

from app import config
from app.auth import DB, CurrentUser
from app.errors import error_response, not_found
from app.routes.voice import INVALID_RANGE, parse_range
from app.schemas import ContentCardOut, ContentOut, Kind, SectionText, SourceOut
from app.services import lessons

router = APIRouter(prefix="/api/content", tags=["content"])


def content_out(db: DB, user, item: dict) -> ContentOut:
    text = lessons.text_for(item, user.lang)
    cited = {p for sec in item["english"]["sections"] for s in sec["sentences"] for p in s["pmids"]}
    sources = [
        SourceOut(pmid=s["pmid"], title=s["title"], journal=s["journal"], year=s["year"], url=s["url"])
        for s in item.get("studies") or [] if s["pmid"] in cited
    ]
    return ContentOut(
        kind=item["kind"], slug=item["slug"], lang=user.lang,
        title=text["title"], summary=text["summary"],
        sections=[SectionText(heading=s["heading"], text=s["text"]) for s in text["sections"]],
        audio_url=lessons.audio_url(item["kind"], item["slug"], user.lang),
        read_minutes=lessons.read_minutes(text), sources=sources, video=item.get("video"),
        read=lessons.is_read(db, user, item["kind"], item["slug"]),
    )


def published_or_404(kind: str, slug: str) -> dict:
    lessons.check_slug(kind, slug)
    item = lessons.load(kind, slug)
    if item is None or item.get("status") != "published":
        raise not_found("Not published")
    return item


@router.get("/{kind}/today", response_model=ContentOut)
def today(kind: Kind, user: CurrentUser, db: DB) -> ContentOut:
    item = lessons.today_item(kind, config.today_ist())
    if item is None:
        raise lessons.nothing_published()
    return content_out(db, user, item)


@router.get("/{kind}", response_model=list[ContentCardOut])
def list_content(kind: Kind, user: CurrentUser, db: DB) -> list[ContentCardOut]:
    today_iso = config.today_ist().isoformat()
    items = [i for i in lessons.published(kind) if i["publish_date"] <= today_iso]
    return [lessons.card(db, user, i) for i in reversed(items)]  # newest first


@router.get("/{kind}/{slug}", response_model=ContentOut)
def get_content(kind: Kind, slug: str, user: CurrentUser, db: DB) -> ContentOut:
    return content_out(db, user, published_or_404(kind, slug))


@router.post("/lessons/{slug}/read", status_code=204)
def mark_read(slug: str, user: CurrentUser, db: DB) -> Response:
    lessons.check_slug("lessons", slug)
    lessons.mark_read(db, user, slug)
    return Response(status_code=204)


@router.api_route("/{kind}/{slug}/{lang}.mp3", methods=["GET", "HEAD"], response_class=Response)
def content_audio(
    kind: Kind, slug: str, lang: str, range_header: Annotated[str | None, Header(alias="range")] = None
) -> Response:
    """No auth, like speech: <audio> can't send a header. Only published items are served."""
    published_or_404(kind, slug)
    path = lessons.audio_path(kind, slug, lang)
    if not path.exists():
        raise not_found("No audio")
    data = path.read_bytes()
    total = len(data)
    headers = {"Accept-Ranges": "bytes", "Cache-Control": "public, max-age=86400"}
    byte_range = parse_range(range_header, total)
    if byte_range is None:
        return Response(content=data, media_type="audio/mpeg", headers=headers)
    if byte_range == INVALID_RANGE:
        return error_response(416, "invalid_request", "Range not satisfiable",
                              headers={**headers, "Content-Range": f"bytes */{total}"})
    start, end = byte_range
    headers["Content-Range"] = f"bytes {start}-{end}/{total}"
    return Response(content=data[start : end + 1], status_code=206, media_type="audio/mpeg", headers=headers)
