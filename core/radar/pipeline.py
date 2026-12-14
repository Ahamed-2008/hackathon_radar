"""Pipeline orchestration.

M1: a skeleton that walks the real stage sequence and emits `stage` events,
plus a single free connectivity search so the trace panel shows real
`tool_call` events. Later milestones replace the body of each stage with the
real discovery / extraction / normalise / dedup / eligibility / verify / rank
work; the stage names and event contract stay the same for the UI.
"""
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Awaitable, Callable

from . import config
from .models import RunState
from .tinyfish_client import RadarTinyFish

Emit = Callable[[dict], Awaitable[None]]

# The stages the UI trace panel expects, in order (PLAN.md section 9).
STAGES = ["discovery", "extraction", "normalise", "dedup", "eligibility", "verify", "rank"]


async def run_pipeline(run: RunState, emit: Emit, client: RadarTinyFish) -> None:
    """Drive one run to completion, emitting SSE events as it goes.

    Never raises: fatal problems are reported via an `error` event and leave
    the run in status "error".
    """
    run.status = "running"
    try:
        for stage in STAGES:
            await emit({"type": "stage", "stage": stage})

            # M1 only: during discovery, do one free connectivity search so the
            # client's counter/trace path is exercised and the UI sees a real
            # tool_call event. Replaced by real source collection in M2.
            if stage == "discovery" and config.tinyfish_key_set() and config.selftest_enabled():
                try:
                    await client.search("hackathon India", location="IN", page=0)
                except Exception:
                    # A failed self-test already emitted a tool_call(ok=False);
                    # it must not break the skeleton run.
                    pass

            await asyncio.sleep(0.05)  # let the event loop flush SSE to subscribers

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
    except Exception as e:  # pragma: no cover - defensive, pipeline catches its own
        run.status = "error"
        run.calls = client.calls
        run.finished_at = datetime.now(config.IST)
        await emit({"type": "error", "message": str(e)})
