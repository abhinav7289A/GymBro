# GymBro backend features

Taken from `backend.md`, in build order. Each feature is finished and tested before the next one starts.

| # | Feature | Status |
|---|---|---|
| 1 | Base | Built, 28 tests pass |
| 2 | Voice | Built, 34 tests pass; smoke test run by the user |
| 3 | Workouts | Built, 18 tests pass; checked on Neon |
| 4 | Comeback Coach | Built, 39 tests pass |
| 5 | Food | Built, 19 tests pass; 83 foods imported from INDB with credit |
| 6 | Home and demo user | Built with photos, 31 tests pass |
| 7 | Lessons and admin | Built, 21 tests pass |
| 8 | Weekly report | Built, 7 tests pass |
| 9 | README | Written; frontend and deployment sections still to add |
| 10 | Daily agent and videos | Built, 10 tests pass; real Sarvam writing and fact-check and real YouTube picks work; a full publish not yet confirmed |
| 11 | Community with friend requests | Built with photos, 31 tests pass |
| 13 | Sankalp: a spoken promise Bro brings back | Built, 10 tests pass; not yet tried with the real Sarvam |
| 12 | Accounts: email or Google, username in onboarding | Built, 9 tests pass; Google not yet tried with a real client ID |

All backend tests: 262 pass.

## Frontend

Every screen in `frontend.md` is built: Welcome, Onboarding, Home, Comeback Coach, Workout, Food, Learn, Progress, Community, Settings and Admin. Checked in Chrome on Windows by the browser tests in `frontend/e2e`, with a fake Sarvam.

Still to do: deploy, test on a real Android phone and iPhone with the real Sarvam, have fluent speakers check the Hindi and Bengali, and publish the first lessons and guides.

If time runs out, cut the nightly lesson workflow first, then the protein nudge.

---

## 1. Base

**Builds:** config and `.env` loading, the database and all tables, error format, sessions, profile, daily targets, `/healthz`.

**Endpoints:** `POST /api/session`, `GET /api/me`, `PATCH /api/me`, `DELETE /api/me`, `GET /api/languages`, `GET /healthz`

**Rules:**
- No passwords. A session creates a user and returns a token of 32 random bytes. Only its SHA-256 hash is stored.
- Every error uses `{ "error": { "code", "message", "retryable" } }`, including validation errors and unknown `/api` paths.
- Targets use Mifflin-St Jeor, an activity factor and a goal factor. They never fall below BMR, and there's no fat-loss reduction for anyone under 18 or with a BMI under 18.5. Protein is capped at the weight for a BMI of 25.
- Custom targets are allowed, but a kcal target below BMR, or below 1,500 without body details, is rejected.
- At most 20 new sessions an hour per IP address.

**Tests:** endpoint shapes, error shape, one user can't touch another's data, target maths.

## 2. Voice

**Builds:** `services/sarvam.py` (one replaceable class, with timeouts, one retry and daily AI limits), `POST /api/transcribe`, `GET /api/speech/{id}.mp3`, `scripts/smoke.py`.

**Rules:**
- Accepts webm, mp4, ogg and wav, up to 25 seconds and 5 MB, with the length checked by decoding with ffmpeg.
- Speech audio is made on its first request and then stored. Two requests at the same moment make only one Sarvam call. Supports range requests, for Safari.
- Uploaded audio is never saved or logged.

**Tests:** two requests for the same speech make one Sarvam call. Then the user runs the smoke test with the real key and confirms the voices.

## 3. Workouts

**Builds:** `workouts.json` (templates A, B, `home_10`, `light_15`, `start_5`), `exercises.json`, the planner, set logging, completing a workout, missed detection.

**Endpoints:** `GET /api/workouts`, `GET /api/workouts/{id}`, `PUT .../sets/{set_number}`, `POST .../complete`

**Rules:**
- Templates A and B alternate over the user's gym days, 14 days ahead, topped up when Home opens. Only future `planned` workouts are replaced.
- A workout becomes `missed` 3 hours after its start time, or when its date ends. This is checked when workouts are read.
- `complete` works from `planned` or `missed` and needs at least one logged set.

**Tests:** missed detection and "today" are correct on both sides of midnight IST.

## 4. Comeback Coach

**Builds:** check-ins: start, reply, choose.

**Endpoints:** `POST /api/checkins`, `POST /api/checkins/{id}/reply`, `POST /api/checkins/{id}/choose`

**Rules:**
- The opening question comes from `messages.json`, so it's instant and free.
- Each reply sends one Prism request for `reason`, `unwell`, `urgent` and `distress`. Code then decides, in this order:
  - urgent: call 112, and the only choice is rest
  - distress: Tele-MANAS 14416, and the only choice is rest
  - unwell: the only choice is rest
  - unclear: one follow-up question, never a second
  - otherwise: a plan
- Plans: `no_time` and `other` get `home_10`, `low_energy` gets `light_15` (with a snack tip if little food is logged), `low_motivation` gets `start_5`.
- Bro's reply is written by Sarvam 105B, with a fixed fallback. Safety messages are always fixed. If Prism fails, the reply returns `ai_unavailable`.
- Choices: `start_now` makes a shorter workout today, `move` moves it to the next free day, `rest` rests it. Choosing the same thing twice returns the same result.
- The words of a reply are never stored, only the reason.

**Tests:** each reason leads to the right plan in all 3 languages; chest pain never offers a workout; at most one follow-up; the chat and Prism fallbacks; `move` skips busy days. **Deploy after this feature.**

## 5. Food

**Builds:** `scripts/import_foods.py` (about 80 foods from the Indian Nutrient Databank, after checking its licence), search, parse and entries.

**Endpoints:** `POST /api/food/parse`, `GET /api/food/search`, `GET /api/food/days/{date}`, `POST`/`PATCH`/`DELETE /api/food/entries`

**Rules:**
- The AI extracts only name, quantity and unit. Code matches names and calculates nutrition, and recalculates on save.
- Nutrition values are never invented.

**Tests:** totals equal the sum of the entries, and nutrition sent by the client is ignored.

## 6. Home and demo user

**Builds:** `GET /api/home` (greeting, today's workout, food, the missed-workout card, the protein nudge) and the demo user Aarav with sample data relative to today.

**Tests:** demo food totals come from real entries, close to 1,420 kcal and 62 g protein.

## 7. Lessons and admin

**Builds:** PubMed search, then draft, check each sentence, approve, translate, record and publish. Also today's lesson, 10 exercise guides, the admin endpoints and `scripts/draft_lessons.py`.

**Rules:**
- Reading a lesson never calls Sarvam.
- Each sentence is checked by Prism (score of at least 0.75), and every number must appear in a cited abstract.

**Tests:** reading makes zero Sarvam calls; unsupported sentences and invented numbers never reach a draft.

## 8. Weekly report

**Builds:** `GET /api/report`.

**Rules:**
- Code calculates every number. Sarvam writes the summary, and the text is rejected if it contains a number that isn't in the facts.
- Reports are cached by day, language and facts.

## 9. README

What GymBro does, a diagram, which Sarvam products are used and why, setup commands for PowerShell, data sources and limits.
