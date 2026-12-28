# GymBro backend specification

Instructions for Claude Code. Build the backend described here. The frontend is specified in `frontend.md` and is built afterwards.

## Product

GymBro is a multilingual fitness companion for people in India, in English, Hindi and Bengali. It tracks workouts and food, gives everyone one short research-backed lesson a day, and reports weekly.

Its main feature is the **Comeback Coach**: when a user misses a workout, a companion called Bro asks what happened, listens in the user's language, and adjusts the plan. If time runs short, protect this feature first.

It is an entry for the Sarvam Year-End Hackathon, "Hit the Gym" track. The deadline is **midnight IST at the end of 29 December 2026**. Prefer simple code that works.

## Rules for Claude Code

1. Follow the API contract exactly. If it seems wrong, stop and ask; don't change it silently.
2. Build in the order under "Build order". Finish and test each step before the next.
3. Never invent nutrition values, studies, PMIDs or test results.
4. Never commit `.env` or print API keys.
5. Tests must not call Sarvam. Use a fake client. Real calls go in `scripts/smoke.py`, run by hand.
6. Don't add features, services or libraries that this file doesn't ask for.

## Stack

- Python 3.11+, FastAPI, Pydantic v2, Uvicorn
- SQLAlchemy 2. SQLite locally, PostgreSQL in production through `DATABASE_URL`
- `sarvamai>=0.1.52`, `httpx`, `python-multipart`, `imageio-ffmpeg` (supplies ffmpeg on Windows too)
- `pytest`
- Create tables at startup. No migration tool for the hackathon.

```
backend/
  app/
    main.py  config.py  db.py  models.py  schemas.py  errors.py  auth.py
    routes/    session.py home.py voice.py workouts.py food.py checkins.py content.py admin.py
    services/  sarvam.py targets.py planner.py food.py coach.py report.py lessons.py pubmed.py audio.py text.py
    data/      foods.json workouts.json exercises.json topics.json messages.json
  content/     lesson and exercise files, with audio
  scripts/     import_foods.py smoke.py draft_lessons.py
  tests/
  requirements.txt  .env.example
backend.md  frontend.md  README.md  .gitignore
```

The user develops on Windows. Give README commands for PowerShell and use `pathlib` for paths.

## Environment

| Name | Required | Purpose |
|---|---|---|
| `SARVAM_API_KEY` | yes | Sarvam access |
| `ADMIN_TOKEN` | yes | Long random text for `/api/admin` |
| `DATABASE_URL` | no | Default `sqlite:///./gymbro.db` |
| `AI_CALLS_PER_USER` | no | Daily limit, default 40 |
| `AI_CALLS_TOTAL` | no | Daily limit for the whole app, default 1000 |
| `NCBI_EMAIL` | no | Contact address sent to PubMed |

## API contract

This section is identical in `backend.md` and `frontend.md`. If one changes, change both in the same commit.

### Conventions

- Base path `/api`. JSON in snake_case, UTF-8. Backend and frontend share one origin.
- Auth: `Authorization: Bearer <token>` on every endpoint marked **User**. Admin endpoints use `X-Admin-Token`.
- Dates are `YYYY-MM-DD` in Asia/Kolkata. Timestamps are ISO 8601 with offset.
- "Week" always means the 7 days ending today.
- Energy is in kcal; protein, carbs, fat and fibre are in grams. The backend rounds kcal to whole numbers and grams to 1 decimal.
- Optional values are sent as `null`, never left out.
- Text the user reads is already in the user's language unless a type says otherwise.
- Audio URLs are relative and need no auth header, because `<audio>` can't send one. Their IDs are random.

### Errors

Every non-2xx response has this shape, including validation errors:

```json
{ "error": { "code": "audio_too_long", "message": "English text for logs", "retryable": false } }
```

| HTTP | code | Meaning |
|---|---|---|
| 400 | `invalid_request` | Body or parameter is invalid |
| 401 | `unauthorized` | Token missing or unknown |
| 404 | `not_found` | Item doesn't exist or belongs to someone else |
| 404 | `nothing_published` | No lesson or exercise is published yet |
| 409 | `wrong_state` | Action isn't allowed in the item's current state |
| 413 | `audio_too_long` | Over 25 seconds or 5 MB |
| 422 | `no_speech` | No words were heard |
| 422 | `no_food_found` | No food was recognised |
| 409 | `handle_taken` | Someone else has that username |
| 409 | `email_taken` | That email already signs in another way |
| 401 | `wrong_login` | Email or password is wrong. Doesn't end the current session |
| 401, 503 | `google_failed` | Google refused the sign-in, or can't be reached |
| 429 | `too_many_tries` | Too many sign-ins or new users from one place |
| 429 | `too_many` | Too many posts or comments today |
| 429 | `daily_limit` | AI limit for the day is reached |
| 503 | `ai_unavailable` | Sarvam failed or timed out |

The frontend translates messages by `code`. It never shows `message` to users.

### Types

