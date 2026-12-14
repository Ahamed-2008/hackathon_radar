"""M5: ranking. The same fake event set ranked for two different profiles must
produce different top-3 orders (FR-3.5). Fake inline events only."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from radar.models import Event, Profile, SourceLink
from radar.rank import rank_events

NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)
TODAY = date(2026, 12, 14)


def _ev(name, themes, mode="online", region=None, start_in=20, team="1-4",
        prize=None, elig="likely eligible"):
    return Event(
        id=name, event_name=name, event_url=f"https://example.test/{name}",
        retrieved_at=NOW, themes=themes, mode=mode, region=region,
        start_date=TODAY + timedelta(days=start_in), team_size=team,
        prize_inr_estimate=prize, eligibility_label=elig, status="open",
        days_remaining=start_in,
        sources=[SourceLink(source="devpost", url="https://example.test/x", retrieved_at=NOW)],
    )


def _fake_set():
    return [
        _ev("CyberSec CTF", ["security", "ctf", "cyber"]),
        _ev("AI Agents Hack", ["ai", "genai", "llm", "agent"]),
        _ev("Frontend Web Jam", ["web", "frontend"]),
        _ev("Design Sprint", ["design", "ui", "ux"]),
        _ev("Blockchain Build", ["web3", "ethereum"]),
    ]


def _top3(events):
    return [e.event_name for e in events[:3]]


def test_two_profiles_give_different_top3():
    sec_ai = Profile(year_of_study=2, team_size=2, interests=["security", "ai_ml"])
    web_design = Profile(year_of_study=4, team_size=4, interests=["web", "design"])

    inc_a, _ = rank_events(_fake_set(), sec_ai)
    inc_b, _ = rank_events(_fake_set(), web_design)

    top_a, top_b = _top3(inc_a), _top3(inc_b)
    assert top_a != top_b, f"orders should differ: {top_a} vs {top_b}"
    # security/AI profile favours the security + AI events
    assert inc_a[0].event_name in ("CyberSec CTF", "AI Agents Hack")
    # web/design profile favours the web + design events
    assert inc_b[0].event_name in ("Frontend Web Jam", "Design Sprint")


def test_not_eligible_excluded_not_dropped():
    evs = _fake_set()
    evs[0].eligibility_label = "not eligible"
    included, excluded = rank_events(evs, Profile(year_of_study=2, team_size=2, interests=["security"]))
    names = {e.event_name for e in included}
    assert "CyberSec CTF" not in names
    assert any(e.event_name == "CyberSec CTF" for e in excluded)
    # excluded events still carry a score (not dropped, just separated)
    assert excluded[0].score is not None


def test_score_breakdown_present_and_bounded():
    inc, _ = rank_events(_fake_set(), Profile(year_of_study=2, team_size=2, interests=["ai_ml"]))
    ev = inc[0]
    assert set(ev.score_breakdown) == {"interest", "urgency", "fit", "prize"}
    assert 0 <= ev.score <= 100
    assert ev.rank_explanation
