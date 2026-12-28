"""Pydantic models matching the API contract in backend.md."""

import datetime as dt
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Lang = Literal["en", "hi", "bn"]
Goal = Literal["stay_fit", "get_stronger", "build_muscle", "lose_fat"]
Diet = Literal["vegetarian", "eggetarian", "non_vegetarian", "vegan"]
Day = Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
Meal = Literal["breakfast", "lunch", "snack", "dinner"]
Unit = Literal["piece", "katori", "cup", "glass", "tbsp", "tsp", "gram"]

DAY_ORDER: list[str] = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
TIME_PATTERN = r"^([01]\d|2[0-3]):[0-5]\d$"


class Strict(BaseModel):
    """Request bodies reject unknown fields."""

    model_config = ConfigDict(extra="forbid")


class Body(Strict):
    age: int = Field(ge=13, le=100)
    sex: Literal["female", "male"]
    height_cm: float = Field(ge=120, le=230)
    weight_kg: float = Field(ge=30, le=250)


class Nutrition(Strict):
    kcal: int = Field(ge=0, le=10000)
    protein: float = Field(ge=0, le=1000)
    carbs: float = Field(ge=0, le=2000)
    fat: float = Field(ge=0, le=1000)
    fibre: float = Field(ge=0, le=500)


class UserOut(BaseModel):
    id: str
    name: str | None
    handle: str | None
    email: str | None
    lang: Lang
    goal: Goal | None
    gym_days: list[Day]
    gym_time: str | None
    diet: Diet | None
    body: Body | None
    targets: Nutrition | None
    onboarded: bool
    is_demo: bool


# ---------- Session and profile ----------
class SessionIn(Strict):
    lang: Lang
    demo: Literal[True]


class AccountOptions(BaseModel):
    google_client_id: str | None


class SignUpIn(Strict):
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)
    lang: Lang


class SignInIn(Strict):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class GoogleIn(Strict):
    credential: str = Field(min_length=1, max_length=5000)
    lang: Lang


class SessionOut(BaseModel):
    token: str
    user: UserOut


class MePatch(Strict):
    name: str | None = Field(default=None, max_length=50)
    lang: Lang | None = None
    goal: Goal | None = None
    gym_days: list[Day] | None = Field(default=None, min_length=1, max_length=7)
    gym_time: str | None = Field(default=None, pattern=TIME_PATTERN)
    diet: Diet | None = None
    body: Body | None = None
    targets: Nutrition | None = None


class Language(BaseModel):
    id: Lang
    name: str


# ---------- Workouts ----------
WorkoutStatus = Literal["planned", "completed", "missed", "moved", "rested"]
Place = Literal["gym", "home"]


class WorkoutSetOut(BaseModel):
    set_number: int
    reps: int | None
    seconds: int | None
    weight_kg: float | None


class WorkoutExerciseOut(BaseModel):
    id: str
    exercise_slug: str
    name: str
    target_sets: int
    target_reps: int | None
    target_seconds: int | None
    rest_seconds: int
    sets: list[WorkoutSetOut]
    last_time: list[WorkoutSetOut]


class WorkoutOut(BaseModel):
    id: str
    date: dt.date
    time: str
    title: str
    duration_min: int
    place: Place
    status: WorkoutStatus
    exercises: list[WorkoutExerciseOut]


# ---------- Food ----------
class Lenient(BaseModel):
    """Request bodies that ignore extra fields, so nutrition sent by a client is dropped."""

    model_config = ConfigDict(extra="ignore")


class FoodUnit(BaseModel):
    unit: Unit
    grams: float


class FoodOut(BaseModel):
    id: str
    name: str
    default_unit: Unit
    units: list[FoodUnit]
    per_100g: Nutrition


class ParsedFoodOut(BaseModel):
    food: FoodOut
    quantity: float
    unit: Unit
    grams: float
    nutrition: Nutrition
    alternatives: list[FoodOut]


class ParseIn(Strict):
    text: str = Field(min_length=1, max_length=500)


class ParseOut(BaseModel):
    items: list[ParsedFoodOut]
    not_found: list[str]


class FoodEntryOut(BaseModel):
    id: str
    date: dt.date
    meal: Meal
    food_id: str
    name: str
    quantity: float
    unit: Unit
    grams: float
    nutrition: Nutrition


class FoodDayOut(BaseModel):
    date: dt.date
    entries: list[FoodEntryOut]
    totals: Nutrition
    targets: Nutrition | None


class EntryItemIn(Lenient):
    food_id: str = Field(min_length=1, max_length=60)
    quantity: float = Field(gt=0, le=2000)  # the limit per unit is checked in services/food.py
    unit: Unit


