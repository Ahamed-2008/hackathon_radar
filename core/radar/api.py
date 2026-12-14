"""FastAPI app: health, meta, runs, and the SSE stream (PLAN.md section 9).

Runs are kept in an in-memory dict (fine for the demo). Each run has an event
log plus a set of live subscriber queues so the SSE stream can both replay
what already happened and tail new events, and so a reconnecting client never
misses the terminal event.

Endpoints implemented in M1: /api/health, /api/meta, POST /api/runs,
GET /api/runs/{id}/stream, GET /api/runs/{id}. The remaining section-9 routes
are declared so the UI can see the full contract in /docs; they return 501
until their milestone lands.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from sse_starlette.sse import EventSourceResponse

from . import config, export
from .eligibility import relabel_with_rules
from .models import Profile, RunState
from .pipeline import run_pipeline
from .rank import rank_events
from .tinyfish_client import RadarTinyFish
from .verify import verify_sample

app = FastAPI(title="Hackathon Radar API", version="0.1.0 (M1)")

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---- Run hub ---------------------------------------------------------------
class Run:
    """A single run: its state plus a tiny pub/sub for SSE."""

    def __init__(self, profile: Profile):
        run_id = uuid.uuid4().hex[:12]
        self.state = RunState(
            run_id=run_id,
            profile=profile,
            started_at=datetime.now(config.IST),
        )
        self.event_log: list[dict] = []
        self.subscribers: set[asyncio.Queue] = set()
        self.done = asyncio.Event()
        self.task: asyncio.Task | None = None

    @property
    def run_id(self) -> str:
        return self.state.run_id

    async def emit(self, ev: dict) -> None:
        # Synchronous between awaits -> log append + fan-out is atomic, so a
        # subscriber that registered before this call never loses the event.
        self.event_log.append(ev)
        for q in self.subscribers:
            q.put_nowait(ev)
        if ev.get("type") in ("done", "error"):
            self.done.set()


RUNS: dict[str, Run] = {}


def _sse(ev: dict) -> dict:
    return {"data": json.dumps(ev, default=str)}


# ---- Health & meta ---------------------------------------------------------
@app.get("/api/health")
async def health():
    return {
        "ok": True,
        "tinyfish_key_set": config.tinyfish_key_set(),
        "gemini_key_set": config.gemini_key_set(),
    }


@app.get("/api/meta")
async def meta():
    return {
        "interests": config.INTERESTS,
        "modes": config.MODES,
        "default_window_days": config.DEFAULT_WINDOW_DAYS,
        "sources": config.SOURCES,
    }


# ---- Runs ------------------------------------------------------------------
@app.post("/api/runs")
async def create_run(profile: Profile):
    run = Run(profile)
    RUNS[run.run_id] = run
    client = RadarTinyFish(trace_cb=run.emit)
    run.task = asyncio.create_task(run_pipeline(run.state, run.emit, client))
    return {"run_id": run.run_id}


def _get_run(run_id: str) -> Run:
    run = RUNS.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    return run


@app.get("/api/runs/{run_id}")
async def get_run(run_id: str):
    return _get_run(run_id).state


@app.get("/api/runs/{run_id}/stream")
async def stream_run(run_id: str):
    run = _get_run(run_id)

    async def gen():
        q: asyncio.Queue = asyncio.Queue()
        # Register before snapshotting so no event emitted after this point is
        # lost; the snapshot holds everything emitted before it.
        run.subscribers.add(q)
        try:
            for ev in list(run.event_log):
                yield _sse(ev)
            if run.done.is_set():
                return
            while True:
                ev = await q.get()
                yield _sse(ev)
                if ev.get("type") in ("done", "error"):
                    break
        finally:
            run.subscribers.discard(q)

    return EventSourceResponse(gen())


# ---- Verification / rerank / exports (section 9) ---------------------------
@app.post("/api/runs/{run_id}/verify-sample")
async def verify_sample_endpoint(run_id: str, n: int = 10):
    run = _get_run(run_id)
    client = RadarTinyFish()
    table = await verify_sample(run.state.events, client, n=n)
    return {"run_id": run_id, "checked": len(table), "results": table, "calls": client.calls}


@app.post("/api/runs/{run_id}/rerank")
async def rerank(run_id: str, profile: Profile):
    """Re-rank the cached events for a new profile, with no re-scraping.

    Profile-dependent eligibility rules are re-applied locally (no LLM); the
    stored run is left untouched so A-vs-B toggling is non-destructive."""
    run = _get_run(run_id)
    pool = [e.model_copy(deep=True) for e in (run.state.events + run.state.excluded)]
    relabel_with_rules(pool, profile)
    included, excluded = rank_events(pool, profile)
    return {
        "status": run.state.status,
        "profile": profile,
        "events": included,
        "excluded": excluded,
        "sources": run.state.sources,
        "calls": run.state.calls,
    }


def _attach(content: str, media_type: str, filename: str) -> Response:
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/runs/{run_id}/export.csv")
async def export_csv(run_id: str):
    run = _get_run(run_id)
    return _attach(export.to_csv(run.state), "text/csv", f"hackathons_{run_id}.csv")


@app.get("/api/runs/{run_id}/export.json")
async def export_json(run_id: str):
    run = _get_run(run_id)
    return JSONResponse(export.to_json(run.state))


@app.get("/api/runs/{run_id}/export.ics")
async def export_ics(run_id: str):
    run = _get_run(run_id)
    return _attach(export.to_ics(run.state), "text/calendar", f"hackathons_{run_id}.ics")


@app.get("/api/runs/{run_id}/digest")
async def digest(run_id: str):
    run = _get_run(run_id)
    return PlainTextResponse(export.to_digest(run.state))
