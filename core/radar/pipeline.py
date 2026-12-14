"""Pipeline orchestration.

M2: discovery (all sources concurrently, Semaphore(4), 60s each) -> extraction
(deferred detail pages) -> normalise (build Event + window filter). dedup,
eligibility, verify and rank are emitted as stages but are pass-throughs until
M3-M5. The SSE event contract (stage / source_started / source_done /
partial_events / tool_call / done / error) is stable for the UI.
"""
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Awaitable, Callable

from . import config
from .dedup import dedup_events
from .eligibility import label_events
from .models import Event, RawEvent, RunState, SourceReport
from .normalize import build_event, keep_in_window
from .rank import rank_events
from .sources import SOURCES, SourceContext
from .status import compute_status
from .tinyfish_client import RadarTinyFish, TinyFishAllowanceExhausted
from .verify import verify_events

Emit = Callable[[dict], Awaitable[None]]

STAGES = ["discovery", "extraction", "normalise", "dedup", "eligibility", "verify", "rank"]
_TOOL_USED = {s: "fetch" for s in ("devpost", "unstop", "devfolio", "ctftime", "mlh")}
_TOOL_USED["luma"] = "search+fetch"
SOURCE_TIMEOUT_S = 60


async def _run_source(name, collect, ctx: SourceContext, sem: asyncio.Semaphore, emit: Emit):
    await emit({"type": "source_started", "source": name})
    t0 = asyncio.get_event_loop().time()
    report = SourceReport(source=name, ok=False, tool_used=_TOOL_USED.get(name, "fetch"))
    raws: list[RawEvent] = []
    try:
        async with sem:
            raws = await asyncio.wait_for(collect(ctx), SOURCE_TIMEOUT_S)
        report.ok = True
        report.events_found = len(raws)
    except asyncio.TimeoutError:
        report.error = f"source timed out after {SOURCE_TIMEOUT_S}s"
    except TinyFishAllowanceExhausted:
        report.error = "TinyFish daily allowance exhausted"
    except Exception as e:  # noqa: BLE001 - any source failure -> ok=False report
        report.error = f"{type(e).__name__}: {e}"
    report.ms = int((asyncio.get_event_loop().time() - t0) * 1000)

    # source_done carries the SourceReport fields flat (UI contract).
    await emit({"type": "source_done", **report.model_dump()})
    await emit({"type": "partial_events", "source": name, "count": len(raws)})
    return report, raws


async def run_pipeline(run: RunState, emit: Emit, client: RadarTinyFish) -> None:
    run.status = "running"
    now = datetime.now(config.IST)
    today = now.date()
    ctx = SourceContext(client=client, profile=run.profile, today=today, now=now)

    try:
        # ---- discovery -----------------------------------------------------
        await emit({"type": "stage", "stage": "discovery"})
        sem = asyncio.Semaphore(4)
        results = await asyncio.gather(
            *[_run_source(name, collect, ctx, sem, emit) for name, collect in SOURCES.items()]
        )
        reports = [r for r, _ in results]
        raws: list[RawEvent] = [rw for _, rws in results for rw in rws]
        run.sources = reports

        # ---- extraction (detail pages deferred) ----------------------------
        await emit({"type": "stage", "stage": "extraction"})

        # ---- normalise -----------------------------------------------------
        await emit({"type": "stage", "stage": "normalise"})
        events: list[Event] = []
        for raw in raws:
            try:
                ev = build_event(raw, now)
            except Exception:
                ev = None
            if ev and keep_in_window(ev, today, run.profile.window_days):
                events.append(ev)

        # ---- dedup (section 6) + status rule (section 7) -------------------
        await emit({"type": "stage", "stage": "dedup"})
        events = dedup_events(events)
        for ev in events:
            # Pre-verification pass; M5 re-runs this with verify results.
            ev.status, ev.status_reason, ev.days_remaining = compute_status(ev, now, verified=False)

        # ---- eligibility (rules -> LLM -> quote verification) --------------
        await emit({"type": "stage", "stage": "eligibility"})
        events = await label_events(events, run.profile)

        # ---- verify (re-open top candidate links, set final status) --------
        await emit({"type": "stage", "stage": "verify"})
        events = await verify_events(events, client, run.profile)

        # ---- rank (weighted score + excluded list) -------------------------
        await emit({"type": "stage", "stage": "rank"})
        included, excluded = rank_events(events, run.profile)

        run.events = included
        run.excluded = excluded
        run.calls = client.calls
        run.status = "done"
        run.finished_at = datetime.now(config.IST)
        await emit({"type": "stage", "stage": "done"})
        await emit({
            "type": "done",
            "run_id": run.run_id,
            "total_events": len(run.events),
            "excluded": len(run.excluded),
            "calls": run.calls,
        })
    except Exception as e:  # pragma: no cover - top-level safety net
        run.status = "error"
        run.calls = client.calls
        run.finished_at = datetime.now(config.IST)
        await emit({"type": "error", "message": f"{type(e).__name__}: {e}"})
