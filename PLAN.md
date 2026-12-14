# Hackathon Radar: Backend Build Plan

TinyFish × GDG Build Day (GDG on Campus, VIT Vellore), Bounty 3.

**Scope of this repo:** everything except the UI. A teammate builds the frontend against the HTTP API in section 9. Do not build any frontend here.

**Goal:** an agent that collects, de-duplicates, verifies and ranks upcoming hackathons and tech events a VIT Vellore student can actually join, with honest eligibility labels and working registration links.

---

## 0. Ground rules (judges check these, so never break them)

1. **No hardcoded event data** anywhere in code or data files. Tests use obviously fake inline objects ("Test Hack 1.0"), never real events. The `cache/` folder is gitignored and created at runtime.
2. **Never invent values.** Missing deadline, prize, venue, team size or eligibility → `"not stated"` (or `null` plus a `"not stated"` display string). Never guess.
3. **Never present a closed or past event as `open`.** `open` is only allowed when the status rule in section 7 passes.
4. **Read and report only.** Never log in, never register, never bypass CAPTCHAs or logins. A block is reported as a source failure, not worked around.
5. **Secrets only in env vars.** Keep `.env` out of git and provide `.env.example`.
6. **README claims must match the code.** Section 11 has a checklist.
7. **Spend as little as possible.** TinySearch and TinyFetch are free (30 searches/min, 150 fetches/min). TinyAgent is paid and is only a fallback behind a flag.

---

## 1. Stack

- Python 3.11+ (required by the TinyFish SDK)
- `tinyfish` (official SDK), using `AsyncTinyFish`
- `fastapi`, `uvicorn`, `sse-starlette`, `pydantic` v2
- `rapidfuzz` (dedup), `python-dateutil`, `zoneinfo` (IST = `Asia/Kolkata`)
- `ics` (calendar export)
- `google-genai` (Gemini Flash) for eligibility and Luma extraction. The model name comes from env `GEMINI_MODEL`
- `pytest`, `pytest-asyncio`

`requirements.txt` pins these. `.env.example`:
```
TINYFISH_API_KEY=
GEMINI_API_KEY=
GEMINI_MODEL=gemini-2.5-flash
ALLOW_AGENT_FALLBACK=false
CORS_ORIGINS=http://localhost:5173,http://localhost:3000
```

---

## 2. Repo layout

```
radar/
  __init__.py
  config.py          # env loading, constants (IST tz, default window 60 days)
  models.py          # Profile, Event, SourceReport, RunState  (THE CONTRACT)
  tinyfish_client.py # wrapper: search(), fetch(), agent(); cache + call counter + trace
  sources/
    __init__.py      # SOURCES registry: name -> async collect(ctx) -> list[RawEvent]
    devfolio.py
    unstop.py
    devpost.py
    luma.py
    ctftime.py
    mlh.py
  normalize.py       # date parsing -> ISO IST, mode/region normalisation, window filter
  dedup.py           # fuzzy merge, keep every source link
  eligibility.py     # rules first, then batched LLM with quote verification
  verify.py          # re-open registration links, closed markers, days_remaining
  rank.py            # weighted score + breakdown + one-line explanation
  export.py          # CSV, JSON, ICS, WhatsApp-style digest
  pipeline.py        # orchestrates stages, emits trace events
  api.py             # FastAPI app, SSE, endpoints
tests/
  test_dates.py
  test_dedup.py
  test_status.py
  test_eligibility_rules.py
  test_quote_verification.py
  test_rank_profiles.py
README.md
requirements.txt
.env.example
.gitignore           # .env, cache/, __pycache__/, .venv/
```

---

## 3. TinyFish SDK usage (verified from the PyPI README for tinyfish 0.11.1)

```python
from tinyfish import AsyncTinyFish, RunStatus, BrowserProfile
client = AsyncTinyFish()  # reads TINYFISH_API_KEY

await client.search.query("query", location="IN", language="en", page=0)
await client.fetch.get_contents(urls, format="markdown", links=True, per_url_timeout_ms=45_000)  # 1-10 URLs
await client.agent.run(goal="...", url="...", output_schema={...}, browser_profile=BrowserProfile.LITE)
```

