"""The data contract shared with the UI (section 4 of PLAN.md).

Changing these models is a breaking change for the frontend, so keep them in
sync with section 9's API shapes.
"""
from __future__ import annotations

import hashlib
import re
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

# ---- Literals --------------------------------------------------------------
Interest = Literal[
    "ai_ml", "web", "web3", "security", "design",
    "mobile", "data", "iot_hardware", "open",
]
Mode = Literal["online", "hybrid", "onsite", "not stated"]
Status = Literal["open", "opens_later", "closed", "cancelled", "unverified"]
EligLabel = Literal["eligible", "likely eligible", "not eligible", "unclear"]
EventType = Literal["hackathon", "workshop", "conference", "competition", "ctf", "other"]
SourceName = Literal["devfolio", "unstop", "devpost", "luma", "ctftime", "mlh"]

RunStatus = Literal["queued", "running", "done", "error"]


# ---- Profile ---------------------------------------------------------------
class Profile(BaseModel):
    institution: str = "VIT Vellore"
    year_of_study: int = Field(ge=1, le=5)
    team_size: int = Field(ge=1, le=6)
    interests: list[Interest] = Field(min_length=1)
    mode_pref: list[Mode] = ["online", "hybrid", "onsite"]
    region: Optional[str] = None            # e.g. "Tamil Nadu", "Bengaluru"
    window_days: int = 60
    women_only_ok: Optional[bool] = None    # None -> women-only events become "unclear"


# ---- Event-related models --------------------------------------------------
class SourceLink(BaseModel):
    source: str
    url: str
    retrieved_at: datetime


class Event(BaseModel):
    id: str                                  # stable hash of normalized name + start date
    event_name: str
    organiser: Optional[str] = None
    type: EventType = "other"
    start_date: Optional[date] = None        # ISO, IST
    end_date: Optional[date] = None
    registration_deadline: Optional[datetime] = None   # IST; None -> "not stated"
    registration_opens: Optional[datetime] = None      # for opens_later
    mode: Mode = "not stated"
    venue: Optional[str] = None
    region: Optional[str] = None
    eligibility_text: Optional[str] = None   # verbatim from source
    eligibility_label: EligLabel = "unclear"
    eligibility_reason: str = ""
    eligibility_quote: Optional[str] = None  # exact source sentence used
    quote_verified: bool = False
    team_size: Optional[str] = None          # as stated, e.g. "2-4"
    fee: Optional[str] = None
    prize_pool: Optional[str] = None         # as stated
    prize_inr_estimate: Optional[int] = None
    themes: list[str] = []
    event_url: str
    registration_url: Optional[str] = None
    sources: list[SourceLink] = []
    retrieved_at: datetime
    status: Status = "unverified"
    status_reason: str = ""
    days_remaining: Optional[int] = None
    score: Optional[float] = None
    score_breakdown: Optional[dict[str, float]] = None  # interest, urgency, fit, prize
    rank_explanation: Optional[str] = None
    raw_text: Optional[str] = None           # kept for quote verification; not exported
    status_hint: Optional[str] = None        # internal: source's own status word; not exported


class SourceReport(BaseModel):
    source: str
    ok: bool
    events_found: int = 0
    ms: int = 0
    tool_used: str = ""
    error: Optional[str] = None
    fallback_used: bool = False


class RawEvent(BaseModel):
    """Pre-normalisation shape emitted by a source `collect()`.

    Everything about the event itself is optional. Date fields hold the raw
    source strings; normalize.py converts them to IST dates/datetimes.
    """
    model_config = ConfigDict(extra="allow")

    # Provenance (always present)
    source: str
    source_url: str
    raw_text: Optional[str] = None

    # Event fields (all optional, raw)
    event_name: Optional[str] = None
    organiser: Optional[str] = None
    type: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    registration_deadline: Optional[str] = None
    registration_opens: Optional[str] = None
    mode: Optional[str] = None
    venue: Optional[str] = None
    region: Optional[str] = None
    eligibility_text: Optional[str] = None
    team_size: Optional[str] = None
    fee: Optional[str] = None
    prize_pool: Optional[str] = None
    themes: list[str] = []
    event_url: Optional[str] = None
    registration_url: Optional[str] = None
    # Source's own status word, e.g. "open"/"upcoming"/"ended"/"cancelled".
    status_hint: Optional[str] = None


class RunState(BaseModel):
    """What GET /api/runs/{run_id} returns."""
    run_id: str
    status: RunStatus = "queued"
    profile: Profile
    events: list[Event] = []
    excluded: list[Event] = []           # not-eligible events, kept with reasons
    sources: list[SourceReport] = []
    calls: dict[str, int] = {}
    started_at: datetime
    finished_at: Optional[datetime] = None


# ---- Helpers ---------------------------------------------------------------
def make_event_id(name: str, start: Optional[date]) -> str:
    """Stable id from a normalized name plus the start date (if any)."""
    norm = re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).strip()
    key = f"{norm}|{start.isoformat() if start else 'nodate'}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
