# Hackathon Radar — Backend

An agent that **collects, de-duplicates, verifies and ranks** upcoming hackathons
and tech events a VIT Vellore student can actually join — with **honest
eligibility labels** (quotes verified word-for-word against the source) and
**working, re-checked registration links**. It never invents a deadline, prize or
rule, and never marks an event `open` unless a live link check passes.

Built for TinyFish × GDG Build Day (Bounty 3). This folder (`core/`) is the
backend; the UI lives in `../frontend/` and talks to the HTTP API below.

## Sources and the tool used for each

| Source | Tool (all free) | Notes |
|---|---|---|
| **Devfolio** | TinyFetch (markdown) | `## Open`/`## Upcoming` cards; `## Past` skipped; links matched by document order |
| **Unstop** | TinyFetch (unofficial JSON API) | `data.data` paginator; HTML `details` stripped; parsed defensively |
| **Devpost** | TinyFetch (JSON API) | paginated by `meta.total_count`; prize HTML stripped (USD/₹ aware) |
| **CTFtime** | TinyFetch (JSON API) | `/api/v1/events/`; UTC→IST; `type=ctf`, theme `security` |
| **MLH** | TinyFetch (markdown) | seasons *Y* and *Y+1*; yearless dates via the season rule; links via `utm_content` |
| **Luma** | TinySearch + TinyFetch + **Gemini** | search (location IN) filtered to `lu.ma`/`luma.com`; one batched Gemini extraction; snippet fallback if Gemini is unavailable |

TinySearch and TinyFetch are **free** (≈30 searches/min, 150 fetches/min). The
paid **TinyAgent** is only a fallback, **off by default** (see Economy).

## Pipeline

`discovery` → `extraction` → `normalise` → `dedup` → `eligibility` → `verify` →
`rank`. Sources run concurrently (`Semaphore(4)`, 60 s timeout each); each stage
and every tool call is streamed over SSE so the UI can show a live trace.

- **normalise** (`normalize.py`): one parser per date format → ISO, IST
  (`Asia/Kolkata`); mode/region normalisation; a 60-day window filter.
- **dedup** (`dedup.py`): fuzzy name match + start dates within 3 days; keeps
  every source link; merges fields by source preference
  `unstop > devfolio > devpost > luma > mlh > ctftime`.
- **eligibility** (`eligibility.py`): rules first, then a batched LLM (≤20/call),
  then **quote verification** — an LLM label is kept only if its quote appears
  verbatim in the source text, else it is downgraded to `unclear`.
- **verify** (`verify.py`): re-opens the top-40 could-be-open links (cache
  bypassed) and only promotes to `open` when the live page shows no closed
  marker.
- **rank** (`rank.py`): weighted score — interest 40, urgency 25, fit 20,
  prize 15 — with a breakdown and a one-line explanation (no LLM). Not-eligible
  events are kept in a separate `excluded` list, never dropped.

## Run it

Requires Python 3.11+.

```bash
cd core
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then fill in your keys
uvicorn radar.api:app --reload
```

Open http://localhost:8000/docs for the live API docs.

### Environment (`.env`, git-ignored)

```
TINYFISH_API_KEY=            # required
GEMINI_API_KEY=              # needed for the LLM eligibility pass and Luma extraction
GEMINI_MODEL=gemini-3.5-flash-lite
ALLOW_AGENT_FALLBACK=false   # keep false unless you accept paid TinyAgent calls
CORS_ORIGINS=http://localhost:5173,http://localhost:3000
# DEV_CACHE=1                # optional: cache fetches on disk while developing
```

## HTTP API (shared with the UI)

Base `http://localhost:8000`, CORS from `CORS_ORIGINS`.

| Method & path | Purpose |
|---|---|
| `GET /api/health` | `{ok, tinyfish_key_set, gemini_key_set}` |
| `GET /api/meta` | interests, modes, default window, sources |
| `POST /api/runs` (body: `Profile`) | start a run → `{run_id}` |
| `GET /api/runs/{id}/stream` | SSE: `stage`, `source_started`, `source_done`, `tool_call`, `partial_events`, `done`, `error` |
| `GET /api/runs/{id}` | final state: `{status, profile, events[], excluded[], sources[], calls, started_at, finished_at}` |
| `POST /api/runs/{id}/verify-sample?n=10` | live re-check table for N random events |
| `POST /api/runs/{id}/rerank` (body: `Profile`) | re-rank cached events for a new profile, no re-scrape |
| `GET /api/runs/{id}/export.csv · .json · .ics` · `/digest` | downloads |

The data contract (`Profile`, `Event`, `SourceReport`, `RunState`) is defined in
`radar/models.py`.

## Cost & economy

- **Free tools only by default**: TinySearch + TinyFetch. A full run uses ~14
  fetches for the five core sources plus a few for Luma, and ~40 free fetches to
  re-verify the top links — **0 paid calls**.
- **TinyAgent (paid) is off** unless `ALLOW_AGENT_FALLBACK=true`; the wrapper
  raises rather than silently spending.
- **Per-run in-memory cache**: a URL is never fetched twice in one run
  (`verify` deliberately bypasses it). Optional disk cache with `DEV_CACHE=1`.
- The call counter (`{search, fetch_urls, agent, paid_calls}`) is streamed and
  returned on every run.

## Trust

- **Eligibility quotes are verified word-for-word** against the source text; an
  unverifiable quote means the label becomes `unclear`.
- **`unclear` / `not stated` instead of guessing** — missing deadlines, prizes,
  venues, team sizes and eligibility are never invented.
- **No hardcoded event data** anywhere in code, fixtures or data files; tests use
  obviously fake events. The `cache/` folder is created at runtime and git-ignored.
- **Read-only**: no logins, no registration, no CAPTCHA bypass. A blocked page is
  reported as a source failure or an `unverified` status — never worked around.
- **`open` is earned**: the status rule never falls back to `open`; it requires a
  live link re-check that finds no closed marker.

## Tests

```bash
cd core && pytest -q
```

Covers the risky parts with fake inline data: every date format (including the
CTFtime Dec→Jan boundary, the MLH yearless season rule, Devpost same-month and
year-wrap ranges, UTC→IST), fuzzy dedup, every branch of the status rule, the
eligibility rules, quote verification (a fabricated quote is rejected), two
profiles producing different top-3 orders, and the exports.

## Known limitations (stated honestly)

- **Unstop** uses an *unofficial* JSON endpoint that can change without notice;
  it also exposes no event start date, so Unstop events show `start_date` as not
  stated and rely on the registration deadline.
- **Luma** event pages often hide the venue ("Register to See Address"), so venue
  stays *not stated*; results depend on search and one Gemini extraction, and
  without `GEMINI_API_KEY` Luma degrades to search snippets marked `unverified`.
- **MLH** dates are yearless; the season rule (Aug–Dec → *Y−1*, Jan–Jul → *Y*)
  resolves them, but a mislabelled season on the site could mis-date an event.
- **Devfolio** list cards omit deadline/prize/team size/eligibility (detail-page
  fetching is deferred), so those fields are *not stated* for Devfolio-only events.
- Runs are kept in memory (fine for the demo; not persisted across restarts).

The stretch **TinyMonitor** (a daily billed watch) is intentionally not wired up,
to keep the default spend at zero.
