"""Devfolio source: fetch https://devfolio.co/hackathons as markdown + links.

Cards live under ## Open / ## Upcoming / ## Past. We skip Past. 'No Restrictions'
is the THEME field, never eligibility. Card URLs are the *.devfolio.co subdomain
links, which arrive in document order matching the cards.

Detail pages (deadline/prize/team size/eligibility) are intentionally deferred
(the plan's designated cut); missing fields stay 'not stated'.
"""
from __future__ import annotations

import re
from datetime import datetime, time
from urllib.parse import urlparse

from .. import config
from ..models import RawEvent
from ..normalize import parse_devfolio_date
from . import SourceContext

LIST_URL = "https://devfolio.co/hackathons"
_MODES = {"online", "offline", "hybrid", "digital", "in-person"}
_STATUSES = {"open", "upcoming", "ended"}


def _parse_cards(md: str) -> list[tuple[str, str, list[str]]]:
    cards: list[tuple[str, str, list[str]]] = []
    section = ""
    name = None
    body: list[str] = []

    def flush():
        nonlocal name, body
        if name is not None:
            cards.append((section, name, body))
        name, body = None, []

    for raw_ln in md.splitlines():
        ln = raw_ln.strip()
        if ln.startswith("### "):
            flush()
            name = ln[4:].strip()
        elif ln.startswith("## "):
            flush()
            section = ln[3:].strip().lower()
        elif ln and name is not None:
            body.append(ln)
    flush()
    return cards


def _classify(body: list[str]):
    mode = status = date_line = None
    themes: list[str] = []
    seen_theme = False
    for b in body:
        low = b.lower()
        if low == "hackathon":
            continue
        if low == "theme":
            seen_theme = True
            continue
        if re.match(r"\+\s*\d[\d,]*\s+particip", low):
            continue
        if low in _MODES:
            mode = b
            continue
        if low in _STATUSES:
            status = b
            continue
        m = re.search(r"\b(starts|opens)\s+(\d{1,2}/\d{1,2}/\d{2,4})", low)
        if m:
            date_line = (m.group(1), m.group(2))
            continue
        if seen_theme:
            themes.append(b)
    return mode, status, date_line, themes


def _subdomain_links(links) -> list[str]:
    out = []
    for l in links or []:
        url = l if isinstance(l, str) else getattr(l, "url", None) or str(l)
        host = urlparse(url).hostname or ""
        if host.endswith(".devfolio.co") and host != "www.devfolio.co":
            if url not in out:
                out.append(url)
    return out


async def collect(ctx: SourceContext) -> list[RawEvent]:
    resp = await ctx.client.fetch([LIST_URL], links=True)
    if not resp.results:
        return []
    r = resp.results[0]
    cards = _parse_cards(r.text or "")
    links = _subdomain_links(r.links or [])

    out: list[RawEvent] = []
    for idx, (section, name, body) in enumerate(cards):
        url = links[idx] if idx < len(links) else None  # order-aligned
        if section == "past":
            continue
        if not name:
            continue
        mode, status, date_line, themes = _classify(body)

        start_iso = reg_opens_iso = None
        if date_line:
            kind, dstr = date_line
            d = parse_devfolio_date(dstr)
            if d:
                if kind == "opens":
                    reg_opens_iso = datetime.combine(d, time(0, 0), tzinfo=config.IST).isoformat()
                else:
                    start_iso = d.isoformat()

        status_hint = "opens_later" if section == "upcoming" else (
            "open" if (status or "").lower() == "open" else (status or "").lower() or None)

        out.append(RawEvent(
            source="devfolio",
            source_url=url or LIST_URL,
            event_name=name,
            type="hackathon",
            start_date=start_iso,
            registration_opens=reg_opens_iso,
            mode=mode,
            themes=themes,
            event_url=url or LIST_URL,
            registration_url=url,
            status_hint=status_hint,
        ))
    return out
