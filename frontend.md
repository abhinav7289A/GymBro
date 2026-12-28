# GymBro frontend specification

Instructions for Claude Code. Build the frontend described here against the finished backend in `backend.md`. The design direction below is approved.

## Product

GymBro is a mobile-first, multilingual fitness companion for people in India. It tracks workouts and food, gives one short lesson a day, and reports weekly. Its main feature is the **Comeback Coach**: when the user misses a workout, a companion called Bro asks what happened, listens, and changes the plan. Give that screen the most care.

## Rules for Claude Code

1. Follow the API contract exactly. If it seems wrong, stop and ask.
2. All user-visible text comes from the language files. No hard-coded strings.
3. Don't calculate nutrition, targets or dates of workouts in the browser. The backend decides.
4. Render API text as text, never as HTML.
5. Don't add screens, features or libraries that this file doesn't ask for.

## Stack

- React, TypeScript (strict), Vite
- React Router, TanStack Query
- Plain CSS with the variables below. No component library.
- `@fontsource` packages for fonts, `lucide-react` for icons
- Vitest for logic, Playwright for the main flows

```
frontend/src/
  api/         types.ts (copied from the contract)  client.ts  queries.ts
  components/  Bro.tsx MicButton.tsx AudioPlayer.tsx MacroBar.tsx PlanCard.tsx Nav.tsx States.tsx ...
  hooks/       useRecorder.ts
  i18n/        en.json hi.json bn.json index.ts
  pages/       one file per screen
  styles/      tokens.css base.css
```

In development, Vite proxies `/api` and `/healthz` to `http://localhost:8000`.

## Design system

Minimal, warm and calm. Plenty of space, one main action per screen, short text. Flat surfaces with thin borders. No gradients, glass effects, heavy shadows, stock photos or emoji icons.

```css
:root {
  --bg: #F7F7F2;  --card: #FFFFFF;  --ink: #16181D;  --soft: #5E636E;  --line: #E2E2DA;
  --lime: #C6F135;  --on-lime: #16181D;
  --protein: #3D5AFE;  --carbs: #F5A524;  --fat: #FF6B4A;
  --radius: 20px;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #111317;  --card: #1B1E24;  --ink: #F3F3EE;  --soft: #A7ACB7;  --line: #2E323B;
    --protein: #8C9EFF;
  }
}
```

- Primary buttons use `--ink` with `--bg` text. Lime is only for progress, Bro and the microphone, always with dark text or icons on it.
- Macro colours are for bars and dots, not for text. Always show the name and number too.
- Spacing: 4, 8, 12, 16, 24, 32, 48. Page padding 20px. Tap targets at least 44px.
- Headings and numbers: Bricolage Grotesque, falling back to Noto Sans for Hindi and Bengali. Body: Noto Sans, Noto Sans Devanagari, Noto Sans Bengali.
- Sizes: 32, 24, 20, 16, and 14 for small labels. Body line height 1.6, headings 1.3, so Indian scripts aren't clipped. No letter spacing or all-capitals.
- Layouts must work from 320px wide with text 40% longer than English.

### Bro

An original character: a small, round, lime kettlebell with a simple face, tiny arms and legs, and a handle that tilts with emotion. Draw it as one inline SVG component. It must be readable at 48px. Don't base it on any existing mascot.

```ts
<Bro state="idle" | "listening" | "thinking" | "talking" | "celebrating" | "concerned" size={48 | 96 | 200} />
```

| State | Look |
|---|---|
| idle | Slow breathing, occasional blink |
| listening | Leans in, handle tilts, eyes wide |
| thinking | Looks up, one hand near the face |
| talking | Mouth moves while audio plays |
| celebrating | One small jump, arms up |
| concerned | Handle lowered, soft eyes |

With `prefers-reduced-motion`, show still poses. Bro is decorative, so use `aria-hidden` and put his words in real text.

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

## App behaviour

**Session.** Keep the token in `localStorage`, with a safe fallback if storage is blocked. On `unauthorized`, clear it and go to Welcome. After sign-in, `onboarded: false` goes to onboarding.

