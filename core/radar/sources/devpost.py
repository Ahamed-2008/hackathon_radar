"""Devpost source: public JSON API (free fetch).

GET https://devpost.com/api/hackathons?order_by=deadline&status[]=open&page=N
until meta.total_count is covered (9/page). Also tries status[]=upcoming.
Fetched as markdown so the raw JSON body arrives in result.text.
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, time

from .. import config
from ..models import RawEvent
from ..normalize import parse_devpost_range
from . import SourceContext

OPEN_URL = "https://devpost.com/api/hackathons?order_by=deadline&status[]=open&page={n}"
UPCOMING_URL = "https://devpost.com/api/hackathons?order_by=deadline&status[]=upcoming&page={n}"
MAX_PAGES = 6  # ~53 open on 14 Dec 2026; keep it bounded


def _parse_body(text: str) -> dict:
    try:
        return json.loads(text or "{}")
    except Exception:
        return {}


def _prize_to_inr(stripped_prize: str) -> int | None:
    """Estimate INR. Devpost prizes are usually USD, but some are already ₹."""
    s = stripped_prize or ""
    m = re.search(r"[\d,]+", s)
    if not m:
        return None
    try:
        amount = int(m.group(0).replace(",", ""))
    except ValueError:
        return None
    if amount <= 0:
        return None
    already_inr = ("₹" in s) or ("rs" in s.lower()) or ("inr" in s.lower())
    return amount if already_inr else int(amount * config.USD_TO_INR_APPROX)


def _item_to_raw(it: dict) -> RawEvent | None:
    title = (it.get("title") or "").strip()
    if not title:
        return None

    dl = it.get("displayed_location") or {}
    icon = dl.get("icon")
    loc = dl.get("location")
    # 'globe' icon = online; a map pin = onsite at `loc`.
    mode_val = "online" if icon == "globe" else ("onsite" if loc else None)
    region_val = None if icon == "globe" else loc
    start, end = parse_devpost_range(it.get("submission_period_dates") or "")

    # Submission end == registration deadline (end of that day, IST).
    reg_deadline = None
    if end is not None:
        reg_deadline = datetime.combine(end, time(23, 59, 59), tzinfo=config.IST).isoformat()

    prize_raw = it.get("prize_amount") or ""
    prize_text = re.sub(r"<[^>]+>", "", prize_raw).strip() or None  # strip HTML spans
    prize_inr = _prize_to_inr(prize_text or "")

    themes = [t.get("name") for t in (it.get("themes") or []) if t.get("name")]

    elig_text = None
    if it.get("invite_only"):
        desc = (it.get("eligibility_requirement_invite_only_description") or "").strip()
        elig_text = f"Invite only. {desc}".strip() if desc else "Invite only."

    return RawEvent(
        source="devpost",
        source_url=it.get("url") or "https://devpost.com",
        raw_text=None,
        event_name=title,
        organiser=(it.get("organization_name") or "").strip() or None,
        type="hackathon",
        start_date=start.isoformat() if start else None,
        end_date=end.isoformat() if end else None,
        registration_deadline=reg_deadline,
        mode=mode_val,
        region=region_val,
        venue=region_val,
        eligibility_text=elig_text,
        prize_pool=prize_text,
        themes=themes,
        event_url=it.get("url"),
        registration_url=it.get("url"),
        status_hint=it.get("open_state"),
        # extras consumed by build_event / eligibility
        prize_inr_estimate=prize_inr,
        invite_only=bool(it.get("invite_only")),
    )


async def _collect_variant(ctx: SourceContext, url_tmpl: str, all_pages: bool) -> list[RawEvent]:
    first = await ctx.client.fetch([url_tmpl.format(n=1)], links=False)
    if not first.results:
        return []
    body = _parse_body(first.results[0].text)
    items = body.get("hackathons") or []
    out = [r for it in items if (r := _item_to_raw(it))]

    if all_pages:
        total = (body.get("meta") or {}).get("total_count") or 0
        per = (body.get("meta") or {}).get("per_page") or 9
        pages = min(math.ceil(total / per) if per else 1, MAX_PAGES)
        if pages > 1:
            urls = [url_tmpl.format(n=n) for n in range(2, pages + 1)]
            rest = await ctx.client.fetch(urls, links=False)
            for res in rest.results:
                b = _parse_body(res.text)
                for it in (b.get("hackathons") or []):
                    r = _item_to_raw(it)
                    if r:
                        out.append(r)
    return out


async def collect(ctx: SourceContext) -> list[RawEvent]:
    events = await _collect_variant(ctx, OPEN_URL, all_pages=True)
    try:
        events += await _collect_variant(ctx, UPCOMING_URL, all_pages=False)
    except Exception:
        pass  # upcoming is best-effort
    return events
