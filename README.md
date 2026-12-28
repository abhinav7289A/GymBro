# GymBro

A mobile-first fitness companion for people in India, in **English, Hindi and Bengali**. GymBro tracks workouts and food, gives everyone one short research-backed lesson a day, and sends a weekly report.

Its main feature is the **Comeback Coach**. When you miss a workout, Bro, a small lime kettlebell, asks what happened. You answer by voice or text in your own language, and Bro offers a plan that fits your day: a 10-minute home workout when you're short of time, an easy 15 minutes when you're tired, or 5 minutes just to get started. If you mention chest pain, feeling faint, being unwell or serious distress, Bro never pushes exercise. Instead you see a help line (112 or Tele-MANAS 14416) and the only choice offered is rest.

Built for the Sarvam Year-End Hackathon, "Hit the Gym" track.

## How it works

```mermaid
flowchart LR
  U[Phone browser] -->|voice or text| FE[React app]
  FE -->|/api| BE[FastAPI]
  BE --> DB[(PostgreSQL / SQLite)]
  BE -->|speech to text| STT[Saaras v4]
  BE -->|reason + safety scores| P[Sarvam Prism]
  BE -->|Bro's reply, food names, report| C[Sarvam 105B]
  BE -->|Bro's voice, lesson audio| T[Bulbul v4]
  BE -->|lesson translation| M[Mayura]
  BE -->|studies| PM[PubMed]
  BE --> F[(content/ JSON + MP3)]
```

A missed workout goes through the Comeback Coach like this:

1. Bro asks a fixed question. It's instant and costs nothing.
2. You answer. Saaras v4 turns speech into text (`codemix` mode, so Hinglish works).
3. One Prism request scores the reason (no time, low energy, low motivation, ill or injured, or other) and three yes/no safety questions.
4. Code applies the rules, safety first, and picks a plan. An unclear answer gets exactly one follow-up question.
5. Sarvam 105B writes a short, warm reply that mentions the new plan. Safety replies are always fixed text, never written by AI.
6. You choose: start now, move it to the next free day, or rest. Only the sorted reason is stored, never your words.

**Sankalp** (संकल्प, a resolution) makes this personal. You tell Bro what you want this year, why it matters and what will probably stop you. Prism checks it's safe and matches the obstacle to a backup plan, and 105B tidies your words. When that hard day comes, Bro reminds you of your own reason and of the plan you already made. This is the one thing you say that GymBro saves, and you can remove it any time.

## Sarvam products used, and why

| Product | Used for | Why |
|---|---|---|
| **Saaras v4** (speech to text) | Coach replies and food logging by voice | `codemix` keeps English words like "gym" in Latin script and Indian words in their own script, which matches how people speak. Food names are sent as `keyterms`. |
| **Sarvam Prism** (decisions) | The reason for a missed workout, safety checks, fact-checking lesson sentences | It returns calibrated probabilities rather than text, so the safety rules can use exact thresholds (urgent ≥ 0.3) with nothing to parse. |
| **Sarvam 105B** (chat) | Bro's replies, pulling food names out of free text, weekly report wording, lesson drafts | Writes naturally in all three languages. Code calculates every number; replies containing numbers that aren't in the facts are rejected. |
| **Mayura** (translate) | Lessons into Hindi and Bengali | `modern-colloquial` mode gives a spoken style, not a formal one. |
| **Bulbul v4** (text to speech) | Bro's voice and lesson audio | Natural Indian voices in each language. Audio is made once and stored. |

Reading a lesson never calls Sarvam: lessons are made once, reviewed by a person, and served from files.

## Run it locally (Windows PowerShell)

You need Python 3.11 or newer.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1      # if blocked: Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
python -m pip install -r requirements.txt
Copy-Item .env.example .env       # then fill in SARVAM_API_KEY and ADMIN_TOKEN
uvicorn app.main:app --reload --port 8000
```

The API docs are at http://localhost:8000/api/docs.

In a second terminal, start the frontend (Node 18 or newer), then open http://localhost:5173:

```powershell
cd frontend
npm install
npm run dev
```

After `npm run build`, the backend also serves the finished app itself, at http://localhost:8000. Restart it after the first build.

| Frontend command | What it does |
|---|---|
| `npm test` | Logic and language file tests. |
| `npm run build`, then `npm run e2e` | Browser tests of the built app in Chrome, against the real backend with a fake Sarvam and a throwaway database. |

| Command | What it does |
|---|---|
| `python -m pytest -q` | All tests. They use a fake Sarvam client and an in-memory database, so they never call Sarvam. |
| `python scripts/smoke.py` | Real calls to each Sarvam product, with sample MP3 files to listen to. |
| `python scripts/import_foods.py` | Rebuilds `app/data/foods.json` from the Indian Nutrient Databank. |
| `python scripts/draft_lessons.py --count 7` | Drafts lessons until 7 are waiting for review. It never approves or publishes. |

### Environment

| Name | Required | Purpose |
|---|---|---|
| `SARVAM_API_KEY` | yes | Sarvam access |
| `ADMIN_TOKEN` | yes | Long random text for `/admin`. If empty, admin is off. |
| `DATABASE_URL` | no | Default `sqlite:///./gymbro.db`. Use hosted PostgreSQL in production. |
| `AI_CALLS_PER_USER` | no | Daily AI calls per user, default 40 |
| `AI_CALLS_TOTAL` | no | Daily AI calls for the whole app, default 1000 |
| `NCBI_EMAIL` | no | Contact address sent to PubMed |