- `fetch.get_contents` returns `.results` (each has `url`, `final_url`, `title`, `text`, and `links` when requested) and `.errors` (`url`, `error`).
- **Before writing any parser, print one real response for each method and check the attribute names.** Adjust the wrapper if they differ.
- The SDK retries 408/429/5xx by itself. A 429 with `free_allowance_exhausted` fails immediately: catch it and report "TinyFish daily allowance exhausted" as a source failure.
- The SDK search docs don't list a domain filter. To scope to Luma, put the domain in the query text, then **filter results by URL host** (`lu.ma` or `luma.com`) in code.

### `tinyfish_client.py` responsibilities
- `async search(query, **kw)`, `async fetch(urls, **kw)` (chunks into batches of 10), `async agent(goal, url, schema)`.
- **Per-run in-memory cache** keyed by `(tool, normalized args)` so a URL is never fetched twice in one run. `verify.py` passes `bypass_cache=True`.
- Optional disk cache in `cache/` for development, only when `DEV_CACHE=1`.
- **Call counter:** `{"search": n, "fetch_urls": n, "agent": n}` plus `paid_calls`.
- **Trace hook:** every call emits `{tool, target, ms, ok, error}` to the run's event queue (it appears in the UI trace panel).
- `agent()` raises unless `ALLOW_AGENT_FALLBACK=true`. Try `LITE` first, then retry once with `STEALTH` if the result looks blocked (captcha, access denied).

---

## 4. Data model (`models.py`), to be written first

```python
Interest = Literal["ai_ml","web","web3","security","design","mobile","data","iot_hardware","open"]
Mode = Literal["online","hybrid","onsite","not stated"]
Status = Literal["open","opens_later","closed","cancelled","unverified"]
EligLabel = Literal["eligible","likely eligible","not eligible","unclear"]

class Profile(BaseModel):
    institution: str = "VIT Vellore"
    year_of_study: int            # 1..5
    team_size: int                # 1..6
    interests: list[Interest]     # >= 1
    mode_pref: list[Mode] = ["online","hybrid","onsite"]
    region: str | None = None     # e.g. "Tamil Nadu", "Bengaluru"
    window_days: int = 60
    women_only_ok: bool | None = None   # optional; if None, women-only events -> "unclear"

class SourceLink(BaseModel):
    source: str                   # devfolio|unstop|luma|devpost|ctftime|mlh
    url: str
    retrieved_at: datetime

class Event(BaseModel):
    id: str                       # stable hash of normalized name + start date
    event_name: str
    organiser: str | None
    type: Literal["hackathon","workshop","conference","competition","ctf","other"]
    start_date: date | None       # ISO, IST
    end_date: date | None
    registration_deadline: datetime | None   # IST; None -> "not stated"
    registration_opens: datetime | None      # for opens_later
    mode: Mode
    venue: str | None
    region: str | None
    eligibility_text: str | None  # verbatim from source
    eligibility_label: EligLabel
    eligibility_reason: str
    eligibility_quote: str | None # exact source sentence used
    quote_verified: bool
    team_size: str | None         # as stated, e.g. "2-4"
    fee: str | None
    prize_pool: str | None        # as stated
    prize_inr_estimate: int | None
    themes: list[str]
    event_url: str
    registration_url: str | None
    sources: list[SourceLink]     # every platform it was found on
    retrieved_at: datetime
    status: Status
    status_reason: str
    days_remaining: int | None
    score: float | None
    score_breakdown: dict[str, float] | None  # interest, urgency, fit, prize
    rank_explanation: str | None
    raw_text: str | None          # source text kept for quote verification (not exported)

class SourceReport(BaseModel):
    source: str; ok: bool; events_found: int; ms: int
    tool_used: str; error: str | None; fallback_used: bool
```

`RawEvent` = the same fields with everything optional, plus `source`, `source_url` and `raw_text`.

---