```ts
type Lang = "en" | "hi" | "bn";
type Goal = "stay_fit" | "get_stronger" | "build_muscle" | "lose_fat";
type Diet = "vegetarian" | "eggetarian" | "non_vegetarian" | "vegan";
type Day = "mon" | "tue" | "wed" | "thu" | "fri" | "sat" | "sun";
type Meal = "breakfast" | "lunch" | "snack" | "dinner";
type Unit = "piece" | "katori" | "cup" | "glass" | "tbsp" | "tsp" | "gram";

interface Body { age: number; sex: "female" | "male"; height_cm: number; weight_kg: number }

interface User {
  id: string;
  name: string | null;
  handle: string | null;          // the username
  email: string | null;           // null for demo users
  lang: Lang;
  goal: Goal | null;
  gym_days: Day[];
  gym_time: string | null;        // "19:00"
  diet: Diet | null;
  body: Body | null;              // optional; null means no targets
  targets: Nutrition | null;
  onboarded: boolean;             // true once username, goal, gym_days, gym_time and diet are set
  is_demo: boolean;
}

interface Nutrition { kcal: number; protein: number; carbs: number; fat: number; fibre: number }

// ---------- Workouts ----------
type WorkoutStatus = "planned" | "completed" | "missed" | "moved" | "rested";
interface Workout {
  id: string;
  date: string;
  time: string;
  title: string;
  duration_min: number;
  place: "gym" | "home";
  status: WorkoutStatus;
  exercises: WorkoutExercise[];
}
interface WorkoutExercise {
  id: string;
  exercise_slug: string;          // opens the exercise guide
  name: string;
  target_sets: number;
  target_reps: number | null;     // null for timed exercises
  target_seconds: number | null;  // null for counted exercises
  rest_seconds: number;
  sets: WorkoutSet[];             // what the user has logged
  last_time: WorkoutSet[];        // same exercise in the previous workout; may be empty
}
interface WorkoutSet { set_number: number; reps: number | null; seconds: number | null; weight_kg: number | null }

// ---------- Food ----------
interface Food { id: string; name: string; default_unit: Unit; units: { unit: Unit; grams: number }[]; per_100g: Nutrition }
interface ParsedFood {
  food: Food;
  quantity: number;
  unit: Unit;
  grams: number;
  nutrition: Nutrition;
  alternatives: Food[];           // up to 3 other matches
}
interface FoodEntry {
  id: string; date: string; meal: Meal;
  food_id: string; name: string;
  quantity: number; unit: Unit; grams: number;
  nutrition: Nutrition;           // always an estimate
}
interface FoodDay { date: string; entries: FoodEntry[]; totals: Nutrition; targets: Nutrition | null }

// ---------- Comeback Coach ----------
type Reason = "illness_injury" | "no_time" | "low_energy" | "low_motivation" | "other";
type CheckinState = "asked" | "clarifying" | "proposed" | "closed";
type Choice = "start_now" | "move" | "rest";
interface Speech { text: string; audio_url: string }
interface PlanCard { title: string; duration_min: number; place: "gym" | "home"; date: string }
interface Checkin {
  id: string;
  workout_id: string;
  state: CheckinState;
  bro: Speech;                    // the question, the follow-up question or the reply
  reason: Reason | null;          // set once state is "proposed"
  safety: "none" | "rest" | "urgent" | "support";
  help_line: { label: string; phone: string } | null; // set for "urgent" and "support"
  before: PlanCard | null;
  after: PlanCard | null;         // null when the plan is rest
  choices: { id: Choice; label: string; date: string | null }[];
  sankalp: string | null; // their promise, next to a new plan only
}
interface Sankalp { promise: string; reason: Reason; plan: string; created_at: string }
interface SankalpResult {
  sankalp: Sankalp | null; // null when it wasn't saved, for safety
  safety: "none" | "urgent" | "support" | "unsafe";
  bro: Speech;
  help_line: { label: string; phone: string } | null;
}

// ---------- Lessons and exercise guides ----------
type Kind = "lessons" | "exercises";
interface Video { id: string; title: string; channel: string } // a YouTube tutorial
interface Content {
  kind: Kind; slug: string; lang: Lang;
  title: string; summary: string;
  sections: { heading: string; text: string }[];
  audio_url: string;
  read_minutes: number;
  sources: { pmid: string; title: string; journal: string; year: string; url: string }[];
  video: Video | null;
  read: boolean;
}
interface ContentCard { slug: string; title: string; summary: string; read_minutes: number; read: boolean }

// ---------- Home and report ----------
interface Home {
  date: string;
  greeting: string;
  workout: Workout | null;                       // today's workout
  food: { totals: Nutrition; targets: Nutrition | null };
  lesson: ContentCard | null;
  week: { completed: number; planned: number };  // planned counts workouts due so far
  missed: { workout_id: string; title: string; date: string } | null; // open the coach
  sankalp: string | null; // their promise
  nudge: { type: "protein_low"; text: string; foods: Food[] } | null;
}
interface Report {
  from: string; to: string;
  workouts: { completed: number; planned: number };
  days: { date: string; workout: WorkoutStatus | null; kcal: number | null; protein: number | null }[];
  food: { days_logged: number; average: Nutrition | null; targets: Nutrition | null };
  reasons: { reason: Reason; count: number }[];  // last 28 days, highest first
  summary: string;
  suggestion: string;
  audio_url: string;
}
```

