"""The community: profiles, friend requests, posts, likes, comments, blocking and reports.

Who can see a post: its author, everyone (audience "everyone"), or friends: one person sends a
request by username and the other accepts. A block hides both people from each other. Demo users and real users live in
separate communities, so sample people never mix with real ones.
"""

import random
import uuid
from collections import Counter
from datetime import datetime, timedelta

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import config
from app.errors import ApiError, invalid_request, not_found, wrong_state_error
from app.models import (
    Block, Comment, Flag, Follow, Post, PostLike, PostPhoto, Profile, ShownDetail, User, Workout, WorkoutExercise, WorkoutSet,
)
from app.schemas import (
    CommentOut, DetailsOut, FeedOut, FlaggedOut, HandleOut, PersonOut, PersonPageOut, PhotoOut, PostIn, PostOut, PostWorkoutOut, ProfileIn, RequestsOut,
)
from app.services import photos, planner

PAGE = 20
POSTS_PER_DAY = 20
COMMENTS_PER_DAY = 100
PHOTOS_PER_DAY = 20
PHOTO_SPACE = 300_000_000  # bytes for everyone together: the free database holds 500 MB in all
HIDE_AT = 3  # reports from different people hide something until an admin has looked
PROGRESS_CHARS = 1000


# ---------- Who sees whom ----------
class Viewer:
    """The signed-in person and everyone they're connected to, loaded once per request."""

    def __init__(self, db: Session, user: User) -> None:
        self.id, self.lang, self.is_demo = user.id, user.lang, user.is_demo
        asked = set(db.scalars(select(Follow.followed_id).where(Follow.follower_id == user.id)))
        asked_by = set(db.scalars(select(Follow.follower_id).where(Follow.followed_id == user.id)))
        self.friends = asked & asked_by
        self.sent, self.received = asked - self.friends, asked_by - self.friends
        self.blocked = set(db.scalars(select(Block.blocked_id).where(Block.blocker_id == user.id)))
        self.no_contact = self.blocked | set(db.scalars(select(Block.blocker_id).where(Block.blocked_id == user.id)))

    def relation(self, user_id: str) -> str:
        if user_id == self.id:
            return "me"
        if user_id in self.friends:
            return "friends"
        if user_id in self.sent:
            return "requested"
        return "asks_you" if user_id in self.received else "none"

    def person(self, p: Profile) -> PersonOut:
        return PersonOut(handle=p.handle, name=p.name, bio=p.bio, relation=self.relation(p.user_id))

    def may_see(self):
        """The SQL condition every post query uses."""
        return and_(
            Post.user_id.not_in(self.no_contact),
            Post.user_id.in_(select(Profile.user_id).where(Profile.is_demo == self.is_demo)),
            or_(Post.user_id == self.id,
                and_(Post.hidden.is_(False), or_(Post.audience == "everyone", Post.user_id.in_(self.friends)))),
        )


def viewer(db: Session, user: User) -> Viewer:
    """A username comes first: you can't look at others without being visible yourself."""
    if db.get(Profile, user.id) is None:
        raise wrong_state_error("Choose a username first")
    return Viewer(db, user)


# ---------- Profiles ----------
def _handle_taken() -> ApiError:
    return ApiError(409, "handle_taken", "That handle is taken")


def check_handle(db: Session, user: User, handle: str) -> HandleOut:
    """A hint while typing. Only the unique index, in save_profile, decides who gets a name."""
    base = handle[:14].rstrip("_") or "gymbro"
    ideas = [f"{base}_{word}" for word in ("fit", "lifts", "moves")]
    ideas += [f"{base}_{n}" for n in random.sample(range(10, 1000), 12)]
    taken = {s[1] for s in SAMPLES} | set(db.scalars(
        select(Profile.handle).where(Profile.handle.in_([handle, *ideas]), Profile.user_id != user.id)))
    if handle not in taken:
        return HandleOut(available=True, suggestions=[])
    return HandleOut(available=False, suggestions=[i for i in ideas if i not in taken][:3])