## Daily agent

Each day the agent writes one lesson and one exercise guide, and finds a YouTube tutorial for them. Turn it on in `backend/.env`, then restart the backend:

| Name | What it does |
|---|---|
| `DAILY_AGENT=on` | Runs every day after 2 am while the server is up. It uses Sarvam credits. |
| `YOUTUBE_API_KEY` | Finds videos. Free: in Google Cloud Console, enable YouTube Data API v3 and create an API key. Without it, paste links in `/admin`. |
| `AGENT_PUBLISH_GUIDES=on` | Publishes AI-written exercise guides without a person. Off by default, because no studies back them. |

To run it once, use "Run now" in `/admin` or `python scripts/daily_agent.py`. Lessons are published only if every check passes; the rest wait in `/admin`.

## Accounts

People make an account with an email and password, or with Google, and then choose a name and username. The demo needs no account.

To turn on Google: in Google Cloud Console, create an OAuth client ID of type "Web application". Under "Authorized JavaScript origins" add `http://localhost`, `http://localhost:5173`, `http://localhost:8000` and your live address. Put the client ID in `backend/.env` as `GOOGLE_CLIENT_ID` and restart the backend. No client secret is needed. Without it, the Google button is hidden.

The app can't send email, so it doesn't confirm addresses or reset passwords.

## Community

People send friend requests by username, and share progress posts and articles with likes, comments and links. Posts go to friends unless the writer picks everyone. Height, weight, age, goal and food preference stay private unless someone shows them to friends. Reports from 3 people hide a post until an admin decides in `/admin`.

## Making lessons by hand

1. **Draft.** Find up to 6 systematic reviews and meta-analyses on PubMed from the last 10 years, then have Sarvam 105B write about 650 words, citing PMIDs for every factual sentence.
2. **Check.** Prism scores whether the cited abstracts support each claim (it needs 0.75), and every number must appear in a cited abstract. Failing sentences are rewritten once, and anything that still fails is removed with a warning.
3. **Review.** A person edits and approves the English in `/admin`.
4. **Translate and publish.** Mayura translates into Hindi and Bengali, and the app warns if numbers change. A person reviews the translations, then Bulbul records all three languages.

The 10 exercise guides in `app/data/exercises.json` follow the same review steps. **Have a qualified trainer check them before publishing.**

## Deploying

The backend runs on Modal as one always-on container, with users in Neon (PostgreSQL) and lessons on a Modal Volume. The frontend is on Vercel, which passes `/api` on to Modal, so the browser sees one site and needs no CORS. In PowerShell, from this folder:

**Backend**

1. `backend\.venv\Scripts\python.exe -m pip install modal python-dotenv`
2. In `backend/.env`, set `DATABASE_URL` to the Neon address. `REGION` in `modal_app.py` must be near it.
3. `backend\.venv\Scripts\modal.exe secret create gymbro --from-dotenv backend\.env --force`
4. `$env:PYTHONUTF8 = "1"; backend\.venv\Scripts\modal.exe deploy modal_app.py`

**Frontend**

1. Put the Modal address in `frontend/vercel.json`, in place of `https://YOUR-NAME--gymbro-api.ap-south.modal.run`.
2. `cd frontend; npx vercel --prod`

After changing `.env`, repeat backend steps 3 and 4. Each backend deploy also copies lessons and guides that are further along on the laptop than on the server. It never replaces ones already published there. For Google sign-in, add the Vercel address to the authorized JavaScript origins.

After adding or updating a package, refresh `backend/requirements.lock.txt`, which is what the server installs.

## Data sources and credits

- **Food values:** the [Indian Nutrient Databank (INDB)](https://github.com/lindsayjaacks/Indian-Nutrient-Databank-INDB-) by Lindsay Jaacks and colleagues. Dishes come from INDB's recipe table; basics such as curd, banana, peanuts and ghee come from the UK CoFID 2021 and USDA FoodData Central rows included in the INDB repository. Each food keeps its source code. The INDB repository has no licence file, so it is used here for this non-commercial hackathon demo with credit to its authors.
- **Unit weights** marked as estimates (for example 1 katori = 150 g) are listed in `backend/app/data/foods_review.md` for checking.
- **Lessons** cite PubMed abstracts through NCBI E-utilities.
- **Help lines:** 112 (India emergency) and Tele-MANAS 14416 (national mental health line).

## Limits

- All nutrition values are estimates. Plain milk isn't in the source data, so it isn't in the food list.
- GymBro gives general information, not medical advice.
- Hindi and Bengali text should be checked by fluent speakers.
- The speech lock that stops paying twice for the same audio works within one server process, so run a single instance.
- Speech to text accepts up to 25 seconds per recording.
