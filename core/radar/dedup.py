"""Fuzzy de-duplication across sources, keeping every source link.

Two events are the same when their normalised names are a close fuzzy match and
their start dates are close (section 6):
  * both have a start date: token_set_ratio >= 88 AND |start diff| <= 3 days
  * at least one has no start date: token_set_ratio >= 95

Merged fields take the first non-null value in source-preference order
(unstop > devfolio > devpost > luma > mlh > ctftime); every SourceLink is kept.
"""
from __future__ import annotations

import re
from typing import Optional

from rapidfuzz import fuzz

from .models import Event, SourceLink, make_event_id

NAME_RATIO = 88
NAME_RATIO_NODATE = 95
DATE_WINDOW_DAYS = 3

SOURCE_PRIORITY = {"unstop": 0, "devfolio": 1, "devpost": 2, "luma": 3, "mlh": 4, "ctftime": 5}

# Version-like roman numerals to drop (kept explicit to avoid eating words like 'ml').
_ROMAN = {
    "ii", "iii", "iv", "vi", "vii", "viii", "ix", "xi", "xii", "xiii", "xiv",
    "xv", "xvi", "xvii", "xviii", "xix", "xx",
}
_NOISE = {"season", "edition"}

_MERGE_SCALARS = [
    "organiser", "start_date", "end_date", "registration_deadline",
    "registration_opens", "venue", "region", "eligibility_text", "team_size",
    "fee", "prize_pool", "prize_inr_estimate", "event_url", "registration_url",
    "status_hint", "raw_text", "type",
]


def normalize_name(name: str) -> str:
    """Lowercase, strip punctuation, drop year/version/season/edition tokens."""
    s = (name or "").lower()
    s = re.sub(r"[^a-z0-9\s]", " ", s)  # 'test hack 5.0' -> 'test hack 5 0'
    out = []
    for t in s.split():
        if re.fullmatch(r"20\d{2}", t):        # 2026, 2027
            continue
        if re.fullmatch(r"2k\d{2}", t):        # 2k27
            continue
        if re.fullmatch(r"\d+", t):            # standalone numbers incl. version digits
            continue
        if re.fullmatch(r"s\d+", t):           # s4
            continue
        if t in _ROMAN or t in _NOISE:
            continue
        out.append(t)
    return " ".join(out).strip()


def _src_of(ev: Event) -> str:
    return ev.sources[0].source if ev.sources else "zzz"


def _is_empty(v) -> bool:
    return v is None or v == "" or v == [] or v == "not stated"


def _name_ratio(na: str, nb: str) -> float:
    # token_set_ratio handles word re-ordering; the despaced ratio handles
    # spacing differences ('test hack' vs 'testhack').
    return max(
        fuzz.token_set_ratio(na, nb),
        fuzz.ratio(na.replace(" ", ""), nb.replace(" ", "")),
    )


def _same_event(a: Event, b: Event) -> bool:
    na, nb = normalize_name(a.event_name), normalize_name(b.event_name)
    if not na or not nb:
        return False
    ratio = _name_ratio(na, nb)
    if a.start_date and b.start_date:
        return ratio >= NAME_RATIO and abs((a.start_date - b.start_date).days) <= DATE_WINDOW_DAYS
    return ratio >= NAME_RATIO_NODATE


def _merge(cluster: list[Event]) -> Event:
    ordered = sorted(cluster, key=lambda e: SOURCE_PRIORITY.get(_src_of(e), 99))
    merged = ordered[0].model_copy(deep=True)

    for field in _MERGE_SCALARS:
        if _is_empty(getattr(merged, field)):
            for e in ordered[1:]:
                v = getattr(e, field)
                if not _is_empty(v):
                    setattr(merged, field, v)
                    break

    # mode: prefer any concrete mode over 'not stated'
    if merged.mode == "not stated":
        for e in ordered[1:]:
            if e.mode != "not stated":
                merged.mode = e.mode
                break

    # themes: union, order-preserving
    themes: list[str] = []
    for e in ordered:
        for t in e.themes:
            if t not in themes:
                themes.append(t)
    merged.themes = themes

    # every source link, de-duplicated by (source, url)
    links: list[SourceLink] = []
    seen = set()
    for e in ordered:
        for l in e.sources:
            key = (l.source, l.url)
            if key not in seen:
                seen.add(key)
                links.append(l)
    merged.sources = links

    merged.id = make_event_id(merged.event_name, merged.start_date)
    return merged


def dedup_events(events: list[Event]) -> list[Event]:
    clusters: list[list[Event]] = []
    for ev in events:
        for cl in clusters:
            if _same_event(ev, cl[0]):
                cl.append(ev)
                break
        else:
            clusters.append([ev])
    return [_merge(cl) if len(cl) > 1 else cl[0] for cl in clusters]