## 5. Sources (all six confirmed working with free fetch/search on 14 Dec 2026)

Each source module exposes `async def collect(ctx) -> list[RawEvent]` and must not raise. Errors become a `SourceReport` with `ok=False`. Each source is wrapped in `asyncio.wait_for(..., 60)` and all of them run under `asyncio.Semaphore(4)`.

| Source | Method | Parsing notes |
|---|---|---|
| **Devfolio** | fetch `https://devfolio.co/hackathons` with `links=True` | Markdown sections `## Open`, `## Upcoming`, `## Past`. Cards are `### Name`, then lines with mode (`Online`/`Offline`), status (`Open`/`Upcoming`/`Ended`), `Starts DD/MM/YY` or `Opens DD/MM/YY`. Match names to URLs from `links`. **Skip the `## Past` section.** Then batch-fetch detail pages (10 per call) for deadline, prize, team size and eligibility text. **Gotcha:** "No Restrictions" on cards is the *theme* field, **not** eligibility. Upcoming cards (`Opens …`) → status `opens_later`. |
| **Unstop** | fetch `https://unstop.com/api/public/opportunity/search-result?opportunity=hackathons&per_page=30&oppstatus=open` (paginate with `&page=N`) | Unofficial JSON endpoint, so parse defensively. List is at `data.data`. Fields seen: `id`, `title`, `public_url`, `regn_open`, `region`, `details` (HTML), `updated_at` (ISO +05:30). Registration URL = `https://unstop.com/` + `public_url`. **Print one full item first** to find the start/end/deadline/eligibility/prize fields. Strip HTML from `details` and keep it as `raw_text`. If the endpoint fails and `ALLOW_AGENT_FALLBACK`, run one agent on `https://unstop.com/hackathons` with an `output_schema` of an event list. |
| **Devpost** | fetch `https://devpost.com/api/hackathons?order_by=deadline&status[]=open&page=N` until `meta.total_count` is covered (9 per page) | Confirmed fields: `title`, `url`, `organization_name`, `displayed_location.location`, `open_state`, `submission_period_dates` (`"Nov 19 - Dec 14, 2026"` or `"Dec 02 - 14, 2026"`), `themes[].name`, `prize_amount` (**contains HTML spans, so strip tags**), `prizes_counts`, `registrations_count`, `invite_only`, `time_left_to_submission`. Submission end = `registration_deadline`. Also try `status[]=upcoming` and keep it if it works. |
| **Luma** | search (location `IN`) with interest-driven queries such as `"{interest} hackathon India lu.ma"`, `"tech event Bengaluru lu.ma"`, `"hackathon Chennai luma"`. Keep only results whose host is `lu.ma` or `luma.com`. Then batch-fetch the event pages. | City/discover pages **geo-redirect to San Francisco**, so don't use them. Event pages are prose, so extract fields with **one batched Gemini call** (JSON schema output; every field nullable; must also return the exact sentence used for each date). Venue is often "Register to See Address", so venue = `not stated`. Closed marker: `"isn't accepting registrations"`. Cap it at about 6 queries and 30 event pages. |
| **CTFtime** | fetch `https://ctftime.org/event/list/upcoming` with `links=True` | Markdown table: Name, Date, Format, Location, Weight, Notes. Date looks like `12 Dec., 01:00 UTC — 13 Dec. 2026, 01:00 UTC` (year only on the end date; the start year can be the year before if the month is Dec and end is Jan). Convert UTC → IST. `type="ctf"`, `themes=["security"]`. Notes such as `Academic teams only` and `Prequalified teams only` go into `eligibility_text`. You may also try `https://ctftime.org/api/v1/events/?limit=100` through fetch. If it returns JSON, prefer it. |
| **MLH** | fetch `https://mlh.io/seasons/{Y}/events` for **both** the current and next season, `links=True` | Season year: on 14 Dec 2026 the `2026` page showed 0 upcoming and the `2027` page showed 24 upcoming. Rule: `Y = today.year + 1 if today.month >= 7 else today.year`, and also fetch `Y` and `Y+1`. Use only the `## Upcoming Events` section. Dates look like `JAN 08 - 10` with **no year**: in season `Y`, months Aug–Dec → `Y-1`, Jan–Jul → `Y`. Tags such as `In-Person`, `Digital`, `High School`, `Diversity` follow the location. **`High School` → not eligible for a college student.** |

