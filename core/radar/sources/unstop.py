"""Unstop source: unofficial public JSON API (free fetch). Parse defensively.

List is at data.data (Laravel paginator). Registration URL is the item's
seo_url. The HTML `details` field is stripped and kept as raw_text.
"""
from __future__ import annotations

import json

from ..models import RawEvent
from ..normalize import parse_unstop_iso
from . import SourceContext, strip_html

BASE = ("https://unstop.com/api/public/opportunity/search-result"
        "?opportunity=hackathons&per_page=30&oppstatus=open&page={n}")
MAX_PAGES = 3


def _parse_body(text: str) -> dict:
    try:
        return json.loads(text or "{}")
    except Exception:
        return {}


def _prizes(it: dict) -> tuple[str | None, int | None]:
    prizes = it.get("prizes") or []
    cash = []
    for p in prizes:
        try:
            c = int(p.get("cash") or 0)
        except (TypeError, ValueError):
            c = 0
        if c > 0:
            cash.append(c)
    if not cash:
        return None, None
    top = max(cash)
    total = sum(cash)
    return f"₹{top:,} (top prize)", total


def _team_size(it: dict) -> str | None:
    rr = it.get("regnRequirements") or {}
    lo, hi = rr.get("min_team_size"), rr.get("max_team_size")
    if lo and hi:
        return f"{lo}-{hi}" if lo != hi else str(lo)
    if lo or hi:
        return str(lo or hi)
    return None


def _item_to_raw(it: dict) -> RawEvent | None:
    title = (it.get("title") or "").strip()
    if not title:
        return None

    rr = it.get("regnRequirements") or {}
    reg_open = parse_unstop_iso(rr.get("start_regn_dt") or "")
    reg_deadline = parse_unstop_iso(rr.get("end_regn_dt") or "")
    end_dt = parse_unstop_iso(it.get("end_date") or "")

    region = (it.get("region") or "").strip()
    # Unstop's top-level `region` is the reliable mode signal ('online' or a
    # place); work_location_type is a code ('city'), not a mode.
    if region.lower() == "online":
        mode_val = "online"
    elif region:
        mode_val = "onsite"
    else:
        mode_val = None

    addr = it.get("address_with_country_logo") or {}
    city = (addr.get("city") or "").strip()
    state = (addr.get("state") or "").strip()
    loc_bits = [b for b in (city, state) if b]
    display_region = ", ".join(loc_bits) if loc_bits else (region if region.lower() != "online" else None)

    prize_text, prize_inr = _prizes(it)

    url = it.get("seo_url") or ("https://unstop.com/" + (it.get("public_url") or ""))
    details = strip_html(it.get("details"))

    is_open = bool(it.get("regn_open")) and (it.get("status") or "").upper() == "LIVE"

    fee = None
    if it.get("isPaid"):
        ps = it.get("payment_services") or []
        amt = ps[0].get("amount") if ps else None
        fee = f"₹{amt}" if amt else "Paid"

    return RawEvent(
        source="unstop",
        source_url=url,
        raw_text=details or None,
        event_name=title,
        organiser=((it.get("organisation") or {}).get("name") or "").strip() or None,
        type="hackathon",
        start_date=None,  # Unstop lists no event start date -> not stated
        end_date=end_dt.date().isoformat() if end_dt else None,
        registration_deadline=reg_deadline.isoformat() if reg_deadline else None,
        registration_opens=reg_open.isoformat() if reg_open else None,
        mode=mode_val,
        region=display_region,
        venue=None,
        eligibility_text=None,
        team_size=_team_size(it),
        fee=fee,
        prize_pool=prize_text,
        themes=[s.get("skill_name") or s.get("skill") for s in (it.get("required_skills") or [])
                if s.get("skill_name") or s.get("skill")][:8],
        event_url=url,
        registration_url=url,
        status_hint="open" if is_open else "closed",
        prize_inr_estimate=prize_inr,
    )


async def collect(ctx: SourceContext) -> list[RawEvent]:
    first = await ctx.client.fetch([BASE.format(n=1)], links=False)
    if not first.results:
        return []
    body = _parse_body(first.results[0].text)
    pag = body.get("data") or {}
    items = pag.get("data") or []
    out = [r for it in items if (r := _item_to_raw(it))]

    last_page = min(int(pag.get("last_page") or 1), MAX_PAGES)
    if last_page > 1:
        urls = [BASE.format(n=n) for n in range(2, last_page + 1)]
        rest = await ctx.client.fetch(urls, links=False)
        for res in rest.results:
            b = _parse_body(res.text)
            for it in ((b.get("data") or {}).get("data") or []):
                r = _item_to_raw(it)
                if r:
                    out.append(r)
    return out
