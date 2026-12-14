"""Luma source: search (location IN) -> keep lu.ma/luma.com hosts -> fetch pages
-> ONE batched Gemini call to extract fields.

City/discover pages geo-redirect, so we only use event pages found via search.
Venue is often 'Register to See Address', so it stays 'not stated'. Closed
marker: "isn't accepting registrations" / "past event". If Gemini is
unavailable we keep the search snippets as unverified events (the plan's
designated degradation).
"""
from __future__ import annotations

import json
from urllib.parse import urlparse

from .. import llm
from ..models import RawEvent
from . import SourceContext

MAX_QUERIES = 4
MAX_PAGES = 12
_CLOSED_MARKERS = ("isn't accepting registrations", "isn’t accepting registrations",
                   "past event", "registration closed")

_INTEREST_TERMS = {
    "ai_ml": "AI", "web": "web dev", "web3": "blockchain web3", "security": "cybersecurity",
    "design": "design", "mobile": "mobile", "data": "data science",
    "iot_hardware": "hardware IoT", "open": "tech",
}


def _is_luma(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host.endswith("lu.ma") or host.endswith("luma.com")


def _queries(ctx: SourceContext) -> list[str]:
    qs = []
    for interest in ctx.profile.interests:
        term = _INTEREST_TERMS.get(interest, "tech")
        qs.append(f"{term} hackathon India lu.ma")
    region = ctx.profile.region or "India"
    qs.append(f"tech hackathon {region} lu.ma")
    # de-dup, preserve order, cap
    seen, out = set(), []
    for q in qs:
        if q not in seen:
            seen.add(q)
            out.append(q)
    return out[:MAX_QUERIES]


def _extract_prompt(pages: list[dict], today_iso: str) -> str:
    return (
        f"Today is {today_iso}. For each Luma event page below, extract fields "
        "using ONLY the page text. Return a JSON array of objects "
        "{idx, name, start_date, end_date, registration_deadline, mode, venue, "
        "country, eligibility_text, is_closed, date_quote}. Dates must be ISO "
        "(YYYY-MM-DD for days, full ISO for deadlines) resolved to the correct "
        "year given today's date; use null if a field is not stated. mode is one "
        'of "online","onsite","hybrid" or null. is_closed is true if the page says '
        'the event is past or not accepting registrations. date_quote is the exact '
        "sentence the start date came from, or null. Do not invent anything.\n"
        "Pages:\n" + json.dumps(pages, ensure_ascii=False)
    )


async def collect(ctx: SourceContext) -> list[RawEvent]:
    # ---- search -> candidate event URLs --------------------------------
    urls: list[str] = []
    titles: dict[str, str] = {}
    for q in _queries(ctx):
        try:
            resp = await ctx.client.search(q, location="IN", page=0)
        except Exception:
            continue
        for r in resp.results:
            if _is_luma(r.url) and r.url not in titles:
                titles[r.url] = (r.title or "").strip()
                urls.append(r.url)
        if len(urls) >= MAX_PAGES:
            break
    urls = urls[:MAX_PAGES]
    if not urls:
        return []

    # ---- fetch event pages --------------------------------------------
    fetched = await ctx.client.fetch(urls, links=False)
    pages, page_meta = [], []
    for i, res in enumerate(fetched.results):
        text = res.text or ""
        pages.append({"idx": i, "url": res.url, "text": text[:4000]})
        page_meta.append({"url": res.url, "text": text})

    # ---- degrade: no Gemini -> keep snippets as unverified -------------
    if not llm.available():
        return [
            RawEvent(source="luma", source_url=p["url"], event_url=p["url"],
                     registration_url=p["url"], event_name=titles.get(p["url"]) or "Luma event",
                     type="hackathon", status_hint=None)
            for p in page_meta
        ]

    # ---- one batched Gemini extraction --------------------------------
    result = await llm.generate_json(_extract_prompt(pages, ctx.today.isoformat()))
    by_idx = {}
    if isinstance(result, list):
        by_idx = {int(r["idx"]): r for r in result if isinstance(r, dict) and "idx" in r}

    out: list[RawEvent] = []
    for i, meta in enumerate(page_meta):
        ext = by_idx.get(i, {})
        text_low = (meta["text"] or "").lower()
        closed = bool(ext.get("is_closed")) or any(m in text_low for m in _CLOSED_MARKERS)
        name = (ext.get("name") or titles.get(meta["url"]) or "").strip()
        if not name:
            continue
        venue = ext.get("venue")
        if venue and "register to see" in venue.lower():
            venue = None
        out.append(RawEvent(
            source="luma",
            source_url=meta["url"],
            raw_text=meta["text"] or None,
            event_name=name,
            type="hackathon",
            start_date=ext.get("start_date"),
            end_date=ext.get("end_date"),
            registration_deadline=ext.get("registration_deadline"),
            mode=ext.get("mode"),
            venue=venue,
            region=ext.get("country"),
            eligibility_text=ext.get("eligibility_text"),
            event_url=meta["url"],
            registration_url=meta["url"],
            status_hint="closed" if closed else "open",
        ))
    return out