class EntriesIn(Lenient):
    date: dt.date
    meal: Meal
    items: list[EntryItemIn] = Field(min_length=1, max_length=20)


class EntryPatch(Lenient):
    quantity: float = Field(gt=0, le=2000)  # the limit per unit is checked in services/food.py
    unit: Unit


# ---------- Lessons and exercise guides ----------
Kind = Literal["lessons", "exercises"]
ContentStatus = Literal["drafting", "draft", "translating", "translated", "recording", "published"]


class SectionText(Strict):
    heading: str = Field(min_length=1, max_length=120)
    text: str = Field(min_length=1, max_length=4000)


class SourceOut(BaseModel):
    pmid: str
    title: str
    journal: str
    year: str
    url: str


class VideoOut(BaseModel):
    id: str
    title: str
    channel: str


class ContentOut(BaseModel):
    kind: Kind
    slug: str
    lang: Lang
    title: str
    summary: str
    sections: list[SectionText]
    audio_url: str
    read_minutes: int
    sources: list[SourceOut]
    video: VideoOut | None
    read: bool


class LocalText(Strict):
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1, max_length=600)
    sections: list[SectionText] = Field(min_length=1, max_length=8)


class SentenceIn(Strict):
    text: str = Field(min_length=1, max_length=600)
    pmids: list[str] = Field(default_factory=list, max_length=10)
    support: float | None = None
    note: str = ""


class EnglishSectionIn(Strict):
    heading: str = Field(min_length=1, max_length=120)
    sentences: list[SentenceIn] = Field(min_length=1, max_length=30)


class EnglishIn(Strict):
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1, max_length=600)
    sections: list[EnglishSectionIn] = Field(min_length=1, max_length=8)


class Translations(Strict):
    hi: LocalText | None = None
    bn: LocalText | None = None


class SentenceOut(BaseModel):
    text: str
    pmids: list[str]
    support: float | None
    note: str


class EnglishSectionOut(BaseModel):
    heading: str
    sentences: list[SentenceOut]


class EnglishOut(BaseModel):
    title: str
    summary: str
    sections: list[EnglishSectionOut]


class AdminItemOut(BaseModel):
    kind: Kind
    slug: str
    status: ContentStatus
    publish_date: dt.date | None
    english: EnglishOut
    translations: Translations
    warnings: list[str]
    error: str | None
    video: VideoOut | None


class VideoIn(Strict):
    url: str | None = Field(max_length=300)


class AgentOut(BaseModel):
    date: dt.date | None
    ok: bool
    log: list[str]
    running: bool
    scheduled: bool
    youtube: bool


class AdminPut(Strict):
    english: EnglishIn | None = None
    translations: Translations | None = None


class TopicOut(BaseModel):
    slug: str
    title: str


class AdminListOut(BaseModel):
    items: list[AdminItemOut]
    topics: list[TopicOut]


class JobStatus(BaseModel):
    status: ContentStatus


# ---------- Lessons (cards) and Home ----------
class ContentCardOut(BaseModel):
    slug: str
    title: str
    summary: str
    read_minutes: int
    read: bool


class HomeFood(BaseModel):
    totals: Nutrition
    targets: Nutrition | None


class WeekCount(BaseModel):
    completed: int
    planned: int


class MissedOut(BaseModel):
    workout_id: str
    title: str
    date: dt.date


class NudgeOut(BaseModel):
    type: Literal["protein_low"]
    text: str
    foods: list[FoodOut]


class HomeOut(BaseModel):
    date: dt.date
    greeting: str
    workout: WorkoutOut | None
    food: HomeFood
    lesson: ContentCardOut | None
    week: WeekCount
    missed: MissedOut | None
    sankalp: str | None
    nudge: NudgeOut | None


# ---------- Weekly report ----------
class ReportDay(BaseModel):
    date: dt.date
    workout: WorkoutStatus | None
    kcal: int | None
    protein: float | None


class ReportFood(BaseModel):
    days_logged: int
    average: Nutrition | None
    targets: Nutrition | None


class ReasonCount(BaseModel):
    reason: Literal["illness_injury", "no_time", "low_energy", "low_motivation", "other"]
    count: int


class ReportOut(BaseModel):
    from_: dt.date = Field(alias="from")
    to: dt.date
    workouts: WeekCount
    days: list[ReportDay]
    food: ReportFood
    reasons: list[ReasonCount]
    summary: str
    suggestion: str
    audio_url: str

    model_config = ConfigDict(populate_by_name=True)


# ---------- Comeback Coach ----------
Reason = Literal["illness_injury", "no_time", "low_energy", "low_motivation", "other"]
CheckinState = Literal["asked", "clarifying", "proposed", "closed"]
Choice = Literal["start_now", "move", "rest"]
Safety = Literal["none", "rest", "urgent", "support"]