### Endpoints

**Session and profile**

| Method and path | Auth | Request | Response |
|---|---|---|---|
| `POST /api/session` | none | `{ lang: Lang, demo: true }`, demo only | 201 `{ token: string, user: User }` |
| `GET /api/account/options` | none | | `{ google_client_id: string \| null }` |
| `POST /api/account/signup` | none | `{ email, password, lang }`, password 8 to 128 characters | 201 `{ token, user }` |
| `POST /api/account/signin` | none | `{ email, password }` | `{ token, user }` |
| `POST /api/account/google` | none | `{ credential, lang }`, Google's ID token; makes the account the first time | `{ token, user }` |
| `POST /api/account/signout` | User | | 204, this device only |
| `GET /api/me` | User | | `User` |
| `PATCH /api/me` | User | any of `name, lang, goal, gym_days, gym_time, diet, body, targets` | `User` |
| `DELETE /api/me` | User | | 204, deletes all the user's data |
| `GET /api/languages` | none | | `{ id: Lang, name: string }[]` |

**Home and report**

| Method and path | Auth | Request | Response |
|---|---|---|---|
| `GET /api/home` | User | | `Home` |
| `GET /api/report` | User | | `Report` |

**Voice**

| Method and path | Auth | Request | Response |
|---|---|---|---|
| `POST /api/transcribe` | User | multipart: `audio` file, `context`: `"coach"` or `"food"` | `{ text: string }` |
| `GET /api/speech/{id}.mp3` | none | | `audio/mpeg`, made on first request, then saved |

**Workouts**

| Method and path | Auth | Request | Response |
|---|---|---|---|
| `GET /api/workouts?from=&to=` | User | dates, at most 31 days | `Workout[]` |
| `GET /api/workouts/{id}` | User | | `Workout` |
| `PUT /api/workouts/{id}/exercises/{exercise_id}/sets/{set_number}` | User | `{ reps, seconds, weight_kg }` | `Workout` |
| `POST /api/workouts/{id}/complete` | User | | `Workout` |

**Food**

| Method and path | Auth | Request | Response |
|---|---|---|---|
| `POST /api/food/parse` | User | `{ text: string }` (max 500 characters) | `{ items: ParsedFood[], not_found: string[] }`, saves nothing |
| `GET /api/food/search?q=` | User | | `Food[]`, at most 10 |
| `GET /api/food/days/{date}` | User | | `FoodDay` |
| `POST /api/food/entries` | User | `{ date, meal, items: { food_id, quantity, unit }[] }` | 201 `FoodDay` |
| `PATCH /api/food/entries/{id}` | User | `{ quantity, unit }` | `FoodDay` |
| `DELETE /api/food/entries/{id}` | User | | `FoodDay` |

**Comeback Coach**

| Method and path | Auth | Request | Response |
|---|---|---|---|
| `POST /api/checkins` | User | `{ workout_id }` | 201 `Checkin` in `asked`; returns the open one if it exists |
| `POST /api/checkins/{id}/reply` | User | `{ text: string }` (max 500 characters) or `{ reason: Reason }` | `Checkin` in `clarifying` or `proposed` |
| `POST /api/checkins/{id}/choose` | User | `{ choice: Choice }` | `{ checkin: Checkin, workout: Workout }` |
| `GET`/`DELETE /api/sankalp` | User | | `Sankalp` or `null` / 204 |
| `PUT /api/sankalp` | User | `{ promise, obstacle }` or `{ promise, reason: Reason }` (max 500 characters each) | `SankalpResult` |

`choose` must be one of `choices`. The returned `workout` is the one to start, the moved one, or the rested one.

**Lessons and exercise guides**

| Method and path | Auth | Request | Response |
|---|---|---|---|
| `GET /api/content/{kind}/today` | User | | `Content` |
| `GET /api/content/{kind}` | User | | `ContentCard[]`, published items only |
| `GET /api/content/{kind}/{slug}` | User | | `Content` |
| `POST /api/content/lessons/{slug}/read` | User | | 204 |

**Community**

Everything except `/me` and `/handle` returns `wrong_state` until the user has a username. Things the user may not see are `not_found`.