### Real cross-listings for dedup tests and the demo (seen live on 14 Dec 2026)
- **Techacks 5.0**: Devfolio `Starts 15/01/27` and MLH `JAN 15 - 16, Rajpura, Punjab, IN`
- **Makeathon 9.0**: Devfolio `Starts 30/01/27` and MLH `JAN 30 - 31, Patiala, Punjab, IN`

(Use these only for manual demo checks. Unit tests must use fake names.)

---

## 6. Normalisation and dedup

**`normalize.py`**
- One function per date format (Devfolio DD/MM/YY, Devpost range, CTFtime UTC range, MLH yearless range, Unstop ISO, Luma LLM output). Everything ends in IST (`Asia/Kolkata`).
- Mode: `Offline`/`In-Person` → `onsite`; `Online`/`Digital` → `online`; `Hybrid` → `hybrid`; otherwise `not stated`.
- Region: extract the city or state if present, and mark India vs abroad.
- **Window filter:** keep the event if `start_date` falls in `[today, today+window_days]`, **or** registration is open and the start falls within the window. Events with no dates at all are kept with status `unverified` and reason "no dates published" (a spec edge case).

**`dedup.py`**
- `normalize_name`: lowercase, strip punctuation, remove tokens like `2026`, `2027`, `2k27`, `season`, `edition`, and roman or decimal version numbers (`5.0`, `iii`, `s4`).
- Same event if `rapidfuzz.fuzz.token_set_ratio(n1, n2) >= 88` **and** start dates are within 3 days (or one side has no date and the ratio is ≥ 95).
- Merge: keep every `SourceLink`. For each field, take the first non-null value in this source order: `unstop > devfolio > devpost > luma > mlh > ctftime`. Registration URL goes to the platform where registration actually happens.

---

## 7. Status rule (FR-3.4, most important)

```
if source says cancelled/postponed                      -> cancelled
elif start_date and start_date < today                  -> closed ("event already started/ended")
elif registration_deadline and deadline < now           -> closed ("registration closed")
elif source says closed (open_state, regn_open=0, Ended,
     "isn't accepting registrations")                   -> closed
elif registration_opens and registration_opens > now    -> opens_later
elif verify.py re-opened the link and saw no closed marker
     and source says open                               -> open
else                                                    -> unverified (with reason)
```

Never fall back to `open`. `days_remaining` = days until the deadline (or until start if there is no deadline).

---

## 8. Intelligence

### 8a. Eligibility (`eligibility.py`), rules first, then LLM
Rules, applied in order:
1. Devpost `invite_only` → `not eligible`, "invite only".
2. MLH tag `High School`, or text matching "school students only" → `not eligible` for college students.
3. Women-only text → follows `profile.women_only_ok`. `None` → `unclear`.
4. Named-institution restriction ("only for students of X"): X matches VIT → `eligible`, otherwise `not eligible`.
5. Year restriction ("final year only", "1st and 2nd year") compared with `year_of_study`.
6. Team size range compared with `profile.team_size`.
7. CTFtime `Academic teams only` → `likely eligible`; `Prequalified teams only` → `not eligible`.

Anything not decided by rules that has eligibility text goes to the LLM **in batches of up to 20 events per call**. The JSON output per event is `{id, label, reason, quote}`, and the prompt says *"quote must be copied word-for-word from the provided text; if eligibility cannot be determined, label unclear"*.

**Quote verification (the stand-out feature):** normalise whitespace and case, then check `quote in raw_text`. If it isn't found, set the label to `unclear`, the reason to `"could not verify against source text"` and `quote_verified=False`. Rule-based labels store the matched text as the quote, with `quote_verified=True`.

Events with no eligibility text at all → `unclear`, reason "source states no eligibility rules".