**Language.** Use `user.lang`, and set `<html lang>`. Changing it sends `PATCH /api/me`, then refetches everything. Format dates and numbers with `Intl` for `en-IN`, `hi-IN` or `bn-IN`, with Western digits (`numberingSystem: "latn"`).

**Data.** Use TanStack Query. After a change, use the returned object to update the cache, then refetch Home and Report. Disable a button while its request runs.

**Errors.** Map `error.code` to translated text. Show "Try again" only when `retryable` is true or the network failed. Never clear what the user typed or said.

**Demo.** When `user.is_demo` is true, show a small "Sample data" label.

### Recording

`useRecorder` returns `{ state, start, stop, cancel, blob, error }`.

- Tap to start, tap to stop. Stop automatically at 25 seconds and show the time left from 20.
- Use the first type `MediaRecorder` supports: `audio/webm;codecs=opus`, then `audio/mp4`.
- Release the microphone after every recording, and when leaving the screen.
- Handle permission denied, no microphone and unsupported browser. Each explains what to do and offers typing.
- Typing is always available beside the microphone.
- Microphones need HTTPS, except on localhost.

### Audio

One player for the whole app: starting one sound stops any other. Browsers may block automatic play, so if `play()` is refused, show a clear play button and carry on. Bro's text always shows at once and never waits for audio. If audio fails, hide the player and keep the text.

## Screens

| Route | Screen | Endpoints |
|---|---|---|
| `/welcome` | Welcome | `POST /session` for the demo |
| `/account` | Make an account or sign in (`?mode=signin`) | account endpoints |
| `/onboarding` | Setup | `PUT /community/me`, `PATCH /me`, `PUT /community/me/show` |
| `/` | Home | `GET /home` |
| `/coach/:workoutId` | Comeback Coach | `POST /checkins`, `/transcribe`, `/reply`, `/choose` |
| `/workout/:id` | Workout | `GET /workouts/{id}`, set and complete endpoints |
| `/food` | Food log | food endpoints, `POST /transcribe` |
| `/learn` | Today's lesson and past lessons | content endpoints |
| `/learn/:kind/:slug` | Lesson or exercise guide | content endpoints |
| `/progress` | Weekly report | `GET /report` |
| `/settings` | Settings | `PATCH /me`, `DELETE /me` |
| `/community`, `/community/:handle`, `/community/post/:id` | Community | community endpoints |
| `/admin` | Content review, daily agent, reports | admin endpoints |

**Navigation.** Bottom bar: Home, Food, raised centre microphone, Learn, Community. Home links to Progress; the sidebar shows it too. The microphone opens Food and starts listening. From 1024px, use a left sidebar instead. Hide navigation in onboarding, the Coach and an active workout.

### 1. Welcome

Bro, one line about the app, a language choice shown in each language's own script, "Get started" and "Try the demo". The demo must reach Home in one tap.

### 2. Onboarding

One question per screen, with progress and Back:

1. Goal
2. Gym days (at least one)
3. Gym time
4. Food preference
5. Age, sex, height and weight. **Optional**, with a clear Skip. Explain that it is used only to estimate daily targets.

Save after each step, so a refresh continues where the user left off.

### 3. Home

Order: greeting with small Bro, missed-workout card if `missed` is set, today's workout, food progress, `nudge` if set, today's lesson. The missed card is calm and opens the Coach: "Yesterday didn't happen. Want to sort it out?" Without targets, show totals only, with a link to add details. Without a workout today, say it's a rest day.

At 1440px, use two columns with a maximum content width of 1120px.

### 4. Comeback Coach

Full screen, large Bro, no navigation, with a close button.

| Step | Bro | What the user sees | Moves on when |
|---|---|---|---|
| Asking | talking | Bro's question, microphone, "Type instead" | User records or types |
| Listening | listening | Sound level, timer, Stop and Cancel | Recording stops |
| Hearing | thinking | "Got it, writing that down" | `/transcribe` returns |
| Confirming | idle | The transcript in an editable box, Send and "Say it again" | User taps Send |
| Thinking | thinking | The user's words stay visible | `/reply` returns |
| Follow-up | talking | Bro's question, then back to Listening | State was `clarifying` |
| Proposal | talking | Reply, before-and-after plan card, choices | User chooses |
| Done | celebrating | Short confirmation | `start_now` opens the workout; others go Home |

