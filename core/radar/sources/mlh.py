"""MLH source: fetch https://mlh.io/seasons/{Y}/events as markdown + links.

Season rule: Y = today.year+1 if today.month>=7 else today.year; fetch Y and
Y+1, and use only '## Upcoming Events'. Yearless dates ('JAN 08 - 10') are
resolved with the season rule in normalize.parse_mlh_range. Tags follow the
location; 'High School' -> not eligible for a college student. Event URLs come
from the links' utm_content=<Event Name>.
"""
from __future__ import annotations

import re
from urllib.parse import parse_qs, unquote, urlparse, urlunparse

from ..models import RawEvent
from ..normalize import parse_mlh_range
from . import SourceContext

SEASON_URL = "https://mlh.io/seasons/{y}/events"
_MODE_PREFIXES = [("in-person", "onsite"), ("in person", "onsite"),
                  ("digital", "online"), ("hybrid", "hybrid")]
_DATE_RE = re.compile(r"^[A-Za-z]{3,9}\s+\d{1,2}\s*[-–]", re.I)


def season_years(today) -> list[int]:
    y = today.year + 1 if today.month >= 7 else today.year
    return [y, y + 1]


def _norm_name(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def _link_map(links) -> dict[str, str]:
    """Map normalized event name (from utm_content) -> clean URL."""
    out: dict[str, str] = {}
    for l in links or []:
        url = l if isinstance(l, str) else getattr(l, "url", None) or str(l)
        try:
            parsed = urlparse(url)
            q = parse_qs(parsed.query)
        except Exception:
            continue
        name = q.get("utm_content", [None])[0]
        if not name:
            continue
        name = unquote(name).replace("+", " ")
        clean = urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", "", ""))
        out.setdefault(_norm_name(name), clean)
    return out


def _upcoming_section(md: str) -> list[str]:
    lines = [ln.strip() for ln in md.splitlines()]
    # keep lines from '## Upcoming Events' onward, dropping later '## ' sections
    out, grabbing = [], False
    for ln in lines:
        if ln.lower().startswith("## upcoming events"):
            grabbing = True
            continue
        if grabbing and ln.startswith("## ") and "upcoming" not in ln.lower():
            break
        if grabbing and ln:
            out.append(ln)
    return out


def _parse_season(md: str, links, season_year: int) -> list[RawEvent]:
    lines = _upcoming_section(md)
    header_idx = [i for i, ln in enumerate(lines) if ln.startswith("#### ")]
    lmap = _link_map(links)
    out: list[RawEvent] = []

    for k, h in enumerate(header_idx):
        name = lines[h][5:].strip()
        if not name:
            continue
        end = header_idx[k + 1] if k + 1 < len(header_idx) else len(lines)
        window = lines[h + 1:end]

        date_str = next((w for w in window if _DATE_RE.match(w)), None)
        tag_line = next((w for w in window
                         if any(w.lower().startswith(p) for p, _ in _MODE_PREFIXES)), None)
        # full location: a comma line with a trailing country code, else first comma line
        loc = next((w for w in window if re.search(r",\s*[A-Z]{2}$", w)), None) \
            or next((w for w in window if "," in w and w != date_str and w != tag_line), None)

        start, end_d = parse_mlh_range(date_str or "", season_year)

        mode = None
        tags_blob = ""
        if tag_line:
            low = tag_line.lower()
            for pref, m in _MODE_PREFIXES:
                if low.startswith(pref):
                    mode = m
                    tags_blob = tag_line[len(pref):]
                    break
        elig = "High School" if "high school" in (tags_blob or tag_line or "").lower() else None

        url = lmap.get(_norm_name(name))

        out.append(RawEvent(
            source="mlh",
            source_url=url or SEASON_URL.format(y=season_year),
            event_name=name,
            type="hackathon",
            start_date=start.isoformat() if start else None,
            end_date=end_d.isoformat() if end_d else None,
            mode=mode,
            region=loc,
            venue=loc if mode == "onsite" else None,
            eligibility_text=elig,
            themes=[],
            event_url=url or SEASON_URL.format(y=season_year),
            registration_url=url,
            status_hint="open",
        ))
    return out


async def collect(ctx: SourceContext) -> list[RawEvent]:
    years = season_years(ctx.today)
    url_to_year = {SEASON_URL.format(y=y): y for y in years}
    resp = await ctx.client.fetch(list(url_to_year), links=True)
    out: list[RawEvent] = []
    for res in resp.results:
        y = url_to_year.get(res.url)
        if y is None:  # fall back to parsing the year out of the requested URL
            m = re.search(r"/seasons/(\d{4})/", res.url or "")
            y = int(m.group(1)) if m else years[0]
        out += _parse_season(res.text or "", res.links or [], y)
    return out