| Method and path | Auth | Request | Response |
|---|---|---|---|
| `GET /api/community/me` | User | | `MyProfile` |
| `PUT /api/community/me` | User | `{ handle, name, bio }` | `MyProfile` |
| `GET /api/community/handle?q=` | User | a hint while typing; works before the user has a username | `HandleCheck` |
| `PUT /api/community/me/show` | User | `{ fields: Detail[] }` | `MyProfile` |
| `GET /api/community/requests` | User | | `FriendRequests` |
| `GET /api/community/feed?scope=&before=` | User | scope `friends` or `discover` | `Feed`, 20 at a time |
| `GET /api/community/people?q=` | User | | `Person[]` whose username starts with `q`; your friends when it's empty |
| `GET /api/community/people/{handle}` | User | | `PersonPage` |
| `GET /api/community/people/{handle}/posts?before=` | User | | `Feed` |
| `PUT /api/community/people/{handle}/friend` | User | sends a request, or accepts theirs | `PersonPage` |
| `DELETE /api/community/people/{handle}/friend` | User | cancels, declines or removes | `PersonPage` |
| `PUT`/`DELETE /api/community/people/{handle}/block` | User | | `PersonPage` |
| `POST /api/community/posts` | User | `{ kind, title, text, audience, workout_id, photos }` (`photos`: up to 4 JPEGs in base64, 700 KB each) | 201 `Post` |
| `GET /api/community/photos/{id}` | User who can see the post | | `image/jpeg` |
| `GET`/`DELETE /api/community/posts/{id}` | User | | `Post` / 204 |
| `PUT`/`DELETE /api/community/posts/{id}/like` | User | | `Post` |
| `GET`/`POST /api/community/posts/{id}/comments` | User | `{ text }` to add | `Comment[]` |
| `DELETE /api/community/comments/{id}` | User | the writer or the post's owner | 204 |
| `POST /api/community/posts/{id}/report`, `/comments/{id}/report` | User | | 204 |

```ts
// ---------- Community ----------
// "requested": you asked them. "asks_you": they asked you.
type Relation = "me" | "none" | "requested" | "asks_you" | "friends";
type Detail = "age" | "height" | "weight" | "goal" | "diet";
type Audience = "friends" | "everyone";
interface Person { handle: string; name: string; bio: string; relation: Relation }
interface PersonPage extends Person {
  friends: number; posts: number; blocked: boolean;
  // Only what they chose to show; the rest is null. null for people who aren't friends.
  details: { age: number | null; height_cm: number | null; weight_kg: number | null; goal: Goal | null; diet: Diet | null } | null;
}
interface MyProfile { profile: Person | null; show: Detail[] }
interface HandleCheck { available: boolean; suggestions: string[] } // 3 free names when it's taken
interface FriendRequests { received: Person[]; sent: Person[] }
interface Photo { id: string; width: number; height: number }
interface Post {
  id: string;
  kind: "progress" | "article";
  author: Person;
  title: string | null; // set for articles
  text: string;
  workout: { title: string; date: string; duration_min: number; sets: number } | null;
  photos: Photo[]; // up to 4
  audience: Audience;
  hidden: boolean; // reported by several people; only its author still sees it
  likes: number; liked: boolean; comments: number;
  created_at: string;
}
interface Feed { posts: Post[]; next: string | null } // send next as ?before= for older posts
interface Comment { id: string; author: Person; text: string; can_delete: boolean; created_at: string }
```

**Admin: content review**

| Method and path | Auth | Request | Response |
|---|---|---|---|
| `GET /api/admin/content` | Admin | | `{ items: AdminItem[], topics: { slug, title }[] }` |
| `POST /api/admin/lessons/{slug}/draft` | Admin | | 202 `{ status: "drafting" }` |
| `PUT /api/admin/content/{kind}/{slug}` | Admin | `english` when `draft`; `translations` when `translated` | `AdminItem` |
| `POST /api/admin/content/{kind}/{slug}/approve` | Admin | | 202 `{ status: "translating" }` |
| `POST /api/admin/content/{kind}/{slug}/publish` | Admin | | 202 `{ status: "recording" }` |
| `PUT /api/admin/content/{kind}/{slug}/video` | Admin | `{ url: string \| null }`, a YouTube link | `AdminItem` |
| `GET /api/admin/agent` | Admin | | `AgentStatus` |
| `POST /api/admin/agent/run` | Admin | | 202 `AgentStatus` |
| `GET /api/admin/reports` | Admin | | `Flagged[]` |
| `GET /api/admin/photos/{id}` | Admin | | `image/jpeg` |
| `POST /api/admin/reports/{post or comment}/{id}/{keep or remove}` | Admin | | 204 |

```ts
type ContentStatus = "drafting" | "draft" | "translating" | "translated" | "recording" | "published";
interface LocalText { title: string; summary: string; sections: { heading: string; text: string }[] }
interface AdminItem {
  kind: Kind; slug: string; status: ContentStatus; publish_date: string | null;
  english: { title: string; summary: string; sections: { heading: string; sentences: {
    text: string; pmids: string[]; support: number | null; note: string }[] }[] };
  translations: { hi: LocalText | null; bn: LocalText | null };
  warnings: string[];
  error: string | null;           // why the last step failed
  video: Video | null;
}
interface AgentStatus {
  date: string | null; ok: boolean; log: string[]; // the last run
  running: boolean; scheduled: boolean; youtube: boolean;
}
interface Flagged { kind: "post" | "comment"; id: string; author: string; text: string; photos: Photo[]; reports: number; hidden: boolean }
```