### 8b. Verification (`verify.py`)
- For every event that could become `open`: re-fetch `registration_url` with `bypass_cache=True`, in batches of 10, for the top 40 by preliminary score (fetch is free but keep it modest).
- Closed markers (case-insensitive): `isn't accepting registrations`, `registrations closed`, `registration closed`, `ended`, `event has ended`, `applications closed`, `this hackathon has ended`. A fetch error leads to `unverified` with the error as the reason.
- `verify_sample(run_id, n=10)`: pick n random events from the results, re-fetch them live, and return a table of `{event_name, url, http_ok, closed_marker_found, consistent: bool, checked_at}`. This backs the UI's "Verify 10 random links" button (acceptance criterion 2).

### 8c. Ranking (`rank.py`)
Score out of 100: **interest 40, urgency 25, fit 20, prize 15**.
- **Interest:** overlap between profile interests and an event keyword bag (themes, name, description). Keyword map, for example: `security → ctf, security, cyber, infosec, hacking`; `ai_ml → ai, ml, genai, llm, agent, machine learning`; `web3 → blockchain, web3, ethereum, crypto`; `web → web, frontend, fullstack`; `design → design, ui, ux`. An `open`/"Open Ended" theme gives partial credit.
- **Urgency:** higher when `days_remaining` is small but > 0 (e.g. 1.0 at ≤3 days, sliding down to 0.2 at 60 days); 0 if closed.
- **Fit:** mode in `mode_pref`, region match (same state or city scores highest, India next, abroad onsite lowest), team size within range.
- **Prize:** log-scaled `prize_inr_estimate`. USD → INR uses a single named constant `USD_TO_INR_APPROX` that is labelled approximate. `not stated` = 0.
- `rank_explanation` is built from a template, with no LLM: *"Ranked high: matches AI/ML + security, registration closes in 4 days, online so no travel."*
- **Not eligible events are not dropped.** Return them in a separate `excluded` list with reasons.

**FR-3.5 check:** two clearly different profiles must produce different top-10 orders (see the test in section 10).

### 8d. Exports (`export.py`)
- CSV and JSON of results (without `raw_text`).
- **ICS:** one VEVENT per event (start to end, IST) plus a separate all-day "Deadline: X" VEVENT if there is a deadline. Include the URL in the description.
- **Digest:** plain text formatted for WhatsApp, with the top 10 events, each with its deadline, days left, mode, eligibility label and link, plus the retrieval time and "confirm on the official page before acting".

---

## 9. HTTP API (share this section with the UI teammate)

Base: `http://localhost:8000`. CORS from `CORS_ORIGINS`. FastAPI auto-docs at `/docs`.

| Method and path | Purpose |
|---|---|
| `GET /api/health` | `{ok, tinyfish_key_set, gemini_key_set}` |
| `GET /api/meta` | Allowed interests, modes, default window, list of sources |
| `POST /api/runs` body: `Profile` | Starts a run in the background → `{run_id}` |
| `GET /api/runs/{run_id}/stream` | **SSE**, see event types below |
| `GET /api/runs/{run_id}` | Final state: `{status, profile, events[], excluded[], sources: SourceReport[], calls, started_at, finished_at}` |
| `POST /api/runs/{run_id}/verify-sample?n=10` | Live re-check table (section 8b) |
| `GET /api/runs/{run_id}/export.csv` · `.json` · `.ics` · `/digest` | Downloads |
| `POST /api/runs/{run_id}/rerank` body: `Profile` | Re-ranks cached events for a new profile **without re-scraping** (fast profile A vs B demo) |

**SSE event types** (each `data:` is JSON with a `type` field):
- `stage`: `{stage: "discovery"|"extraction"|"normalise"|"dedup"|"eligibility"|"verify"|"rank"|"done"}`
- `source_started`: `{source}`
- `source_done`: `SourceReport`
- `tool_call`: `{tool, target, ms, ok, error, calls_so_far}` (feeds the trace panel)
- `partial_events`: `{source, count}` (no event payload until ranking is done)
- `done`: `{run_id, total_events, excluded, calls}`
- `error`: `{message}` (fatal only; source errors arrive through `source_done`)