class SpeechOut(BaseModel):
    text: str
    audio_url: str


class PlanCardOut(BaseModel):
    title: str
    duration_min: int
    place: Place
    date: dt.date


class HelpLine(BaseModel):
    label: str
    phone: str


class ChoiceOut(BaseModel):
    id: Choice
    label: str
    date: dt.date | None


class CheckinOut(BaseModel):
    id: str
    workout_id: str
    state: CheckinState
    bro: SpeechOut
    reason: Reason | None
    safety: Safety
    help_line: HelpLine | None
    before: PlanCardOut | None
    after: PlanCardOut | None
    choices: list[ChoiceOut]
    sankalp: str | None


class SankalpIn(Strict):
    """The promise, and what will get in the way: in words, or as a tapped reason."""

    promise: str = Field(min_length=1, max_length=500)
    obstacle: str | None = Field(default=None, max_length=500)
    reason: Reason | None = None


class SankalpOut(BaseModel):
    promise: str
    reason: Reason
    plan: str
    created_at: dt.datetime


class SankalpResult(BaseModel):
    sankalp: SankalpOut | None
    safety: Literal["none", "urgent", "support", "unsafe"]
    bro: SpeechOut
    help_line: HelpLine | None


class CheckinStart(Strict):
    workout_id: str = Field(min_length=1, max_length=64)


class ReplyIn(Strict):
    """What the person said, or the reason they tapped: one of the two."""

    text: str | None = Field(default=None, max_length=500)
    reason: Reason | None = None


class ChooseIn(Strict):
    choice: Choice


class ChooseOut(BaseModel):
    checkin: CheckinOut
    workout: WorkoutOut


class SetIn(Strict):
    """All three keys are required; send null for the ones that don't apply."""

    reps: int | None = Field(ge=0, le=500)
    seconds: int | None = Field(ge=1, le=3600)
    weight_kg: float | None = Field(ge=0, le=500)


# ---------- Community ----------
PostKind = Literal["progress", "article"]
Audience = Literal["friends", "everyone"]
Relation = Literal["me", "none", "requested", "asks_you", "friends"]
Detail = Literal["age", "height", "weight", "goal", "diet"]


HANDLE_PATTERN = r"^[a-z0-9_]{3,20}$"


class ProfileIn(Strict):
    handle: str = Field(pattern=HANDLE_PATTERN)
    name: str = Field(min_length=1, max_length=50)
    bio: str = Field(default="", max_length=200)


class HandleOut(BaseModel):
    available: bool
    suggestions: list[str]


class PersonOut(BaseModel):
    handle: str
    name: str
    bio: str
    relation: Relation


class DetailsOut(BaseModel):
    """Only what the person chose to show. None for people who aren't friends."""

    age: int | None = None
    height_cm: float | None = None
    weight_kg: float | None = None
    goal: Goal | None = None
    diet: Diet | None = None


class ShowIn(Strict):
    fields: list[Detail] = Field(max_length=5)


class RequestsOut(BaseModel):
    received: list[PersonOut]
    sent: list[PersonOut]


class PersonPageOut(PersonOut):
    friends: int
    posts: int
    details: DetailsOut | None
    blocked: bool


class CommunityMeOut(BaseModel):
    profile: PersonOut | None
    show: list[Detail]


class PostIn(Strict):
    kind: PostKind
    title: str | None = Field(default=None, max_length=120)
    text: str = Field(max_length=10000)  # may be empty when a progress post has photos
    audience: Audience
    workout_id: str | None = Field(default=None, max_length=36)
    photos: list[Annotated[str, Field(max_length=950_000)]] = Field(default=[], max_length=4)  # JPEGs in base64


class PostWorkoutOut(BaseModel):
    title: str
    date: dt.date
    duration_min: int
    sets: int


class PhotoOut(BaseModel):
    id: str
    width: int
    height: int


class PostOut(BaseModel):
    id: str
    kind: PostKind
    author: PersonOut
    title: str | None
    text: str
    workout: PostWorkoutOut | None
    photos: list[PhotoOut]
    audience: Audience
    hidden: bool
    likes: int
    liked: bool
    comments: int
    created_at: dt.datetime


class FeedOut(BaseModel):
    posts: list[PostOut]
    next: str | None


class CommentIn(Strict):
    text: str = Field(min_length=1, max_length=1000)


class CommentOut(BaseModel):
    id: str
    author: PersonOut
    text: str
    can_delete: bool
    created_at: dt.datetime


class FlaggedOut(BaseModel):
    kind: Literal["post", "comment"]
    id: str
    author: str
    text: str
    photos: list[PhotoOut]
    reports: int
    hidden: bool