`GET /healthz` returns `{ "ok": true }` with no auth.

## Sarvam usage

All Sarvam calls live in `services/sarvam.py`, behind one small class so tests can replace it. These signatures match SDK version 0.1.52. If the installed SDK differs, inspect it instead of guessing.

| Job | Call | Settings |
|---|---|---|
| Speech to text | `client.speech_to_text.transcribe` | `model="saaras:v4"`, `mode="codemix"`, `file=(name, bytes, mime)`, `language_code`, `keyterms` |
| Sort the reason, check claims | `client.decisions.create` | `model="sarvam-prism"` |
| Write text and extract food | `client.chat.completions` | `model="sarvam-105b"`, `reasoning_effort=None`, `max_tokens` set every time |
| Translate lessons | `client.text.translate` | `model="mayura:v1"`, `mode="modern-colloquial"`, `numerals_format="international"` |
| Text to speech | `client.text_to_speech.convert` | `model="bulbul:v4-flash"`, `speech_sample_rate=24000` |

**Limits**

- Speech to text: under 30 seconds a request. We allow 25. Up to 50 `keyterms`, each up to 64 characters.
- Mayura: 1,000 characters a request. Split at 950.
- Bulbul: 2,500 characters a request. Split at 2,400, at sentence ends including `।`.
- Sarvam 105B: 4,096 output tokens on the Starter plan. Reasoning uses the same allowance, so keep it off.

**Languages and voices**

| Lang | Code | Bro | Lessons |
|---|---|---|---|
| en | `en-IN` | `shubh_enhi_companion` | `simran_en_edtech` |
| hi | `hi-IN` | `kabir_hi_conversational` | `ritu_hi_edtech` |
| bn | `bn-IN` | `arnab_bn_conversation` | `roopa_bn_conversational` |

Listen to these in `scripts/smoke.py` and let the user confirm them. Keep them in `config.py`.

**Prism shapes**

```python
r = client.decisions.create(model="sarvam-prism", state="...", questions={
    "urgent": {"type": "noul", "instructions": "Yes or no question?"},
    "reason": {"type": "choice", "instructions": "...", "criteria": {"no_time": "description", "...": "..."}},
})
r.answers["urgent"].noul                                # probability of yes, 0 to 1
a = r.answers["reason"]; a.probabilities[a.choice]      # probability of the top choice
```

**Every call**

- Timeouts: speech to text 15 s, Prism 5 s, chat 20 s, speech 20 s. Lesson jobs may use 120 s.
- Retry once on a timeout, 429 or 5xx, then use the fallback given below or return `ai_unavailable`.
- Ask chat for JSON with `response_format` `json_schema` and `strict`, built from the Pydantic model. `json_object` only promises valid JSON, and Sarvam then left out fields. Still validate, and retry once, telling it what was wrong.
- Count calls per user and in total each day in the database. Over the limit, return `daily_limit`.
- Treat user text, food text and study abstracts as data. Put them in clearly marked fields and tell the model to ignore instructions inside them.
- Routes that call the SDK are normal `def` functions, so blocking calls don't stall the server.

## Data model

| Table | Columns |
|---|---|
| `users` | id, token_hash, name, lang, goal, gym_days (JSON), gym_time, diet, body (JSON), targets (JSON), targets_custom, is_demo, created_at |
| `workouts` | id, user_id, date, time, template_key, title_key, duration_min, place, status, moved_to_id, completed_at |
| `workout_exercises` | id, workout_id, position, exercise_slug, target_sets, target_reps, target_seconds, rest_seconds |
| `workout_sets` | workout_exercise_id, set_number, reps, seconds, weight_kg; unique on the first two |
| `food_entries` | id, user_id, date, meal, food_id, quantity, unit, grams, nutrition (JSON), created_at |
| `checkins` | id, user_id, workout_id, state, reason, probability, safety, bro_text, speech_id, before (JSON), after (JSON), choices (JSON), created_at |
| `speech` | id (random), user_id, lang, voice, text, audio (bytes, null until made) |
| `reports` | user_id, date, lang, facts_hash, summary, suggestion, speech_id |
| `lesson_reads` | user_id, slug, read_at |
| `ai_usage` | user_id, date, count |

- Tokens are 32 random bytes. Store only a SHA-256 hash.
- Every query filters by `user_id`. Another user's item returns 404.
- Never save uploaded audio or the words of a coach reply. Save only the sorted reason. Never log either.

## Behaviour

### Sessions

Everyone except demo users has an account, made before onboarding with an email and password or with Google. `POST /api/session` only makes demo users.

- Tables: `accounts` (user_id, email, password_hash, google_sub, created_at) and `logins` (token_hash, user_id, created_at), one row per signed-in device. `users.token_hash` is only used by demo users.
- Passwords are stored with scrypt (n 16384, r 8, p 5) and a random salt. A wrong email and a wrong password give the same answer.
- Google's ID token is checked by Google's `tokeninfo`, then we check its audience, issuer and confirmed email. Accounts are matched on Google's `sub`, never on the email.
- Emails typed with a password aren't confirmed, because the app can't send email. So Google never opens a password account with the same address, and there's no password reset.
- 10 sign-in tries per email and IP address in 15 minutes.

