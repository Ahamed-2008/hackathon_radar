"""CTFtime source: prefers the JSON API (free fetch).

GET https://ctftime.org/api/v1/events/?limit=100 -> list of events with clean
ISO UTC start/finish, restrictions, onsite flag, organisers and prizes. We
convert UTC -> IST and tag every event type=ctf, themes=["security"].
"""
from __future__ import annotations

import json

from ..models import RawEvent
from ..normalize import parse_ctftime_utc
from . import SourceContext

API_URL = "https://ctftime.org/api/v1/events/?limit=100"


def _item_to_raw(it: dict) -> RawEvent | None:
    title = (it.get("title") or "").strip()
    if not title:
        return None

    start_dt, finish_dt = parse_ctftime_utc(it.get("start") or "", it.get("finish") or "")
    onsite = bool(it.get("onsite"))
    restrictions = (it.get("restrictions") or "").strip() or None
    organizers = it.get("organizers") or []
    organiser = (organizers[0].get("name") if organizers else None) or None

    url = it.get("url") or it.get("ctftime_url")
    ctftime_url = it.get("ctftime_url") or url

    return RawEvent(
        source="ctftime",
        source_url=ctftime_url,
        raw_text=(it.get("description") or None),
        event_name=title,
        organiser=organiser,
        type="ctf",
        start_date=start_dt.date().isoformat() if start_dt else None,
        end_date=finish_dt.date().isoformat() if finish_dt else None,
        registration_deadline=None,  # CTFs have no separate deadline; status uses start
        mode=("onsite" if onsite else "online"),
        region=(it.get("location") or None),
        venue=(it.get("location") or None) if onsite else None,
        eligibility_text=restrictions,
        prize_pool=(it.get("prizes") or None),
        themes=["security"],
        event_url=url,
        registration_url=url,
        status_hint="open",  # upcoming CTFs; refined by the status rule in M3
    )


async def collect(ctx: SourceContext) -> list[RawEvent]:
    resp = await ctx.client.fetch([API_URL], links=False)
    if not resp.results:
        return []
    try:
        data = json.loads(resp.results[0].text or "[]")
    except Exception:
        return []
    if not isinstance(data, list):
        return []
    return [r for it in data if (r := _item_to_raw(it))]
