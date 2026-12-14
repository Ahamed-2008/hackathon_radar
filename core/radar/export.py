"""Exports: CSV, JSON, ICS and a WhatsApp-style digest.

raw_text and the internal status_hint are never exported. ICS all-day events use
naive dates (a hackathon date is timezone-agnostic) to avoid an IST->UTC
off-by-one.
"""
from __future__ import annotations

import csv
import io
from datetime import datetime

from ics import Calendar, Event as IcsEvent

from .models import Event, RunState

_EXCLUDE = {"raw_text", "status_hint"}

CSV_COLUMNS = [
    "event_name", "type", "status", "status_reason", "start_date", "end_date",
    "registration_deadline", "days_remaining", "mode", "venue", "region",
    "eligibility_label", "eligibility_reason", "quote_verified",
    "team_size", "fee", "prize_pool", "prize_inr_estimate", "themes",
    "score", "registration_url", "event_url", "sources",
]


def _fmt_date(d) -> str:
    return d.isoformat() if d else ""


def to_json(run: RunState) -> dict:
    return {
        "run_id": run.run_id,
        "generated_at": datetime.now().astimezone().isoformat(),
        "events": [e.model_dump(mode="json", exclude=_EXCLUDE) for e in run.events],
        "excluded": [e.model_dump(mode="json", exclude=_EXCLUDE) for e in run.excluded],
    }


def _row(ev: Event) -> dict:
    return {
        "event_name": ev.event_name,
        "type": ev.type,
        "status": ev.status,
        "status_reason": ev.status_reason,
        "start_date": _fmt_date(ev.start_date),
        "end_date": _fmt_date(ev.end_date),
        "registration_deadline": ev.registration_deadline.isoformat() if ev.registration_deadline else "",
        "days_remaining": "" if ev.days_remaining is None else ev.days_remaining,
        "mode": ev.mode,
        "venue": ev.venue or "",
        "region": ev.region or "",
        "eligibility_label": ev.eligibility_label,
        "eligibility_reason": ev.eligibility_reason,
        "quote_verified": ev.quote_verified,
        "team_size": ev.team_size or "",
        "fee": ev.fee or "",
        "prize_pool": ev.prize_pool or "",
        "prize_inr_estimate": "" if ev.prize_inr_estimate is None else ev.prize_inr_estimate,
        "themes": "; ".join(ev.themes or []),
        "score": "" if ev.score is None else ev.score,
        "registration_url": ev.registration_url or "",
        "event_url": ev.event_url,
        "sources": "; ".join(f"{s.source}:{s.url}" for s in ev.sources),
    }


def to_csv(run: RunState) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=CSV_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    for ev in run.events + run.excluded:
        writer.writerow(_row(ev))
    return buf.getvalue()


def to_ics(run: RunState) -> str:
    cal = Calendar()
    for ev in run.events:
        url = ev.registration_url or ev.event_url
        desc_bits = [f"Status: {ev.status}", f"Eligibility: {ev.eligibility_label}"]
        if url:
            desc_bits.append(f"Link: {url}")
        description = " | ".join(desc_bits)

        if ev.start_date:
            e = IcsEvent(name=ev.event_name, description=description, url=url)
            e.begin = datetime(ev.start_date.year, ev.start_date.month, ev.start_date.day)
            e.make_all_day()
            if ev.end_date and ev.end_date >= ev.start_date:
                # ics all-day end is exclusive; +1 day covers the final day
                from datetime import timedelta
                end = ev.end_date + timedelta(days=1)
                e.end = datetime(end.year, end.month, end.day)
            cal.events.add(e)

        if ev.registration_deadline:
            d = ev.registration_deadline.date()
            dl = IcsEvent(name=f"Deadline: {ev.event_name}", description=f"Registration deadline. {description}", url=url)
            dl.begin = datetime(d.year, d.month, d.day)
            dl.make_all_day()
            cal.events.add(dl)
    return cal.serialize()


def to_digest(run: RunState, n: int = 10) -> str:
    p = run.profile
    retrieved = run.finished_at or run.started_at
    lines = [
        f"*Hackathon Radar* — top {min(n, len(run.events))} for a "
        f"{p.institution} student (year {p.year_of_study}, team of {p.team_size})",
        f"interests: {', '.join(p.interests)}",
        f"retrieved {retrieved.strftime('%d %b %Y, %H:%M')} IST",
        "",
    ]
    for i, ev in enumerate(run.events[:n], 1):
        if ev.registration_deadline:
            dl = ev.registration_deadline.strftime("%d %b %Y")
        elif ev.start_date:
            dl = f"starts {ev.start_date.strftime('%d %b %Y')}"
        else:
            dl = "not stated"
        if ev.days_remaining is not None and ev.days_remaining >= 0:
            left = f"{ev.days_remaining} day{'s' if ev.days_remaining != 1 else ''} left"
        else:
            left = ""
        meta = " · ".join(b for b in (dl, left, ev.mode, ev.eligibility_label) if b)
        link = ev.registration_url or ev.event_url
        lines.append(f"{i}. *{ev.event_name}*")
        lines.append(f"   {meta}")
        lines.append(f"   {link}")
    lines.append("")
    lines.append("⚠ Dates and rules can change — confirm on the official page before acting.")
    return "\n".join(lines)