def save_profile(db: Session, user: User, data: ProfileIn) -> Profile:
    name = data.name.strip()
    if not name:
        raise invalid_request("name is empty")
    if data.handle in {s[1] for s in SAMPLES}:  # kept for the demo, even before the first one
        raise _handle_taken()
    p = db.get(Profile, user.id)
    if p is None:
        p = Profile(user_id=user.id, is_demo=user.is_demo, created_at=config.now_ist())
        db.add(p)
    p.handle, p.name, p.bio = data.handle, name, data.bio.strip()
    user.name = name
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _handle_taken() from None
    return p


def find_person(db: Session, v: Viewer, handle: str, even_blocked: bool = False) -> Profile:
    p = db.scalar(select(Profile).where(Profile.handle == handle, Profile.is_demo == v.is_demo))
    if p is None or (p.user_id in v.no_contact and not (even_blocked and p.user_id in v.blocked)):
        raise not_found("Person not found")
    return p


def set_shown(db: Session, user: User, fields: list[str]) -> None:
    db.execute(delete(ShownDetail).where(ShownDetail.user_id == user.id))
    db.add_all(ShownDetail(user_id=user.id, field=f) for f in sorted(set(fields)))
    db.commit()


def shown(db: Session, user_id: str) -> list[str]:
    return sorted(db.scalars(select(ShownDetail.field).where(ShownDetail.user_id == user_id)))


def _details(db: Session, v: Viewer, user_id: str) -> DetailsOut | None:
    """What this person chose to show, to friends only."""
    if user_id != v.id and user_id not in v.friends:
        return None
    user = db.get(User, user_id)
    if user is None:  # sample people have no account
        return DetailsOut()
    body = user.body or {}
    every = {"age": ("age", body.get("age")), "height": ("height_cm", body.get("height_cm")),
             "weight": ("weight_kg", body.get("weight_kg")), "goal": ("goal", user.goal), "diet": ("diet", user.diet)}
    return DetailsOut(**dict(every[f] for f in shown(db, user_id)))


def _persons(db: Session, v: Viewer, *where) -> list[PersonOut]:
    query = select(Profile).where(Profile.user_id.not_in(v.no_contact), Profile.is_demo == v.is_demo, *where)
    return [v.person(p) for p in db.scalars(query.order_by(Profile.handle))]


def people(db: Session, v: Viewer, q: str) -> list[PersonOut]:
    """Search by the start of a username; with no search words, your friends."""
    q = q.strip().lstrip("@").lower()
    if not q:
        return _persons(db, v, Profile.user_id.in_(v.friends))
    return _persons(db, v, Profile.user_id != v.id, Profile.handle.startswith(q, autoescape=True))[:PAGE]


def requests(db: Session, v: Viewer) -> RequestsOut:
    return RequestsOut(received=_persons(db, v, Profile.user_id.in_(v.received)), sent=_persons(db, v, Profile.user_id.in_(v.sent)))


def person_page(db: Session, v: Viewer, p: Profile) -> PersonPageOut:
    back = select(Follow.follower_id).where(Follow.followed_id == p.user_id)
    friends = db.scalar(select(func.count()).select_from(Follow).where(Follow.follower_id == p.user_id, Follow.followed_id.in_(back)))
    posts = db.scalar(select(func.count()).select_from(Post).where(Post.user_id == p.user_id, v.may_see()))
    return PersonPageOut(**v.person(p).model_dump(), friends=friends or 0, posts=posts or 0,
                         details=_details(db, v, p.user_id), blocked=p.user_id in v.blocked)


def _add(db: Session, row) -> None:
    """Insert a row that may already exist: a second tap changes nothing."""
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()


def _part(db: Session, v: Viewer, user_id: str) -> None:
    """Ends a friendship or a request, whoever sent it."""
    db.execute(delete(Follow).where(or_(
        and_(Follow.follower_id == v.id, Follow.followed_id == user_id),
        and_(Follow.follower_id == user_id, Follow.followed_id == v.id))))
    db.commit()