Store runs in an in-memory dict, which is fine for a demo.

---

## 10. Tests (only the risky parts, with fake inline data)

- `test_dates.py`: every date format, including the CTFtime year boundary (Dec → Jan), the MLH yearless season rule, Devpost same-month ranges, UTC → IST.
- `test_dedup.py`: "Test Hack 5.0" (source A) and "TESTHACK 2027" (source B) with start dates 1 day apart → merged with 2 sources; same name 20 days apart → not merged.
- `test_status.py`: every branch of section 7, especially that past start, a passed deadline and a failed verification are never `open`.
- `test_eligibility_rules.py`: invite only, high school, women-only with `None`, named institution, team size.
- `test_quote_verification.py`: a fabricated quote is downgraded to `unclear`.
- `test_rank_profiles.py`: the same fake event set ranked for a security+AI profile and a web+design profile gives different top-3 orders.

Run `pytest -q` before every milestone commit.

---

## 11. README checklist (claims must match the code)

- What it does in 3 lines, plus the six sources and the tool used for each.
- How to run: `pip install -r requirements.txt`, set `.env`, `uvicorn radar.api:app --reload`.
- Cost and economy: free search/fetch only by default; agent fallback is off by default; per-run cache; one URL is never fetched twice per run.
- Trust: eligibility quotes are verified word for word, "unclear" is used instead of guessing, there is no hardcoded data, and blocks are reported, never bypassed.
- Known limitations, stated honestly (Unstop endpoint is unofficial; Luma venue is often hidden; MLH season logic).
- No claim in the README that isn't implemented. Re-read it at the end against the code.

---

## 12. Milestones (about 6 hours of backend work)

| # | Target time | Deliverable | Done when |
|---|---|---|---|
| M1 | 0:45 | `models.py`, `config.py`, `tinyfish_client.py` (cache, counter, trace), `api.py` with `/health`, `/meta` and a run skeleton streaming `stage` events | Your teammate can hit `/docs` and the SSE stream |
| M2 | 2:00 | Devpost, Devfolio, Unstop, CTFtime, MLH sources and `normalize.py` | One real run returns 15+ events from 3+ sources |
| M3 | 2:45 | `dedup.py` and the status rule | Techacks 5.0 and Makeathon 9.0 merge with 2 sources each |
| M4 | 3:45 | `eligibility.py` (rules, LLM, quote verification) and the Luma source | Every event has a label and reason; fake quotes are rejected |
| M5 | 4:30 | `verify.py`, `verify-sample` endpoint, `rank.py`, `/rerank` | Profile A and B give visibly different orders |
| M6 | 5:15 | `export.py` (CSV, JSON, ICS, digest) | Files download and the ICS opens in Google Calendar |
| M7 | 6:00 | Tests pass, README, full rehearsal runs with the UI | Two clean end-to-end runs |
| ✂️ stretch | after M7 | TinyMonitor: `client.monitors.create("fetch", {"url": "https://devfolio.co/hackathons", "format": "markdown"}, "0 9 * * *", purpose="new hackathons")` behind `POST /api/monitor` (this is **billed**, so it's opt-in) | |

**If behind schedule, cut in this order:** TinyMonitor → Luma (keep search snippets, marked `unverified`) → Devfolio detail pages (keep list data, unknown fields `not stated`). **Never cut:** quote verification, the status rule, `verify-sample`, trace events, `/rerank`.

---

## 13. Demo flow the backend must support

1. `POST /api/runs` with Profile A (VIT, 2nd year, security and AI, team of 2, online or Tamil Nadu). The trace streams live.
2. `POST /rerank` with Profile B (web and design, 4th year, team of 4, onsite Bengaluru). The order changes instantly.
3. Show a merged event (Techacks 5.0) with 2 sources and a quote-verified eligibility label.
4. `verify-sample?n=10` is run live while a judge watches.
5. Download the ICS, show the digest, then show `calls` (agent = 0).
