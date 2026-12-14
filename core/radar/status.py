"""The status rule (PLAN.md section 7). Never falls back to `open`.

`open` is only returned when verify.py has re-opened the registration link and
found no closed marker AND the source said open. Before verification (M3), such
events stay `unverified` with an honest reason; M5 re-runs this with
verified=True to promote the ones that check out.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from .models import Event, Status

_CANCELLED = {"cancelled", "canceled", "postponed"}
_CLOSED = {"closed", "ended", "past"}


def days_remaining(ev: Event, today) -> Optional[int]:
    """Days until the deadline, or until the start if there is no deadline."""
    if ev.registration_deadline is not None:
        return (ev.registration_deadline.date() - today).days
    if ev.start_date is not None:
        return (ev.start_date - today).days
    return None


def compute_status(
    ev: Event,
    now: datetime,
    *,
    verified: bool = False,
    closed_marker_found: bool = False,
) -> tuple[Status, str, Optional[int]]:
    today = now.date()
    dr = days_remaining(ev, today)
    hint = (ev.status_hint or "").strip().lower()

    if hint in _CANCELLED:
        return "cancelled", "source marked the event cancelled/postponed", dr

    if ev.start_date is not None and ev.start_date < today:
        return "closed", "event already started/ended", dr

    if ev.registration_deadline is not None and ev.registration_deadline < now:
        return "closed", "registration deadline has passed", dr

    if closed_marker_found:
        return "closed", "registration page shows it is closed", dr
    if hint in _CLOSED:
        return "closed", "source marks registration closed", dr

    if ev.registration_opens is not None and ev.registration_opens > now:
        when = ev.registration_opens.date().isoformat()
        return "opens_later", f"registration opens on {when}", dr

    if verified and not closed_marker_found and hint == "open":
        return "open", "registration open and link verified", dr

    # Never fall back to open.
    if hint == "open":
        return "unverified", "source says open; link not yet verified", dr
    if ev.start_date is None and ev.registration_deadline is None and ev.end_date is None:
        return "unverified", "no dates published", dr
    return "unverified", "status could not be confirmed", dr