def friend(db: Session, v: Viewer, p: Profile, on: bool) -> None:
    """On: send a request, or accept theirs. Off: cancel, decline or remove."""
    if p.user_id == v.id:
        raise invalid_request("You can't add yourself")
    if not on:
        _part(db, v, p.user_id)
    elif p.user_id not in v.sent | v.friends:
        _add(db, Follow(follower_id=v.id, followed_id=p.user_id))


def block(db: Session, v: Viewer, p: Profile, on: bool) -> None:
    if p.user_id == v.id:
        raise invalid_request("You can't block yourself")
    if not on:
        db.execute(delete(Block).where(Block.blocker_id == v.id, Block.blocked_id == p.user_id))
        db.commit()
        return
    _part(db, v, p.user_id)
    if p.user_id not in v.blocked:
        _add(db, Block(blocker_id=v.id, blocked_id=p.user_id))


# ---------- Posts ----------
def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=config.IST)  # SQLite drops the offset


def photos_of(db: Session, post_ids: list[str]) -> dict[str, list[PhotoOut]]:
    """Ids and sizes only; each picture is fetched on its own."""
    out: dict[str, list[PhotoOut]] = {}
    for post_id, *photo in db.execute(select(PostPhoto.post_id, PostPhoto.id, PostPhoto.width, PostPhoto.height)
                                      .where(PostPhoto.post_id.in_(post_ids)).order_by(PostPhoto.position)):
        out.setdefault(post_id, []).append(PhotoOut(id=photo[0], width=photo[1], height=photo[2]))
    return out


def photo(db: Session, v: Viewer | None, photo_id: str) -> bytes:
    """Only for people who can see the post. No viewer means an admin."""
    p = db.get(PostPhoto, photo_id)
    if p is None:
        raise not_found("Photo not found")
    if v is not None:
        load_post(db, v, p.post_id)
    return p.data


def posts_out(db: Session, v: Viewer, posts: list[Post]) -> list[PostOut]:
    ids = [p.id for p in posts]
    authors = {a.user_id: a for a in db.scalars(select(Profile).where(Profile.user_id.in_({p.user_id for p in posts})))}
    likes = Counter(dict(db.execute(select(PostLike.post_id, func.count()).where(PostLike.post_id.in_(ids)).group_by(PostLike.post_id)).all()))
    liked = set(db.scalars(select(PostLike.post_id).where(PostLike.post_id.in_(ids), PostLike.user_id == v.id)))
    comments = Counter(dict(db.execute(select(Comment.post_id, func.count()).where(
        Comment.post_id.in_(ids), Comment.hidden.is_(False), Comment.user_id.not_in(v.no_contact)).group_by(Comment.post_id)).all()))
    pictures = photos_of(db, ids)
    return [PostOut(
        id=p.id, kind=p.kind, author=v.person(authors[p.user_id]), title=p.title, text=p.text,
        workout=PostWorkoutOut(title=planner.localized(planner.templates()[p.workout["title_key"]]["title"], v.lang),
                               date=p.workout["date"], duration_min=p.workout["duration_min"], sets=p.workout["sets"]) if p.workout else None,
        photos=pictures.get(p.id, []), audience=p.audience, hidden=p.hidden, likes=likes[p.id], liked=p.id in liked, comments=comments[p.id],
        created_at=_aware(p.created_at),
    ) for p in posts]


def feed(db: Session, v: Viewer, before: str | None, *where) -> FeedOut:
    """Newest first. `before` is the `next` value of the page above."""
    query = select(Post).where(v.may_see(), *where)
    if before:
        when, _, last_id = before.partition("|")
        try:
            at = datetime.fromisoformat(when)
        except ValueError:
            raise invalid_request("before isn't valid") from None
        query = query.where(or_(Post.created_at < at, and_(Post.created_at == at, Post.id < last_id)))
    rows = list(db.scalars(query.order_by(Post.created_at.desc(), Post.id.desc()).limit(PAGE + 1)))
    page = rows[:PAGE]
    after = f"{page[-1].created_at.isoformat()}|{page[-1].id}" if len(rows) > PAGE else None
    return FeedOut(posts=posts_out(db, v, page), next=after)


