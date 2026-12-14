"""Eligibility labelling: rules first, then a batched LLM, then quote verification.

Rule-based labels store the matched source text as the quote (quote_verified=True).
LLM labels are only trusted if the returned quote is found verbatim in the
source text; otherwise the event is downgraded to 'unclear'
(quote_verified=False). Events with no eligibility text at all are 'unclear'
with the honest reason that the source states no rules. Nothing is ever
invented.
"""
from __future__ import annotations

import json
import re
from typing import Optional

from . import llm
from .models import EligLabel, Event, Profile

VALID_LABELS = {"eligible", "likely eligible", "not eligible", "unclear"}
LLM_BATCH = 20
_VIT_TOKENS = ("vit", "vellore institute", "vellore")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def quote_in_source(quote: Optional[str], *texts: Optional[str]) -> bool:
    """True if the (whitespace/case-normalised) quote appears in any source text."""
    q = _norm(quote or "")
    if len(q) < 4:
        return False
    haystack = _norm(" ".join(t for t in texts if t))
    return q in haystack


def _first_sentence_with(text: str, needle: str) -> str:
    for part in re.split(r"(?<=[.!?])\s+|\n+", text):
        if needle in part.lower():
            return part.strip()
    return text.strip()


def _team_bounds(team_size: Optional[str]) -> Optional[tuple[int, int]]:
    if not team_size:
        return None
    nums = [int(n) for n in re.findall(r"\d+", team_size)]
    if not nums:
        return None
    return (min(nums), max(nums))


def apply_rules(ev: Event, profile: Profile) -> Optional[tuple[EligLabel, str, Optional[str]]]:
    """Return (label, reason, quote) if a rule decides, else None (defer to LLM)."""
    text = ev.eligibility_text or ""
    low = _norm(text)

    # 1. Devpost invite-only
    if "invite only" in low or "invite-only" in low:
        return "not eligible", "invite only", _first_sentence_with(text, "invite")

    # 2. High school / school-students-only (MLH tag or text)
    if "high school" in low or "school students only" in low or "school student only" in low:
        return "not eligible", "restricted to school students", _first_sentence_with(text, "school")

    # 3. Women-only -> follows profile.women_only_ok
    if re.search(r"\bwomen[\s-]*only\b|\bonly (for )?women\b|\bfemale[\s-]*only\b", low):
        q = _first_sentence_with(text, "women") if "women" in low else _first_sentence_with(text, "female")
        if profile.women_only_ok is True:
            return "eligible", "women-only event; profile marks this acceptable", q
        if profile.women_only_ok is False:
            return "not eligible", "women-only event", q
        return "unclear", "women-only event; women_only_ok not set on the profile", q

    # 4. Named-institution restriction ("only for students of X")
    m = re.search(r"only (?:for|open to) students of ([^.;\n]+)", low)
    if m:
        inst = m.group(1)
        q = _first_sentence_with(text, "students of")
        if any(tok in inst for tok in _VIT_TOKENS):
            return "eligible", "restricted to VIT students (your institution)", q
        return "not eligible", f"restricted to students of {inst.strip()}", q

    # 5. Year-of-study restriction
    if "final year" in low or "final-year" in low:
        q = _first_sentence_with(text, "final year")
        if profile.year_of_study >= 4:
            return "eligible", "final-year only; you qualify", q
        return "not eligible", "final-year students only", q
    ym = re.search(r"(\d)(?:st|nd|rd|th)?\s*(?:and|,|&|to|-)\s*(\d)(?:st|nd|rd|th)?\s*year", low)
    if ym:
        lo, hi = sorted((int(ym.group(1)), int(ym.group(2))))
        q = _first_sentence_with(text, "year")
        if lo <= profile.year_of_study <= hi:
            return "likely eligible", f"open to years {lo}-{hi}; you qualify", q
        return "not eligible", f"restricted to years {lo}-{hi}", q

    # 6. Team-size range vs profile.team_size (uses the stated team_size field)
    bounds = _team_bounds(ev.team_size)
    if bounds and text:  # only decide from text-backed sources to keep a quote
        lo, hi = bounds
        if not (lo <= profile.team_size <= hi):
            return "not eligible", f"team of {profile.team_size} outside allowed {lo}-{hi}", \
                _first_sentence_with(text, "team")

    # 7. CTFtime restrictions
    if ev.sources and ev.sources[0].source == "ctftime" and text:
        if "academic" in low:
            return "likely eligible", "CTFtime: academic teams", text.strip()
        if "prequalif" in low:
            return "not eligible", "CTFtime: prequalified teams only", text.strip()
        if low == "open":
            return "likely eligible", "CTFtime: open to all teams", text.strip()

    return None


