"""M3: the section-7 status rule. Fake inline events; every branch covered.

Key guarantee: a past start, a passed deadline, and an unverified 'open' event
are never reported as `open`.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from radar import config
from radar.models import Event
from radar.status import compute_status

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=config.IST)
TODAY = NOW.date()


def _ev(**kw) -> Event:
    kw.setdefault("event_name", "Test Hack 1.0")
    kw.setdefault("event_url", "https://example.test/x")
    kw.setdefault("retrieved_at", NOW)
    return Event(id="t", **kw)


def test_cancelled():
    st, reason, _ = compute_status(_ev(status_hint="cancelled"), NOW)
    assert st == "cancelled"


def test_past_start_is_closed_not_open():
    ev = _ev(start_date=TODAY - timedelta(days=2), status_hint="open")
    st, reason, _ = compute_status(ev, NOW, verified=True)
    assert st == "closed" and "started" in reason


def test_passed_deadline_is_closed_not_open():
    ev = _ev(start_date=TODAY + timedelta(days=5),
             registration_deadline=NOW - timedelta(hours=1), status_hint="open")
    st, reason, _ = compute_status(ev, NOW, verified=True)
    assert st == "closed" and "deadline" in reason


def test_source_closed_marker():
    ev = _ev(start_date=TODAY + timedelta(days=5), status_hint="ended")
    assert compute_status(ev, NOW)[0] == "closed"
    ev2 = _ev(start_date=TODAY + timedelta(days=5), status_hint="open")
    assert compute_status(ev2, NOW, closed_marker_found=True)[0] == "closed"


def test_opens_later():
    ev = _ev(start_date=TODAY + timedelta(days=20),
             registration_opens=NOW + timedelta(days=3), status_hint="opens_later")
    st, reason, _ = compute_status(ev, NOW)
    assert st == "opens_later" and "opens on" in reason


def test_open_requires_verification():
    ev = _ev(start_date=TODAY + timedelta(days=10),
             registration_deadline=NOW + timedelta(days=5), status_hint="open")
    # Not verified -> never open
    assert compute_status(ev, NOW, verified=False)[0] == "unverified"
    # Verified and no closed marker -> open
    assert compute_status(ev, NOW, verified=True)[0] == "open"
    # Verified but closed marker seen -> closed, never open
    assert compute_status(ev, NOW, verified=True, closed_marker_found=True)[0] == "closed"


def test_no_dates_unverified():
    st, reason, dr = compute_status(_ev(), NOW)
    assert st == "unverified" and reason == "no dates published" and dr is None


def test_days_remaining_uses_deadline_then_start():
    ev = _ev(start_date=TODAY + timedelta(days=10),
             registration_deadline=NOW + timedelta(days=4))
    assert compute_status(ev, NOW)[2] == 4
    ev2 = _ev(start_date=TODAY + timedelta(days=7))
    assert compute_status(ev2, NOW)[2] == 7