def load_post(db: Session, v: Viewer, post_id: str) -> Post:
    p = db.scalar(select(Post).where(Post.id == post_id, v.may_see()))
    if p is None:
        raise not_found("Post not found")
    return p


def _under_limit(db: Session, model, user_id: str, limit: int) -> None:
    since = config.now_ist() - timedelta(days=1)
    if (db.scalar(select(func.count()).select_from(model).where(model.user_id == user_id, model.created_at > since)) or 0) >= limit:
        raise ApiError(429, "too_many", "Posting limit for the day is reached")


def _workout(db: Session, user_id: str, workout_id: str) -> dict:
    """A copy of what's shared, so the post never opens up the workout itself."""
    w = db.scalar(select(Workout).where(Workout.id == workout_id, Workout.user_id == user_id))
    if w is None or w.status != "completed":
        raise not_found("Completed workout not found")
    sets = db.scalar(select(func.count()).select_from(WorkoutSet).join(
        WorkoutExercise, WorkoutSet.workout_exercise_id == WorkoutExercise.id).where(WorkoutExercise.workout_id == w.id))
    return {"title_key": w.title_key, "date": w.date.isoformat(), "duration_min": w.duration_min, "sets": sets or 0}


def create_post(db: Session, v: Viewer, data: PostIn) -> Post:
    text, title = data.text.strip(), (data.title or "").strip() or None
    if not (text or (data.photos and data.kind == "progress")) or (data.kind == "article" and not title):
        raise invalid_request("A post needs text or a photo, and an article needs text and a title")
    if data.kind == "progress" and len(text) > PROGRESS_CHARS:
        raise invalid_request(f"A progress post has at most {PROGRESS_CHARS} characters")
    _under_limit(db, Post, v.id, POSTS_PER_DAY)
    pictures = [photos.clean(photo) for photo in data.photos]
    if pictures:
        _under_limit(db, PostPhoto, v.id, PHOTOS_PER_DAY - len(pictures) + 1)
        used = db.scalar(select(func.sum(PostPhoto.size))) or 0
        if used + sum(len(jpeg) for jpeg, *_ in pictures) > PHOTO_SPACE:
            raise ApiError(507, "photos_full", "No space left for photos")
    p = Post(
        id=str(uuid.uuid4()), user_id=v.id, kind=data.kind, title=title if data.kind == "article" else None, text=text,
        workout=_workout(db, v.id, data.workout_id) if data.workout_id else None,
        audience=data.audience, hidden=False, created_at=config.now_ist(),
    )
    db.add(p)
    db.add_all(PostPhoto(id=str(uuid.uuid4()), post_id=p.id, user_id=v.id, position=i, width=width, height=height,
                         size=len(jpeg), data=jpeg, created_at=p.created_at) for i, (jpeg, width, height) in enumerate(pictures))
    db.commit()
    return p


def _remove_posts(db: Session, ids: list[str]) -> None:
    comments = list(db.scalars(select(Comment.id).where(Comment.post_id.in_(ids))))
    db.execute(delete(Flag).where(Flag.target_id.in_([*ids, *comments])))
    db.execute(delete(Comment).where(Comment.post_id.in_(ids)))
    db.execute(delete(PostLike).where(PostLike.post_id.in_(ids)))
    db.execute(delete(PostPhoto).where(PostPhoto.post_id.in_(ids)))
    db.execute(delete(Post).where(Post.id.in_(ids)))


def delete_post(db: Session, v: Viewer, post_id: str) -> None:
    p = load_post(db, v, post_id)
    if p.user_id != v.id:
        raise not_found("Post not found")
    _remove_posts(db, [p.id])
    db.commit()