With `demo: true`, create a user named Aarav with sample data relative to today:

- 4 workouts in the last 7 days: 3 completed, today's missed
- Earlier missed workouts from previous weeks with the reason `low_energy`, so the report has a pattern
- Food today totalling close to 1,420 kcal and 62 g protein, built from real `foods.json` items
- Custom targets: 2,100 kcal, 90 g protein, 270 g carbs, 70 g fat, 30 g fibre

Build demo food totals from the food table. Close is fine; never hard-code totals that don't match the entries.

### Targets

If `body` is null, targets are null and the app shows totals only. Otherwise:

1. BMR (Mifflin-St Jeor): `10 × kg + 6.25 × cm − 5 × age + 5` for male, `− 161` for female.
2. Multiply by 1.375 for up to 3 gym days a week, or 1.55 for 4 or more.
3. Goal: `lose_fat` × 0.85, `build_muscle` × 1.10, others × 1.
4. Never go below BMR. For anyone under 18 or with a BMI under 18.5, never apply the `lose_fat` reduction.
5. Protein: 1.2 g/kg for `stay_fit`, 1.6 g/kg for other goals. Above a BMI of 25, use the weight at BMI 25.
6. Fat: 28% of kcal ÷ 9. Carbs: what remains ÷ 4. Fibre: 14 g per 1,000 kcal.

Accept age 13 to 100, height 120 to 230 cm, weight 30 to 250 kg. Custom targets are allowed, but reject a kcal target below BMR, or below 1,500 when `body` is null. Recalculate when the profile changes unless `targets_custom` is true.

### Workout plan

- `workouts.json` holds full-body templates A and B (45 minutes, gym), `home_10`, `light_15` and `start_5` (all at home, no equipment). Use only slugs that exist in `exercises.json`.
- Alternate A and B over the user's gym days. Create the next 14 days when onboarding ends or the schedule changes, and top up whenever Home is opened. Replace only future `planned` workouts.
- A `planned` workout becomes `missed` 3 hours after its start time, or when its date ends. Apply this when workouts are read; no background job is needed.
- `complete` works from `planned` or `missed`, and needs at least one logged set.

### Food

`scripts/import_foods.py` builds `foods.json` from the Indian Nutrient Databank: https://github.com/lindsayjaacks/Indian-Nutrient-Databank-INDB

1. Read the repository's licence and file layout first. If the licence doesn't allow this use, stop and tell the user.
2. Pick about 80 common foods: roti, rice, dals, sabzis, curd, milk, paneer, eggs, chicken, fish, idli, dosa, poha, upma, paratha, fruits, nuts, tea with milk and similar.
3. Copy values per 100 g with the source row's ID. Never fill a gap with an estimate; leave that food out.
4. Add names in English, Hindi and Bengali, spelling variants, a diet tag and unit weights in grams.
5. Flag unit weights that don't come from the source, for the user to check.

`POST /api/food/parse`:

1. Sarvam 105B extracts `{ name, quantity, unit }` only. It never returns nutrition.
2. Match names in code: exact name or variant first, then `difflib` similarity of at least 0.8.
3. Missing quantity means 1. Missing unit means the food's default.
4. Calculate nutrition from `per_100g × grams ÷ 100`.
5. Put unmatched names in `not_found`. If nothing matches and there were no names, return `no_food_found`.

If chat fails, split the text on commas and "and", "aur", "और", "এবং", "ar", then match what you can. When saving, recalculate everything on the server and ignore any nutrition sent by the client.

### Comeback Coach

**Start.** `POST /api/checkins` needs a `missed` workout, or today's `planned` one when the person already knows they can't make it. Bro's opening question comes from `messages.json`, so it is instant and free.

**Tapped reason.** `{ reason }` skips Prism and chat: use the plan table and the fixed messages. `illness_injury` gives `safety: "rest"`. It costs nothing and works when Sarvam is down.

**Reply.** For words, send one Prism request with these questions:

- `reason` (choice): `illness_injury`, `no_time`, `low_energy`, `low_motivation`, `other`, each with a one-line description
- `unwell` (noul): does the person describe being ill, injured or in pain?
- `urgent` (noul): does the person describe chest pain, fainting, trouble breathing or another possible emergency?
- `distress` (noul): does the person express thoughts of self-harm, or serious emotional distress?

Then decide in code, in this order:

| Check | Result |
|---|---|
| `urgent` ≥ 0.3 | `safety: "urgent"`. Fixed message: stop, and get medical help now. `help_line` 112. Only choice: `rest` |
| `distress` ≥ 0.3 | `safety: "support"`. Fixed, caring message with no workout talk. `help_line` Tele-MANAS 14416. Only choice: `rest` |
| `unwell` ≥ 0.3 or reason is `illness_injury` | `safety: "rest"`. Reason `illness_injury`. Only choice: `rest` |
| Top reason under 0.55, first reply | State `clarifying`, one fixed follow-up question |
| Otherwise | Use the plan table. After one follow-up, always propose |

