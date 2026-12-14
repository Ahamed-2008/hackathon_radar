"""Ranking: weighted score (interest 40, urgency 25, fit 20, prize 15) with a
breakdown and a templated one-line explanation (no LLM). Not-eligible events are
not dropped — they are returned in a separate `excluded` list.
"""
from __future__ import annotations

import math
import re
from typing import Optional

from .models import Event, Profile
from .normalize import is_india

# USD->INR is only used upstream; prizes here are already INR estimates.
_PRIZE_LOG_MAX = math.log10(10_000_000 + 1)  # ~1 crore caps the prize score

INTEREST_KEYWORDS = {
    "ai_ml": ["ai", "ml", "genai", "gen ai", "llm", "agent", "machine learning",
              "deep learning", "artificial intelligence", "neural"],
    "web": ["web", "frontend", "front-end", "fullstack", "full-stack", "backend", "website"],
    # 'crypto' omitted on purpose: in CTFs it means cryptography, not cryptocurrency.
    "web3": ["blockchain", "web3", "ethereum", "cryptocurrency", "solidity", "defi", "nft"],
    "security": ["ctf", "security", "cyber", "infosec", "hacking", "pentest", "exploit"],
    "design": ["design", "ui", "ux", "figma", "product design"],
    "mobile": ["mobile", "android", "ios", "flutter", "react native", "app dev"],
    "data": ["data", "analytics", "dataset", "data science", "big data", "visualization"],
    "iot_hardware": ["iot", "hardware", "embedded", "robotics", "arduino", "sensor", "drone"],
    "open": [],
}
_PRETTY = {
    "ai_ml": "AI/ML", "web": "web", "web3": "web3", "security": "security",
    "design": "design", "mobile": "mobile", "data": "data", "iot_hardware": "IoT/hardware",
    "open": "open theme",
}
_OPEN_THEME_WORDS = ("no restrictions", "open innovation", "open theme", "any theme", "all themes")

# Pre-compile word-boundary matchers per interest (substring matching would let
# 'ui' match 'build' and 'web' match 'web3').
_INTEREST_RE = {
    k: re.compile(r"\b(" + "|".join(re.escape(w) for w in kws) + r")\b")
    for k, kws in INTEREST_KEYWORDS.items() if kws
}


def _team_bounds(team_size: Optional[str]) -> Optional[tuple[int, int]]:
    if not team_size:
        return None
    nums = [int(n) for n in re.findall(r"\d+", team_size)]
    return (min(nums), max(nums)) if nums else None


def _keyword_bag(ev: Event) -> str:
    parts = [ev.event_name or "", " ".join(ev.themes or [])]
    if ev.raw_text:
        parts.append(ev.raw_text[:500])
    return " ".join(parts).lower()


def _interest_score(ev: Event, profile: Profile) -> tuple[float, list[str]]:
    bag = _keyword_bag(ev)
    matched: list[str] = []
    for interest in profile.interests:
        if interest == "open":
            matched.append("open")
            continue
        rx = _INTEREST_RE.get(interest)
        if rx and rx.search(bag):
            matched.append(interest)
    base = len(matched) / len(profile.interests) if profile.interests else 0.0
    if base == 0.0:
        themes_low = " ".join(ev.themes or []).lower()
        if any(w in themes_low for w in _OPEN_THEME_WORDS):
            base = 0.3  # open-theme partial credit
    return base * 40.0, [m for m in matched if m != "open"]


def _urgency_score(ev: Event) -> float:
    if ev.status in ("closed", "cancelled"):
        return 0.0
    dr = ev.days_remaining
    if dr is None:
        return 0.3 * 25.0
    if dr <= 0:
        return 0.0
    if dr <= 3:
        f = 1.0
    elif dr >= 60:
        f = 0.2
    else:
        f = 1.0 - (dr - 3) / (60 - 3) * 0.8
    return f * 25.0


def _fit_score(ev: Event, profile: Profile) -> float:
    subs: list[float] = []
    # mode preference
    if ev.mode in profile.mode_pref:
        subs.append(1.0)
    elif ev.mode == "not stated":
        subs.append(0.5)
    else:
        subs.append(0.0)
    # region / travel
    if ev.mode == "online":
        subs.append(1.0)
    elif profile.region and ev.region and (
        profile.region.lower() in ev.region.lower() or ev.region.lower() in profile.region.lower()
    ):
        subs.append(1.0)
    elif ev.region is None:
        subs.append(0.5)
    elif is_india(ev.region):
        subs.append(0.6)
    else:
        subs.append(0.2)  # abroad, onsite
    # team size
    bounds = _team_bounds(ev.team_size)
    if bounds:
        lo, hi = bounds
        subs.append(1.0 if lo <= profile.team_size <= hi else 0.0)
    else:
        subs.append(0.5)
    return (sum(subs) / len(subs)) * 20.0


def _prize_score(ev: Event) -> float:
    p = ev.prize_inr_estimate or 0
    if p <= 0:
        return 0.0
    return min(math.log10(p + 1) / _PRIZE_LOG_MAX, 1.0) * 15.0


def _explanation(ev: Event, matched: list[str], total: float) -> str:
    bits: list[str] = []
    if matched:
        bits.append("matches " + " + ".join(_PRETTY.get(m, m) for m in matched))
    dr = ev.days_remaining
    if ev.status not in ("closed", "cancelled") and dr is not None and dr >= 0:
        noun = "registration closes" if ev.registration_deadline else "starts"
        bits.append(f"{noun} in {dr} day" + ("s" if dr != 1 else ""))
    if ev.mode == "online":
        bits.append("online, no travel")
    elif ev.region:
        bits.append(f"in {ev.region}")
    if (ev.prize_inr_estimate or 0) >= 100000:
        bits.append("notable prize")
    if ev.status == "closed":
        bits.append("but registration appears closed")
    prefix = "Ranked high" if total >= 60 else ("Ranked medium" if total >= 35 else "Ranked lower")
    return f"{prefix}: " + ", ".join(bits) if bits else f"{prefix}."


def score_event(ev: Event, profile: Profile) -> tuple[float, dict[str, float], str, list[str]]:
    interest_pts, matched = _interest_score(ev, profile)
    urgency_pts = _urgency_score(ev)
    fit_pts = _fit_score(ev, profile)
    prize_pts = _prize_score(ev)
    total = round(interest_pts + urgency_pts + fit_pts + prize_pts, 1)
    breakdown = {
        "interest": round(interest_pts, 1),
        "urgency": round(urgency_pts, 1),
        "fit": round(fit_pts, 1),
        "prize": round(prize_pts, 1),
    }
    return total, breakdown, _explanation(ev, matched, total), matched


def preliminary_score(ev: Event, profile: Profile) -> float:
    return score_event(ev, profile)[0]


def rank_events(events: list[Event], profile: Profile) -> tuple[list[Event], list[Event]]:
    """Score every event; return (included_sorted, excluded_sorted).

    Not-eligible events go to `excluded`; everything else is `included`. Both
    are sorted by score descending.
    """
    for ev in events:
        total, breakdown, explanation, _ = score_event(ev, profile)
        ev.score = total
        ev.score_breakdown = breakdown
        ev.rank_explanation = explanation

    included = [e for e in events if e.eligibility_label != "not eligible"]
    excluded = [e for e in events if e.eligibility_label == "not eligible"]
    included.sort(key=lambda e: (e.score or 0), reverse=True)
    excluded.sort(key=lambda e: (e.score or 0), reverse=True)
    return included, excluded
