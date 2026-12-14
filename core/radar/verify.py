"""Verification: re-open registration links and look for closed markers.

verify_events re-fetches the registration URLs of the top candidates that could
still become `open` (bypassing the per-run cache), detects closed markers, and
re-runs the status rule with the verification result. verify_sample backs the
UI's "Verify N random links" button.
"""
from __future__ import annotations

import random
from datetime import datetime
from typing import Awaitable, Callable, Optional

from . import config
from .models import Event
from .rank import preliminary_score
from .status import compute_status, days_remaining
from .tinyfish_client import RadarTinyFish

Emit = Callable[[dict], Awaitable[None]]

CLOSED_MARKERS = [
    "isn't accepting registrations", "isn’t accepting registrations",
    "registrations closed", "registration closed", "applications closed",
    "event has ended", "this hackathon has ended", "has ended", "ended",
]
VERIFY_TOP_N = 40


def _has_closed_marker(text: str) -> bool:
    low = (text or "").lower()
    return any(m in low for m in CLOSED_MARKERS)


async def verify_events(
    events: list[Event],
    client: RadarTinyFish,
    profile,
    *,
    top_n: int = VERIFY_TOP_N,
) -> list[Event]:
    """Re-fetch the links of the best 'could-be-open' candidates and set status."""
    candidates = [
        e for e in events
        if e.status == "unverified"
        and (e.status_hint or "").lower() == "open"
        and e.registration_url
    ]
    candidates.sort(key=lambda e: preliminary_score(e, profile), reverse=True)
    candidates = candidates[:top_n]
    if not candidates:
        return events

    urls = list({e.registration_url for e in candidates})
    resp = await client.fetch(urls, bypass_cache=True)  # wrapper batches by 10
    text_by_url = {r.url: (r.text or "") for r in resp.results}
    err_by_url = {e.url: e.error for e in resp.errors}

    now = datetime.now(config.IST)
    for ev in candidates:
        u = ev.registration_url
        if u in err_by_url:
            ev.status = "unverified"
            ev.status_reason = f"could not verify link ({err_by_url[u]})"
            ev.days_remaining = days_remaining(ev, now.date())
            continue
        closed = _has_closed_marker(text_by_url.get(u, ""))
        ev.status, ev.status_reason, ev.days_remaining = compute_status(
            ev, now, verified=True, closed_marker_found=closed
        )
    return events


async def verify_sample(events: list[Event], client: RadarTinyFish, n: int = 10) -> list[dict]:
    """Re-check n random events live; return a consistency table for the UI."""
    if not events:
        return []
    sample = random.sample(events, min(n, len(events)))
    urls = list({(e.registration_url or e.event_url) for e in sample})
    resp = await client.fetch(urls, bypass_cache=True)
    text_by_url = {r.url: (r.text or "") for r in resp.results}
    err_by_url = {e.url: e.error for e in resp.errors}

    now = datetime.now(config.IST).isoformat()
    table = []
    for ev in sample:
        url = ev.registration_url or ev.event_url
        http_ok = url not in err_by_url and url in text_by_url
        closed = _has_closed_marker(text_by_url.get(url, "")) if http_ok else False
        if ev.status == "open":
            consistent = http_ok and not closed
        elif ev.status in ("closed", "cancelled"):
            consistent = (not http_ok) or closed
        else:  # unverified / opens_later
            consistent = http_ok
        table.append({
            "event_name": ev.event_name,
            "url": url,
            "http_ok": http_ok,
            "closed_marker_found": closed,
            "consistent": consistent,
            "checked_at": now,
        })
    return table
