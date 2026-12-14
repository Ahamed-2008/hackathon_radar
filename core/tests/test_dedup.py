"""M3: fuzzy dedup. Fake inline events only."""
from __future__ import annotations

from datetime import date, datetime, timezone

from radar.dedup import dedup_events, normalize_name
from radar.models import Event, SourceLink

NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)


def _ev(name, src, start, url, **kw):
    return Event(
        id="tmp", event_name=name, event_url=url, retrieved_at=NOW,
        start_date=start,
        sources=[SourceLink(source=src, url=url, retrieved_at=NOW)],
        **kw,
    )


def test_normalize_name_strips_version_year_tokens():
    assert normalize_name("Test Hack 5.0") == "test hack"
    assert normalize_name("TESTHACK 2027") == "testhack"
    assert normalize_name("Diversion 2k27") == "diversion"
    assert normalize_name("ML Summit iii") == "ml summit"  # roman dropped, 'ml' kept


def test_merge_across_sources_keeps_both_links():
    a = _ev("Test Hack 5.0", "devfolio", date(2027, 1, 15), "https://a.devfolio.co/")
    b = _ev("TESTHACK 2027", "mlh", date(2027, 1, 16), "https://testhack.example/")
    out = dedup_events([a, b])
    assert len(out) == 1
    merged = out[0]
    assert {s.source for s in merged.sources} == {"devfolio", "mlh"}
    assert len(merged.sources) == 2


def test_not_merged_when_dates_far_apart():
    a = _ev("Test Hack 5.0", "devfolio", date(2027, 1, 1), "https://a/")
    b = _ev("Test Hack 6.0", "mlh", date(2027, 1, 21), "https://b/")  # 20 days apart
    out = dedup_events([a, b])
    assert len(out) == 2


def test_field_preference_prefers_higher_priority_source():
    # unstop > devfolio: unstop's non-null prize wins; devfolio fills the gap it lacks.
    uns = _ev("Test Hack", "unstop", date(2027, 1, 15), "https://unstop/x",
              prize_pool="₹100000", registration_deadline=None)
    dev = _ev("Test Hack", "devfolio", date(2027, 1, 15), "https://x.devfolio.co/",
              mode="online", prize_pool="₹999")
    out = dedup_events([uns, dev])
    assert len(out) == 1
    assert out[0].prize_pool == "₹100000"   # from unstop (higher priority)
    assert out[0].mode == "online"                # filled from devfolio


def test_no_date_requires_higher_ratio():
    # Identical normalised name, no dates -> merge (ratio >= 95).
    a = _ev("Winter Hack", "devpost", None, "https://a/")
    b = _ev("Winter Hack 2027", "mlh", None, "https://b/")
    assert len(dedup_events([a, b])) == 1