def like(db: Session, v: Viewer, post_id: str, on: bool) -> PostOut:
    p = load_post(db, v, post_id)
    if not on:
        db.execute(delete(PostLike).where(PostLike.post_id == p.id, PostLike.user_id == v.id))
        db.commit()
    elif db.get(PostLike, (p.id, v.id)) is None:
        _add(db, PostLike(post_id=p.id, user_id=v.id))
    return posts_out(db, v, [load_post(db, v, post_id)])[0]


# ---------- Comments ----------
def comments(db: Session, v: Viewer, post_id: str) -> list[CommentOut]:
    post = load_post(db, v, post_id)
    rows = list(db.scalars(select(Comment).where(
        Comment.post_id == post.id, Comment.user_id.not_in(v.no_contact), or_(Comment.hidden.is_(False), Comment.user_id == v.id),
    ).order_by(Comment.created_at, Comment.id).limit(500)))
    authors = {a.user_id: a for a in db.scalars(select(Profile).where(Profile.user_id.in_({c.user_id for c in rows})))}
    return [CommentOut(id=c.id, author=v.person(authors[c.user_id]), text=c.text,
                       can_delete=v.id in (c.user_id, post.user_id), created_at=_aware(c.created_at)) for c in rows]


def add_comment(db: Session, v: Viewer, post_id: str, text: str) -> list[CommentOut]:
    p = load_post(db, v, post_id)
    if not text.strip():
        raise invalid_request("text is empty")
    _under_limit(db, Comment, v.id, COMMENTS_PER_DAY)
    db.add(Comment(id=str(uuid.uuid4()), post_id=p.id, user_id=v.id, text=text.strip(), hidden=False, created_at=config.now_ist()))
    db.commit()
    return comments(db, v, post_id)


def _load_comment(db: Session, v: Viewer, comment_id: str) -> tuple[Comment, Post]:
    c = db.get(Comment, comment_id)
    if c is None or c.user_id in v.no_contact:
        raise not_found("Comment not found")
    return c, load_post(db, v, c.post_id)


def delete_comment(db: Session, v: Viewer, comment_id: str) -> None:
    """By its writer, or by the owner of the post."""
    c, p = _load_comment(db, v, comment_id)
    if v.id not in (c.user_id, p.user_id):
        raise not_found("Comment not found")
    db.execute(delete(Flag).where(Flag.target_id == c.id))
    db.delete(c)
    db.commit()


# ---------- Reports and moderation ----------
def report(db: Session, v: Viewer, kind: str, target_id: str) -> None:
    target = load_post(db, v, target_id) if kind == "post" else _load_comment(db, v, target_id)[0]
    if target.user_id == v.id:
        raise invalid_request("You can't report yourself")
    if db.get(Flag, (target.id, v.id)) is None:
        _add(db, Flag(target_id=target.id, user_id=v.id, kind=kind))
    if (db.scalar(select(func.count()).select_from(Flag).where(Flag.target_id == target.id)) or 0) >= HIDE_AT:
        target.hidden = True
        db.commit()


def flagged(db: Session) -> list[FlaggedOut]:
    counts = db.execute(select(Flag.target_id, Flag.kind, func.count()).group_by(Flag.target_id, Flag.kind)).all()
    out = []
    for target_id, kind, n in counts:
        row = db.get(Post if kind == "post" else Comment, target_id)
        if row is not None:
            who = db.get(Profile, row.user_id)
            text = f"{row.title}\n{row.text}" if kind == "post" and row.title else row.text
            out.append(FlaggedOut(kind=kind, id=row.id, author=who.handle if who else "", text=text, reports=n,
                                  photos=photos_of(db, [row.id]).get(row.id, []) if kind == "post" else [], hidden=row.hidden))
    return sorted(out, key=lambda f: -f.reports)


def moderate(db: Session, kind: str, target_id: str, keep: bool) -> None:
    row = db.get(Post if kind == "post" else Comment, target_id)
    if row is None:
        raise not_found("Not found")
    if keep:
        db.execute(delete(Flag).where(Flag.target_id == target_id))
        row.hidden = False
    elif kind == "post":
        _remove_posts(db, [target_id])
    else:
        db.execute(delete(Flag).where(Flag.target_id == target_id))
        db.delete(row)
    db.commit()