def _apply_llm_result(ev: Event, res: dict) -> None:
    label = res.get("label")
    label = label if label in VALID_LABELS else "unclear"
    reason = (res.get("reason") or "").strip()
    quote = res.get("quote")
    if quote and quote_in_source(quote, ev.eligibility_text, ev.raw_text):
        ev.eligibility_label = label  # type: ignore[assignment]
        ev.eligibility_reason = reason or "per source eligibility text"
        ev.eligibility_quote = quote
        ev.quote_verified = True
    else:
        ev.eligibility_label = "unclear"
        ev.eligibility_reason = "could not verify against source text"
        ev.eligibility_quote = quote
        ev.quote_verified = False


def _build_prompt(batch: list[Event], profile: Profile) -> str:
    rows = []
    for ev in batch:
        src_text = (ev.eligibility_text or ev.raw_text or "")[:1500]
        rows.append({"id": ev.id, "name": ev.event_name, "text": src_text})
    profile_desc = {
        "institution": profile.institution,
        "year_of_study": profile.year_of_study,
        "team_size": profile.team_size,
    }
    return (
        "You decide whether a student can enter each hackathon, using ONLY the "
        "provided text. Student profile: " + json.dumps(profile_desc) + ".\n"
        "For each event return an object {id, label, reason, quote}. "
        'label is one of "eligible","likely eligible","not eligible","unclear". '
        "The quote MUST be copied word-for-word from that event's text and must "
        "support the label. If eligibility cannot be determined from the text, "
        'use label "unclear" and set quote to null. Do not invent restrictions.\n'
        "Return a JSON array only.\n"
        "Events:\n" + json.dumps(rows, ensure_ascii=False)
    )


def relabel_with_rules(events: list[Event], profile: Profile) -> list[Event]:
    """Re-apply the (local, instant) rules for a new profile — used by /rerank so
    profile-dependent labels (team size, year, women_only_ok) update without a
    re-scrape or any LLM call. Existing LLM labels are kept when no rule fires."""
    for ev in events:
        decided = apply_rules(ev, profile)
        if decided:
            ev.eligibility_label, ev.eligibility_reason, ev.eligibility_quote = decided
            ev.quote_verified = True
    return events


async def label_events(events: list[Event], profile: Profile) -> list[Event]:
    todo_llm: list[Event] = []

    # Pass 1: rules (and the no-text default).
    for ev in events:
        decided = apply_rules(ev, profile)
        if decided:
            ev.eligibility_label, ev.eligibility_reason, ev.eligibility_quote = decided
            ev.quote_verified = True  # rule match is trusted
            continue
        if not (ev.eligibility_text or "").strip():
            ev.eligibility_label = "unclear"
            ev.eligibility_reason = "source states no eligibility rules"
            ev.quote_verified = False
            continue
        todo_llm.append(ev)

    # Pass 2: batched LLM over events that have text but no rule decided.
    if todo_llm and llm.available():
        for i in range(0, len(todo_llm), LLM_BATCH):
            batch = todo_llm[i:i + LLM_BATCH]
            result = await llm.generate_json(_build_prompt(batch, profile))
            by_id = {}
            if isinstance(result, list):
                by_id = {str(r.get("id")): r for r in result if isinstance(r, dict)}
            for ev in batch:
                res = by_id.get(str(ev.id))
                if res:
                    _apply_llm_result(ev, res)
                else:
                    ev.eligibility_label = "unclear"
                    ev.eligibility_reason = "model did not return a result for this event"
                    ev.quote_verified = False
    else:
        for ev in todo_llm:
            ev.eligibility_label = "unclear"
            ev.eligibility_reason = "eligibility text present but LLM unavailable; needs manual check"
            ev.quote_verified = False

    return events