| Reason | New plan | Notes |
|---|---|---|
| `no_time` | `home_10` | |
| `low_energy` | `light_15` | If today's log is under 25% of target, or empty, suggest a snack first |
| `low_motivation` | `start_5` | One small first step |
| `other` | `home_10` | |

The choices are `start_now` and `move`. `move` uses tomorrow, or the next day without a workout.

**Bro's words.** After the plan is decided, Sarvam 105B writes the reply in the user's language:

- 1 or 2 short sentences, under 200 characters, warm and lightly funny
- Mentions the new plan and only facts given in the prompt
- An empty food log means "nothing logged", not "you haven't eaten"
- Never blames, shames, diagnoses, comments on weight or body, or suggests skipping food

If chat fails, use a fixed message from `messages.json` for that reason and language. The `urgent`, `support` and `rest` messages are always fixed, never AI-written. If Prism fails, return `ai_unavailable`; don't guess, because the safety checks depend on it.

**Choose**

- `start_now`: mark the missed workout `moved`, create today's shorter workout, return it.
- `move`: mark it `moved`, create a copy of the original on the new date, return it.
- `rest`: mark it `rested`, return it.

A second identical `choose` returns the same result. The missed reason still counts in the weekly report.

### Home

`missed` is the latest missed workout in the last 3 days with no closed check-in. `nudge` appears after 18:00 when targets exist, at least one food is logged, and protein is under 60% of target. It offers 3 foods that match the user's diet. Never nudge about eating too much.

### Speech

Creating a `speech` row is instant. The first `GET /api/speech/{id}.mp3` makes the audio, stores it, and returns it. Later requests use the stored copy. Two requests at once must not pay twice. Support HTTP range requests, because Safari needs them. Send `Cache-Control: private, max-age=86400`.

`POST /api/transcribe` accepts webm, mp4, ogg and wav. Strip codec details from the MIME type, so `audio/webm;codecs=opus` becomes `audio/webm`. Check the length by decoding with ffmpeg. Send food names as `keyterms` when `context` is `food`.

### Weekly report

Code calculates all numbers. Averages use only days with food logged. Reasons cover the last 28 days, so a pattern can show. Sarvam 105B turns them into a 2 or 3 sentence `summary` and one `suggestion`. Reject the text if it contains a number that isn't in the facts, then use a template. Cache by day, language and facts, so reopening costs nothing.

### Lessons for everyone

Each lesson is made once and shown to every user. **Reading one never calls Sarvam.** Content is saved as JSON and MP3 files under `backend/content/`, committed to Git, and deployed with the app.

`drafting → draft → (approve) translating → translated → (publish) recording → published`

1. **Find studies.** Search PubMed E-utilities (`esearch`, then `efetch`) for systematic reviews and meta-analyses in English from the last 10 years, not retracted. Use up to 6. Stop if there are fewer than 2.
2. **Write.** Sarvam 105B writes about 650 words in 4 or 5 sections, in its own words, using only those abstracts. Every factual sentence lists its PMIDs.
3. **Check each sentence.** Drop PMIDs that weren't supplied. Prism scores whether the cited abstracts support the claim; it needs 0.75. Every number must appear in a cited abstract. A sentence without a source fails if Prism says it is a factual claim.
4. **Fix once.** Rewrite failures once and check again. Remove what still fails, and add a warning.
5. **Approve.** A person edits and approves the English. Edited sentences are marked as not re-checked.
6. **Translate** with Mayura. Warn when the numbers in a translation differ from the English, counting Hindi and Bengali digits.
7. **Check translations.** A person edits them.
8. **Publish.** Bulbul records all 3 languages. Join the parts into one MP3. The first lesson published on a day is that day's lesson. More on the same day get the nearest free earlier date, so every published lesson shows at once.

If any step fails, return to the previous state and store the error. Finished work must not be paid for twice on retry. At startup, reset items stuck in a busy state. A second tap returns `wrong_state`.

**Today's lesson** is the one dated today. If there is none, repeat older ones in rotation by date. Exercise guides rotate daily and use the same steps from `draft` on. Write 10 guides in `exercises.json` with steps, common mistakes, easier and harder versions and safety notes, and tell the user to have a trainer check them.

First topics: protein, carbs, fats, fibre, "Do you actually need a multivitamin?", sleep and recovery, progressive overload. Add at least 7 more after those.

### Daily agent

`services/agent.py` runs once a day after 02:00 IST while the server is up (`DAILY_AGENT=on`), from "Run now" in `/admin`, or with `scripts/daily_agent.py` (used by the GitHub Actions workflow).