def delete_everything(db: Session, user_id: str) -> None:
    """For "Delete my data". The caller commits."""
    _remove_posts(db, list(db.scalars(select(Post.id).where(Post.user_id == user_id))))
    mine = list(db.scalars(select(Comment.id).where(Comment.user_id == user_id)))
    db.execute(delete(Flag).where(or_(Flag.user_id == user_id, Flag.target_id.in_(mine))))
    db.execute(delete(Comment).where(Comment.user_id == user_id))
    db.execute(delete(PostLike).where(PostLike.user_id == user_id))
    db.execute(delete(Follow).where(or_(Follow.follower_id == user_id, Follow.followed_id == user_id)))
    db.execute(delete(Block).where(or_(Block.blocker_id == user_id, Block.blocked_id == user_id)))
    db.execute(delete(ShownDetail).where(ShownDetail.user_id == user_id))
    db.execute(delete(Profile).where(Profile.user_id == user_id))


# ---------- Sample people, only ever shown to demo users ----------
SAMPLES = [
    ("sample-riya", "riya_lifts", "Riya", "Learning to love squats.", [
        ("progress", None, "Third workout this week! Goblet squats finally feel natural. Slow and steady.", 3),
        ("article", "What I wish I knew in my first month",
         "I used to think a missed day meant I had failed.\n\nWhat helped was making the comeback small. Ten minutes at home still "
         "counts, and it keeps the habit alive.\n\nMy three rules now:\n1. Decide the time the night before.\n2. Start lighter than I want to.\n"
         "3. Tell a friend when it's done.", 28)]),
    ("sample-kabir", "kabir_runs", "कबीर", "सुबह की दौड़ और चाय।", [
        ("progress", None, "आज सिर्फ़ 10 मिनट का होम वर्कआउट हो पाया, पर हो गया। कल फिर मिलते हैं!", 8)]),
    ("sample-mitali", "mitali_moves", "মিতালী", "অফিসের পরে একটু নড়াচড়া।", [
        ("progress", None, "আজ প্রথমবার পুরো এক মিনিট প্ল্যাঙ্ক ধরে রাখতে পারলাম। দারুণ লাগছে!", 20)]),
]


def ensure_samples(db: Session) -> None:
    """Commits, and may roll back, so call it before adding anything else to the session."""
    now = config.now_ist()
    for uid, handle, name, bio, posts in SAMPLES:
        if db.get(Profile, uid) is None:
            db.add(Profile(user_id=uid, handle=handle, name=name, bio=bio, is_demo=True, created_at=now))
            for i, (kind, title, text, _) in enumerate(posts):
                db.add(Post(id=f"{uid}-{i}", user_id=uid, kind=kind, title=title, text=text, workout=None,
                            audience="everyone", hidden=False, created_at=now))
            try:
                db.commit()
            except IntegrityError:  # another demo started at the same moment
                db.rollback()
        for i, (*_, hours_ago) in enumerate(posts):  # keep sample posts recent
            post = db.get(Post, f"{uid}-{i}")
            if post is not None:
                post.created_at = now - timedelta(hours=hours_ago)
    db.commit()


def join_demo(db: Session, user: User) -> None:
    """Give a demo user a profile, two friends and a request. The caller commits."""
    now = config.now_ist()
    db.add(Profile(user_id=user.id, handle=f"aarav_{user.id[:8]}", name=user.name or "Aarav", bio="", is_demo=True, created_at=now))
    for uid in (SAMPLES[0][0], SAMPLES[1][0]):
        db.add(Follow(follower_id=user.id, followed_id=uid))
        db.add(Follow(follower_id=uid, followed_id=user.id))
    db.add(Follow(follower_id=SAMPLES[2][0], followed_id=user.id))  # a request to answer
