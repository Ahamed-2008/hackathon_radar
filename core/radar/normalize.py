"""Date parsing (-> ISO, IST), mode/region normalisation, window filter.

Each source converts its native date strings to ISO using the parsers here and
stores them on the RawEvent; `build_event` then parses those ISO strings
uniformly and applies mode/region normalisation. Keeping one function per
source format in one place makes them straightforward to unit-test
(tests/test_dates.py).
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Optional

from dateutil import parser as dtparser

from . import config
from .models import Event, Mode, RawEvent, SourceLink, make_event_id

_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}

# Rough India detection for region tagging (state/UT names + country codes).
_INDIA_TOKENS = {
    "india", " in", ",in", "bharat",
    "tamil nadu", "karnataka", "kerala", "maharashtra", "delhi", "punjab",
    "telangana", "andhra", "gujarat", "rajasthan", "west bengal", "bengal",
    "uttar pradesh", "madhya pradesh", "bihar", "haryana", "odisha", "goa",
    "assam", "jharkhand", "chhattisgarh", "uttarakhand", "himachal",
    "bengaluru", "bangalore", "chennai", "mumbai", "pune", "hyderabad",
    "kolkata", "vellore", "coimbatore", "ahmedabad", "jaipur", "noida",
    "gurugram", "gurgaon", "patiala", "rajpura", "mohali", "indore",
}


# ---- Date parsers (one per source format) ----------------------------------
def parse_devfolio_date(s: str) -> Optional[date]:
    """Devfolio 'Starts 16/12/26' / 'Opens 30/01/27' / '16/12/26' (DD/MM/YY)."""
    if not s:
        return None
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", s)
    if not m:
        return None
    d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if y < 100:
        y += 2000
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def parse_devpost_range(s: str) -> tuple[Optional[date], Optional[date]]:
    """Devpost 'Nov 19 - Dec 14, 2026' or 'Dec 02 - 14, 2026' (year on the end).

    The trailing year applies to both ends; if the start month is later than
    the end month the start belongs to the previous year (Dec -> Jan wrap).
    """
    if not s:
        return None, None
    parts = s.split(" - ")
    if len(parts) != 2:
        # single date fallback
        try:
            d = dtparser.parse(s, dayfirst=False).date()
            return d, d
        except Exception:
            return None, None
    left, right = parts[0].strip(), parts[1].strip()

    # End has ", YYYY".
    ym = re.search(r"(\d{4})", right)
    end_year = int(ym.group(1)) if ym else None

    def month_day(txt):
        mm = re.search(r"([A-Za-z]{3,9})\s+(\d{1,2})", txt)
        if mm:
            return _MONTHS.get(mm.group(1)[:3].lower()), int(mm.group(2))
        dd = re.search(r"\b(\d{1,2})\b", txt)
        return None, (int(dd.group(1)) if dd else None)

    e_month, e_day = month_day(right)
    s_month, s_day = month_day(left)
    if s_month is None:
        s_month = e_month
    if e_month is None:
        e_month = s_month  # 'Dec 02 - 14, 2026' (end month implied by start)

    if end_year is None or e_month is None or e_day is None:
        return None, None
    end = _safe_date(end_year, e_month, e_day)

    start_year = end_year
    if s_month is not None and e_month is not None and s_month > e_month:
        start_year = end_year - 1
    start = _safe_date(start_year, s_month, s_day) if s_month and s_day else None
    return start, end


def parse_ctftime_utc(start_iso: str, finish_iso: str) -> tuple[Optional[datetime], Optional[datetime]]:
    """CTFtime API ISO datetimes (UTC, e.g. '2026-12-17T19:00:00+00:00') -> IST."""
    def to_ist(x):
        if not x:
            return None
        try:
            dt = datetime.fromisoformat(x)
        except Exception:
            return None
        return dt.astimezone(config.IST)
    return to_ist(start_iso), to_ist(finish_iso)


def parse_mlh_range(s: str, season_year: int) -> tuple[Optional[date], Optional[date]]:
    """MLH yearless 'JAN 08 - 10' / 'JAN 31 - FEB 02' using the season rule.

    In season Y, months Aug-Dec -> Y-1, Jan-Jul -> Y. A later end month than
    start means a January wrap into the next year.
    """
    if not s:
        return None, None
    s = s.strip()
    m = re.match(
        r"([A-Za-z]{3,9})\s+(\d{1,2})\s*[-–]\s*(?:([A-Za-z]{3,9})\s+)?(\d{1,2})",
        s,
    )
    if not m:
        return None, None
    s_mon = _MONTHS.get(m.group(1)[:3].lower())
    s_day = int(m.group(2))
    e_mon = _MONTHS.get(m.group(3)[:3].lower()) if m.group(3) else s_mon
    e_day = int(m.group(4))
    if not s_mon or not e_mon:
        return None, None

    def year_for(month):
        return season_year - 1 if month >= 8 else season_year

    s_year = year_for(s_mon)
    e_year = year_for(e_mon)
    start = _safe_date(s_year, s_mon, s_day)
    end = _safe_date(e_year, e_mon, e_day)
    if start and end and end < start:  # Dec 31 -> Jan 01 wrap
        end = _safe_date(e_year + 1, e_mon, e_day)
    return start, end


def parse_unstop_iso(s: str) -> Optional[datetime]:
    """Unstop ISO '2027-02-06T18:36:00+05:30' (already IST-offset)."""
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace(" GMT+0530", "+05:30").replace(" ", "T", 1)) \
            if "GMT" in s else datetime.fromisoformat(s)
    except Exception:
        try:
            dt = dtparser.parse(s)
        except Exception:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=config.IST)
    return dt.astimezone(config.IST)


def _safe_date(y: int, m: int, d: int) -> Optional[date]:
    try:
        return date(y, m, d)
    except (ValueError, TypeError):
        return None


# ---- Mode / region ---------------------------------------------------------
def normalize_mode(s: Optional[str]) -> Mode:
    if not s:
        return "not stated"
    t = s.strip().lower()
    if any(k in t for k in ("offline", "in-person", "in person", "onsite", "on-site")):
        return "onsite"
    if any(k in t for k in ("online", "digital", "virtual", "remote")):
        return "online"
    if "hybrid" in t:
        return "hybrid"
    return "not stated"


def is_india(location: Optional[str]) -> bool:
    if not location:
        return False
    t = location.lower()
    return any(tok in t for tok in _INDIA_TOKENS)


def normalize_region(location: Optional[str]) -> Optional[str]:
    """Return a tidy region display string, or None if nothing usable."""
    if not location:
        return None
    t = location.strip()
    if not t or t.lower() in ("online", "digital", "virtual", "remote"):
        return None
    return t


# ---- Build Event from RawEvent ---------------------------------------------
def _as_date(s: Optional[str]) -> Optional[date]:
    if not s:
        return None
    try:
        return date.fromisoformat(s)
    except Exception:
        try:
            return datetime.fromisoformat(s).date()
        except Exception:
            return None


def _as_dt(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s)
    except Exception:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=config.IST)
    return dt.astimezone(config.IST)


_VALID_TYPES = {"hackathon", "workshop", "conference", "competition", "ctf", "other"}


def build_event(raw: RawEvent, now: datetime) -> Optional[Event]:
    """Convert a RawEvent (with ISO date strings) into a normalised Event.

    Returns None only if there is no usable name. Status and eligibility are
    left at their honest defaults ("unverified"/"unclear"); later stages fill
    them in.
    """
    name = (raw.event_name or "").strip()
    if not name:
        return None

    start = _as_date(raw.start_date)
    end = _as_date(raw.end_date)
    ev_type = raw.type if raw.type in _VALID_TYPES else "hackathon"
    event_url = raw.event_url or raw.source_url
    region = normalize_region(raw.region)

    return Event(
        id=make_event_id(name, start),
        event_name=name,
        organiser=raw.organiser or None,
        type=ev_type,  # type: ignore[arg-type]
        start_date=start,
        end_date=end,
        registration_deadline=_as_dt(raw.registration_deadline),
        registration_opens=_as_dt(raw.registration_opens),
        mode=normalize_mode(raw.mode),
        venue=raw.venue or None,
        region=region,
        eligibility_text=raw.eligibility_text or None,
        team_size=raw.team_size or None,
        fee=raw.fee or None,
        prize_pool=raw.prize_pool or None,
        prize_inr_estimate=getattr(raw, "prize_inr_estimate", None),
        themes=raw.themes or [],
        event_url=event_url,
        registration_url=raw.registration_url or None,
        sources=[SourceLink(source=raw.source, url=raw.source_url, retrieved_at=now)],
        retrieved_at=now,
        raw_text=raw.raw_text,
        status_hint=(raw.status_hint or None),
    )


def keep_in_window(ev: Event, today: date, window_days: int) -> bool:
    """Keep if the start date is within [today, today+window], or registration
    is still open and the start is within the window. Events with no dates at
    all are kept (they will carry status 'unverified')."""
    if ev.start_date is None and ev.registration_deadline is None and ev.end_date is None:
        return True  # no dates -> kept as unverified (spec edge case)
    horizon = today.toordinal() + window_days
    if ev.start_date is not None:
        return today.toordinal() <= ev.start_date.toordinal() <= horizon
    # No start date but has a deadline/end: keep if the deadline is in the future
    if ev.registration_deadline is not None:
        return ev.registration_deadline.date().toordinal() >= today.toordinal()
    if ev.end_date is not None:
        return ev.end_date.toordinal() >= today.toordinal()
    return True