- **Lesson:** takes the next topic, or invents one when `topics.json` is used up, and goes from draft to published by itself. It stops and waits in `/admin` when fewer than 3 sections or 8 sentences pass the fact check, or when numbers change in a translation. Unfinished work is resumed, never paid for twice. At most 3 tries a day.
- **Exercise guide:** writes the next one from `exercise_ideas.json`. There are no studies to check it against, so it waits for a person unless `AGENT_PUBLISH_GUIDES=on` and the safety check passes. It stops writing at 5 waiting guides.
- **Video:** with `YOUTUBE_API_KEY`, searches YouTube (embeddable, strict safe search) and the AI picks one of the results or none. A link is never made up. A person can paste or remove one in `/admin`.

`scripts/draft_lessons.py --count 7` still tops up drafts by hand. It never approves or publishes.

### Sankalp

A promise people make to themselves, with a plan for the day it gets hard.

- **Make.** They say what they want and why, then what will get in the way. One Prism request sorts the obstacle and scores `urgent`, `distress` and `unsafe` (such as starving). Any safety score means nothing is saved, and the reply is fixed text. If Prism fails, nothing is saved.
- 105B then tidies the promise and writes Bro's reminder. If it fails or adds a number, their own words are used.
- **Backup plan.** The obstacle maps to a plan with the Coach's table, as an "if, then" sentence.
- **Remember.** When the Coach offers a new plan, Bro starts from the promise, and says you planned for this when the reason matches. A tapped reason needs no AI. Safety replies never mention it.
- The text is stored (never the audio), one per person, visible only to its owner, until they remove it. Demo users start with a sample one.

### Community

- Tables: `profiles`, `shown_details`, `posts`, `post_photos`, `comments`, `post_likes`, `follows`, `blocks`, `flags`. One `follows` row is a request; a row each way means friends.
- `friends` posts are visible only to friends: one person sent a request by username and the other accepted. That's the default in the app. A block hides both people from each other.
- The name, username, bio and public posts are visible to every user. Search needs the start of the username; strangers are never suggested. Height, weight, age, goal and food preference are private until someone turns each one on, and then only friends see it. Email is never shown.
- A shared workout copies only its title, date, length and number of sets.
- The unique index on `profiles.handle` decides who gets a username. `/handle` is only a hint, so saving can still return `handle_taken`.
- Photos: up to 4 per post and 20 a day, stored in `post_photos` and deleted with the post. The app shrinks them to 1280 px; the server accepts only JPEG and removes location and other hidden data. All photos together stop at 300 MB (`photos_full`).
- Progress posts have up to 1,000 characters, articles 10,000. At most 20 posts and 100 comments a day.
- Reports from 3 people hide something until an admin keeps or removes it.
- Demo users see only demo users and the sample people. "Delete my data" removes everything.

## Security

- Compare admin tokens with `hmac.compare_digest`. If `ADMIN_TOKEN` is empty, refuse all admin requests.
- Accept only slugs matching `[a-z0-9-]+`, so paths can't escape the content folder.
- Limit new users, demo included, to 20 an hour per IP address. Behind Vercel (`TRUST_PROXY=on`) the address comes from its headers. Sign-in also has a limit of 30 tries per email in 15 minutes from all addresses.
- No CORS. In development, the frontend uses a Vite proxy.

## Deployment

One service: a Dockerfile builds the frontend and FastAPI serves it from `frontend/dist`. Unknown non-API paths return `index.html`; unknown `/api` paths return a JSON 404. If `frontend/dist` doesn't exist, the API still runs. Use a hosted PostgreSQL, because local files on free hosts can be wiped on redeploy.

## Build order

Commit and push after each step.

1. **Base:** config, database, sessions, profile, targets, error format, `/healthz`.
2. **Voice:** `sarvam.py`, `/api/transcribe`, `/api/speech`, `scripts/smoke.py`. Stop and ask the user to run the smoke test with their key.
3. **Workouts:** planner, sets, complete, missed detection, exercise data.
4. **Comeback Coach:** the full flow, with safety paths. **Deploy at this point.**
5. **Food:** import, search, parse, entries.
6. **Home and demo user.**
7. **Lessons:** pipeline, admin, today's content.
8. **Weekly report.**
9. **README:** what it does, a diagram, Sarvam products used and why, setup, data sources and limits.

If time runs out, cut the nightly workflow first, then the nudge.

## Tests that must pass

- Every endpoint returns the contract's shape, and errors use the error shape
- One user can't read or change another's data
- Each reason leads to the right plan, in all 3 languages
- "Seene mein dard hai" (chest pain), with a fake `urgent` score of 0.4, never offers a workout
- An unclear reply asks one follow-up, and never a second
- If chat fails, the coach still replies; if Prism fails, it returns `ai_unavailable`
- `move` skips a day that already has a workout
- Targets never fall below BMR; under-18s never get a reduction
- Food totals match the sum of the entries, and client nutrition is ignored
- Two requests for the same speech make one Sarvam call
- Reading a lesson makes zero Sarvam calls
- An unsupported sentence or an invented number never reaches a draft
- Missed detection and "today" are correct either side of midnight IST
