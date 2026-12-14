# Hackathon Radar

Hackathon Radar helps VIT Vellore students find upcoming hackathons, CTFs, and tech events. It collects live listings from six sources, merges duplicates, checks eligibility and registration, and ranks events against a student's interests and preferences. The dashboard shows the reasons behind each result and links back to the original sources.

Built for **TinyFish × GDG Build Day, Bounty 3**.

- [Quick start](#quick-start)
- [How the pipeline works](#how-the-pipeline-works)
- [Sources](#sources)
- [API reference](#api-reference)
- [Repository layout](#repository-layout)
- [Tests and demo run](#tests-and-demo-run)
- [Known limitations](#known-limitations)

## Quick start

You need **Python 3.11+**, **Node.js 20 or 22**, Yarn Classic, and a TinyFish API key. Add a Gemini API key for Luma detail extraction and the model-assisted eligibility pass. Add a Resend API key to sign in to the dashboard.

For a new checkout:

```bash
git clone https://github.com/Ahamed-2008/hackathon_radar.git
cd hackathon_radar
```

### 1. Start the FastAPI backend

From the repository root, in the first terminal:

```bash
cd core
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
```

Edit `core/.env` before starting the server. The template in [core/.env.example](core/.env.example) lists the available settings.

| Variable | Purpose |
| --- | --- |
| `TINYFISH_API_KEY` | Required for live searches, page fetches, and registration checks. |
| `GEMINI_API_KEY` | Enables Luma detail extraction and the model-assisted eligibility pass. Rules still run without it. |
| `GEMINI_MODEL` | Model used for those Gemini calls. The environment template provides a value. |
| `ALLOW_AGENT_FALLBACK` | Leave `false` to keep paid TinyAgent calls disabled. |
| `CORS_ORIGINS` | Frontend origins allowed to call FastAPI. The defaults include `http://localhost:3000`. |
| `DEV_CACHE` | Set to `1` to enable the optional disk cache during development. |

```bash
uvicorn radar.api:app --reload
```

Open [FastAPI docs](http://localhost:8000/docs) or [the health endpoint](http://localhost:8000/api/health). Health reports whether the TinyFish and Gemini keys are present. It does not test whether the providers accept those keys.

### 2. Start the Next.js frontend

From the repository root, in a second terminal:

```bash
cd frontend
yarn install --frozen-lockfile
```

Create or edit `frontend/.env.local`:

```dotenv
NEXT_PUBLIC_RADAR_API_URL=http://localhost:8000
RADAR_AUTH_ORIGIN=http://localhost:3000
RESEND_API_KEY=
RADAR_AUTH_FROM="Hackathon Radar <onboarding@resend.dev>"
```

- Set `RESEND_API_KEY` to your sending key. The example sender delivers test codes to the email on your Resend account. For teammates and judges, use an address on a verified sender domain. See [Resend's sender guide](https://resend.com/docs/knowledge-base/403-error-resend-dev-domain).
- If you change the frontend host or port, update `RADAR_AUTH_ORIGIN` and the backend's `CORS_ORIGINS` to match the exact origin you open in the browser.
- Keep both environment files local. The repository ignores them.

```bash
yarn dev
```

Open [http://localhost:3000/login](http://localhost:3000/login), request an email code, and sign in. Enter your institution, year of study, team size, interests, preferred modes, optional location, and search window. Click **Find events** and watch the **Source activity** panel while the run completes.

## How the pipeline works

The browser sends a profile to FastAPI and receives a run ID. It listens to that run's server-sent events (SSE) for progress and then requests the final ranked results. Partial events in the stream report counts. Full event records arrive after the run is complete.

```mermaid
flowchart TD
    A[Student profile in Next.js] --> B[FastAPI starts a background run]
    B --> C[Discover and extract events from six sources]
    C --> D[Normalize dates and filter the time window]
    D --> E[Merge duplicate events and retain source links]
    E --> F[Evaluate eligibility and check supporting quotes]
    F --> G[Recheck candidate registration links]
    G --> H[Score and rank events]
    H --> I[Dashboard results, calendar, and exports]
    B -. Progress and call counts over SSE .-> A
```

| Stage | What happens |
| --- | --- |
| **1. Profile validation** | FastAPI validates the profile, including a year of study from 1 to 5, team size from 1 to 6, and at least one supported interest. The dashboard defaults to a 60-day window. |
| **2. Discovery and extraction** | Source adapters use TinyFish to search or fetch listings and map the responses into a common raw event format. The backend runs up to four source tasks at once, with a 60-second timeout for each collector. Source failures appear in the activity trace, and collection continues for the other sources. |
| **3. Normalization** | Source-specific date parsers convert timestamps to Indian Standard Time and standardize event modes and locations. The pipeline filters events using the requested window. It can retain candidates with incomplete dates and report missing fields as unstated. |
| **4. Deduplication** | The pipeline compares normalized titles and start dates. It uses a stricter name match when a start date is missing. Merged records retain the links from every source and use source priority to fill missing fields. |
| **5. Eligibility** | Rules check restrictions such as institution, year, team size, and invite-only status when stated. Gemini can assess remaining cases in batches of up to 20. The backend checks model-supplied quotes against the source text and labels unsupported cases `unclear`. The dashboard shows the eligibility reason and any verified quote. |
| **6. Registration verification** | TinyFetch reopens links for up to 40 candidates that could be open, ranked by preliminary score. The check bypasses the normal cache. An event can be marked `open` when the source indicates registration is open, the current date and deadline allow it, and the link check finds no closure marker. The other statuses are `opens_later`, `closed`, `cancelled`, and `unverified`. |
| **7. Ranking** | A deterministic score combines **interest (40)**, **urgency (25)**, **fit (20)**, and **prize (15)**. Fit considers mode, region, and team size. The API returns a score breakdown and explanation. Events labeled `not eligible` appear in a separate list with their reasons. |
| **8. Presentation and exports** | The dashboard shows list and calendar views, filters, registration information, source links, and the live tool trace. The backend can export CSV, JSON, and iCalendar or produce a plain-text digest for copying into WhatsApp. |

TinySearch and TinyFetch are the default discovery tools. The backend caches repeat requests within each run and tracks search calls, fetched URLs, agent calls, and paid calls. Registration rechecks deliberately bypass the cache. The app reads public pages and links students to registration pages.

## Sources

| Source | Collection method | Details |
| --- | --- | --- |
| **Devfolio** | TinyFetch on the public hackathons page | Reads open and upcoming cards. Some fields are missing from the listing page. |
| **Unstop** | TinyFetch on a public JSON endpoint | Pages through results and uses the registration flag. The endpoint is unofficial and its format may change. |
| **Luma** | TinySearch, TinyFetch, and Gemini | Searches for relevant events in India, restricts results to Luma domains, and extracts details from event pages. It can fall back to search snippets when extraction is unavailable. |
| **Devpost** | TinyFetch on the hackathons API | Reads paginated listings, event themes, status, and prizes. |
| **CTFtime** | TinyFetch on the events API | Collects CTF competitions, converts timestamps from UTC to IST, and tags them for security interest matching. |
| **MLH** | TinyFetch on season pages | Checks two seasons and infers the year of listings that publish only a month and day. |

## API reference

The API runs at `http://localhost:8000` by default. Request and response models live in [core/radar/models.py](core/radar/models.py). Swagger UI is available at [`/docs`](http://localhost:8000/docs).

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Check API availability and provider key presence. |
| GET | `/api/meta` | Read supported interests, modes, source names, and the default search window. |
| POST | `/api/runs` | Validate a profile and start a background run. Returns `run_id`. |
| GET | `/api/runs/{id}/stream` | Receive stage, source, tool call, count, completion, and error messages over SSE. |
| GET | `/api/runs/{id}` | Get run status, ranked events, excluded events, source reports, and call totals. |
| POST | `/api/runs/{id}/verify-sample?n=10` | Recheck a random sample live. Returns the check rows in `results`. |
| POST | `/api/runs/{id}/rerank` | Apply a new profile to cached events and return a new ranking in the response. The stored run is unchanged. |
| GET | `/api/runs/{id}/export.csv` | Export results as CSV. |
| GET | `/api/runs/{id}/export.json` | Export results as JSON. |
| GET | `/api/runs/{id}/export.ics` | Export events and available registration deadlines for a calendar app. |
| GET | `/api/runs/{id}/digest` | Get the plain-text event digest. |

## Repository layout

```text
hackathon_radar/
├── README.md
├── PLAN.md                         # Bounty scope and original build plan
├── core/
│   ├── .env.example                # Backend configuration template
│   ├── README.md                   # Backend notes
│   ├── requirements.txt            # Python dependencies
│   ├── radar/
│   │   ├── api.py                  # FastAPI routes, background runs, and SSE
│   │   ├── config.py               # Environment settings and defaults
│   │   ├── models.py               # Profile, event, source report, and run models
│   │   ├── pipeline.py             # Pipeline orchestration
│   │   ├── tinyfish_client.py      # TinyFish calls, caching, and trace reporting
│   │   ├── sources/                # Six source adapters
│   │   ├── normalize.py            # Date, mode, and region normalization
│   │   ├── dedup.py                # Duplicate detection and source merging
│   │   ├── eligibility.py          # Eligibility rules and evidence checking
│   │   ├── llm.py                  # Gemini integration
│   │   ├── status.py               # Registration and event status rules
│   │   ├── verify.py               # Live registration and sample checks
│   │   ├── rank.py                 # Profile-based scoring
│   │   └── export.py               # CSV, JSON, iCalendar, and text digest
│   └── tests/                      # Offline tests with fake event data
└── frontend/
    ├── README.md                   # UI and sign-in notes
    ├── app/
    │   ├── login/                  # Email verification code UI
    │   ├── api/auth/               # Send-code, verify, and sign-out handlers
    │   └── dashboard/              # Search form, live trace, results, and calendar
    ├── components/ui/              # shadcn/ui components
    ├── lib/
    │   ├── auth.ts                 # Resend delivery, codes, and sessions
    │   └── radar-api.ts            # FastAPI requests and SSE client
    ├── package.json
    └── yarn.lock
```

The backend uses Python, FastAPI, Pydantic, the async TinyFish SDK, Gemini, and RapidFuzz. The frontend uses Next.js, React, TypeScript, Tailwind CSS, and shadcn/ui. Its dashboard layout is adapted from [Chetan-KK/dashboard-template](https://github.com/Chetan-KK/dashboard-template). See the [template license](frontend/LICENSE).

## Tests and demo run

Run the backend tests with external provider keys disabled:

```bash
cd core
source .venv/bin/activate
TINYFISH_API_KEY= GEMINI_API_KEY= python -m pytest -q
```

The suite covers date parsing, deduplication, status rules, eligibility and quote verification, ranking, route contracts, and exports. Check the frontend production build separately:

```bash
cd frontend
yarn build
```

For a manual demo, run two fresh searches and compare the rankings:

| Profile | Years and team | Interests | Preferences |
| --- | --- | --- | --- |
| A | VIT Vellore, year 2, team of 2 | AI/ML and security | Next 60 days, online, Tamil Nadu preferred |
| B | VIT Vellore, year 4, team of 4 | Web and design | Next 60 days, on-site, Bengaluru preferred |

For each run, inspect the source reports, open a listing's evidence links, and try an export. Live results vary with the search date and source availability.

## Known limitations

- **Source coverage.** Missing deadlines, venues, and prizes are expected. Devfolio cards can omit details, Unstop relies on an unofficial endpoint, and Luma detail extraction depends on Gemini availability.
- **Verification coverage.** The automated check targets the top candidates that could become open. It uses a fresh page fetch and published closure markers, so students should confirm registration on the source page.
- **Dashboard integration.** The merged UI currently reloads the original results after re-ranking and expects an array from the verification endpoint. The backend returns the new ranking directly and wraps verification rows in `results`. Use the documented API endpoints for these two actions until the dashboard is aligned.
- **Runtime storage.** Backend runs and frontend sign-in sessions are held in memory and cleared on restart. For the demo, run a single instance of each service. Dashboard sign-in is handled by Next.js. The FastAPI endpoints keep their existing access rules.