- The plan card shows the old plan muted and the new one highlighted, for example "45 min, gym" to "10 min, home". Animate the change once. This is the key moment in the demo.
- Build the buttons from `choices`; show the date for `move`.
- `safety: "rest"`: Bro is concerned. No plan card and no push to exercise.
- `safety: "urgent"` or `"support"`: Bro is concerned and still. Show the message and a large call button using `help_line` with a `tel:` link. No jokes, celebration or workout content. After `rest`, go Home without celebrating.
- After an error, keep the transcript and offer to send again.

### 5. Workout

One exercise at a time: name, target, last time's result, large plus and minus buttons for reps, seconds or weight, and "Log set". Then a rest timer with Skip. Each set saves at once, so a refresh loses nothing. The timer uses the clock, so it stays right when the phone locks. A link opens the exercise guide. Finish shows celebrating Bro.

### 6. Food

Today's totals and entries grouped by meal, with arrows to other days. Adding food: speak or type, then a review list before saving. Each item has quantity, unit, nutrition, a way to swap it for an `alternative`, and Remove. While the user edits a quantity on the review list, scale `per_100g` for a live preview; the saved values always come from the backend. Items in `not_found` are listed with a search box. Suggest a meal by time of day. Label all values as estimates.

### 7. Learn

Today's lesson: title, reading time, audio player, sections and sources that open PubMed. Then past lessons and an Exercises tab. Mark a lesson read at 80% scrolled or listened. End every lesson and guide with "General information, not medical advice."

### 8. Progress

Workouts completed, a 7-day strip, average nutrition against targets, the most common reason for missing workouts over the last 28 days, one suggestion, and "Hear it from Bro". Days with nothing logged show as "not logged", never as zero. Make charts with plain HTML and CSS.

### 9. Settings

Language, gym days and time, goal, food preference, body details, targets and "Delete my data" with a confirmation.

### 10. Admin

Plain and functional, in English. Ask for the token and keep it in memory only. List items by status, draft a topic, edit English sentences with their support score and PubMed links, approve, edit translations beside the English, publish, and listen. Show warnings and errors clearly. Refresh every 3 seconds while an item is busy, without losing unsaved edits.

### 11. Community

`/community` has tabs for Friends, Discover and People (requests, search by username, friends); `/community/:handle` is a person and `/community/post/:id` a post with its comments. The username is chosen in onboarding. The composer makes a progress post or an article, can add a completed workout, and always shows who will see it, starting at Friends. Like, comment, share a link (public posts only), report, block. A shared link still opens after a new person has signed up.

## Writing style

Short, friendly and plain. Hindi and Bengali should sound spoken, not formal; keep common words such as "workout" and "protein" in the local script. Never use guilt, body shaming, "cheat day", before-and-after bodies or extreme dieting messages. Have a fluent speaker check the Bengali.

## Accessibility

- Text contrast of at least 4.5:1, visible focus, full keyboard use
- Announce recording, transcript, Bro's reply and errors with `aria-live`
- Never rely on colour alone
- Respect reduced motion and dark mode
- Works at 200% zoom

Every screen has loading, empty, error and offline states. Use calm placeholders, not spinners that block the whole page.

## Build order

Commit and push after each step.

1. Styles, fonts, language files, API client, session, navigation
2. Bro in all 6 states. Stop and show the user.
3. Welcome, demo and Home
4. Comeback Coach. **Deploy and test on a real phone here.**
5. Workout
6. Food
7. Learn and Admin
8. Progress
9. Onboarding and Settings
10. Desktop layout, dark mode and final checks

If time runs out, cut dark mode first, then the desktop layout beyond a centred column.

## Checks before finishing

- The demo path works without a refresh: Welcome, demo, Home, Coach, spoken reply, new plan, start workout
- The same path works by typing with the microphone blocked
- Tested in Chrome on Android and Safari on iPhone, or the untested one is reported
- All 3 languages have the same keys, and no text is cut off at 320px
- Safety replies never show workout buttons or celebration
- `npm run build` passes with no type errors
- No API key or admin token is in the built files
