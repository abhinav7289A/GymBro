"""Community: profiles, friend requests, posts, likes, comments and reports. Rules are in services/community.py."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response

from app.auth import DB, CurrentUser
from app.models import Post, Profile
from app.schemas import (
    HANDLE_PATTERN, HandleOut,
    CommentIn, CommentOut, CommunityMeOut, FeedOut, PersonOut, PersonPageOut, PostIn, PostOut, ProfileIn, RequestsOut,
    ShowIn,
)
from app.services import community

router = APIRouter(prefix="/api/community", tags=["community"])


def current_viewer(user: CurrentUser, db: DB) -> community.Viewer:
    return community.viewer(db, user)


Me = Annotated[community.Viewer, Depends(current_viewer)]
Before = Annotated[str | None, Query(max_length=100)]


def photo_response(data: bytes) -> Response:
    """Only this browser may keep a copy, and only for the same person."""
    return Response(content=data, media_type="image/jpeg", headers={
        "Cache-Control": "private, max-age=3600", "Vary": "Authorization, X-Admin-Token", "X-Content-Type-Options": "nosniff"})


def _me(user, db) -> CommunityMeOut:
    p = db.get(Profile, user.id)
    return CommunityMeOut(profile=community.Viewer(db, user).person(p) if p else None, show=community.shown(db, user.id))


@router.get("/me", response_model=CommunityMeOut)
def get_profile(user: CurrentUser, db: DB) -> CommunityMeOut:
    return _me(user, db)


@router.put("/me", response_model=CommunityMeOut)
def put_profile(payload: ProfileIn, user: CurrentUser, db: DB) -> CommunityMeOut:
    community.save_profile(db, user, payload)
    return _me(user, db)


@router.get("/handle", response_model=HandleOut)
def check_handle(user: CurrentUser, db: DB, q: Annotated[str, Query(pattern=HANDLE_PATTERN)]) -> HandleOut:
    return community.check_handle(db, user, q)


@router.put("/me/show", response_model=CommunityMeOut)
def put_shown(payload: ShowIn, user: CurrentUser, db: DB) -> CommunityMeOut:
    community.set_shown(db, user, payload.fields)
    return _me(user, db)


@router.get("/requests", response_model=RequestsOut)
def get_requests(me: Me, db: DB) -> RequestsOut:
    return community.requests(db, me)


@router.get("/feed", response_model=FeedOut)
def get_feed(me: Me, db: DB, scope: Literal["friends", "discover"] = "friends", before: Before = None) -> FeedOut:
    if scope == "discover":
        return community.feed(db, me, before)
    return community.feed(db, me, before, Post.user_id.in_(me.friends | {me.id}))


@router.get("/people", response_model=list[PersonOut])
def get_people(me: Me, db: DB, q: Annotated[str, Query(max_length=50)] = "") -> list[PersonOut]:
    return community.people(db, me, q)


@router.get("/people/{handle}", response_model=PersonPageOut)
def get_person(handle: str, me: Me, db: DB) -> PersonPageOut:
    return community.person_page(db, me, community.find_person(db, me, handle, even_blocked=True))


@router.get("/people/{handle}/posts", response_model=FeedOut)
def get_person_posts(handle: str, me: Me, db: DB, before: Before = None) -> FeedOut:
    return community.feed(db, me, before, Post.user_id == community.find_person(db, me, handle, even_blocked=True).user_id)


def _change(handle: str, user, db, change, on: bool) -> PersonPageOut:
    me = community.viewer(db, user)
    p = community.find_person(db, me, handle, even_blocked=change is community.block)
    change(db, me, p, on)
    return community.person_page(db, community.viewer(db, user), p)


@router.put("/people/{handle}/friend", response_model=PersonPageOut)
def add_friend(handle: str, user: CurrentUser, db: DB) -> PersonPageOut:
    return _change(handle, user, db, community.friend, True)


@router.delete("/people/{handle}/friend", response_model=PersonPageOut)
def remove_friend(handle: str, user: CurrentUser, db: DB) -> PersonPageOut:
    return _change(handle, user, db, community.friend, False)


@router.put("/people/{handle}/block", response_model=PersonPageOut)
def block(handle: str, user: CurrentUser, db: DB) -> PersonPageOut:
    return _change(handle, user, db, community.block, True)


@router.delete("/people/{handle}/block", response_model=PersonPageOut)
def unblock(handle: str, user: CurrentUser, db: DB) -> PersonPageOut:
    return _change(handle, user, db, community.block, False)


@router.post("/posts", status_code=201, response_model=PostOut)
def create_post(payload: PostIn, me: Me, db: DB) -> PostOut:
    return community.posts_out(db, me, [community.create_post(db, me, payload)])[0]


@router.get("/photos/{photo_id}", response_class=Response)
def get_photo(photo_id: str, me: Me, db: DB) -> Response:
    return photo_response(community.photo(db, me, photo_id))


@router.get("/posts/{post_id}", response_model=PostOut)
def get_post(post_id: str, me: Me, db: DB) -> PostOut:
    return community.posts_out(db, me, [community.load_post(db, me, post_id)])[0]


@router.delete("/posts/{post_id}", status_code=204)
def delete_post(post_id: str, me: Me, db: DB) -> Response:
    community.delete_post(db, me, post_id)
    return Response(status_code=204)


@router.put("/posts/{post_id}/like", response_model=PostOut)
def like(post_id: str, me: Me, db: DB) -> PostOut:
    return community.like(db, me, post_id, True)


@router.delete("/posts/{post_id}/like", response_model=PostOut)
def unlike(post_id: str, me: Me, db: DB) -> PostOut:
    return community.like(db, me, post_id, False)


@router.get("/posts/{post_id}/comments", response_model=list[CommentOut])
def get_comments(post_id: str, me: Me, db: DB) -> list[CommentOut]:
    return community.comments(db, me, post_id)


@router.post("/posts/{post_id}/comments", status_code=201, response_model=list[CommentOut])
def add_comment(post_id: str, payload: CommentIn, me: Me, db: DB) -> list[CommentOut]:
    return community.add_comment(db, me, post_id, payload.text)


@router.delete("/comments/{comment_id}", status_code=204)
def delete_comment(comment_id: str, me: Me, db: DB) -> Response:
    community.delete_comment(db, me, comment_id)
    return Response(status_code=204)


@router.post("/{kind}s/{target_id}/report", status_code=204)
def report(kind: Literal["post", "comment"], target_id: str, me: Me, db: DB) -> Response:
    community.report(db, me, kind, target_id)
    return Response(status_code=204)
