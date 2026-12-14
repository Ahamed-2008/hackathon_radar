"""M4: rule-based eligibility. Fake inline events only, no network."""
from __future__ import annotations

from datetime import datetime, timezone

from radar.eligibility import apply_rules
from radar.models import Event, Profile, SourceLink

NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)


def _ev(elig_text=None, team_size=None, source="devpost"):
    return Event(
        id="t", event_name="Test Hack 1.0", event_url="https://example.test/x",
        retrieved_at=NOW, eligibility_text=elig_text, team_size=team_size,
        sources=[SourceLink(source=source, url="https://example.test/x", retrieved_at=NOW)],
    )


def _profile(**kw):
    base = dict(year_of_study=2, team_size=2, interests=["ai_ml"])
    base.update(kw)
    return Profile(**base)


def test_invite_only_not_eligible():
    label, reason, quote = apply_rules(_ev(elig_text="Invite only. Managed by sponsors."), _profile())
    assert label == "not eligible" and "invite" in reason.lower()
    assert quote and "invite" in quote.lower()


def test_high_school_not_eligible():
    label, reason, _ = apply_rules(_ev(elig_text="Open to High School students only."), _profile())
    assert label == "not eligible" and "school" in reason.lower()


def test_women_only_with_none_is_unclear():
    res = apply_rules(_ev(elig_text="This is a women-only hackathon."), _profile(women_only_ok=None))
    assert res[0] == "unclear"
    assert apply_rules(_ev(elig_text="women-only event"), _profile(women_only_ok=True))[0] == "eligible"
    assert apply_rules(_ev(elig_text="women-only event"), _profile(women_only_ok=False))[0] == "not eligible"


def test_named_institution_vit_vs_other():
    vit = apply_rules(_ev(elig_text="Only for students of VIT Vellore."), _profile())
    assert vit[0] == "eligible"
    other = apply_rules(_ev(elig_text="Only for students of IIT Madras."), _profile())
    assert other[0] == "not eligible"


def test_team_size_out_of_range_not_eligible():
    ev = _ev(elig_text="Teams must have 4-6 members.", team_size="4-6")
    assert apply_rules(ev, _profile(team_size=2))[0] == "not eligible"
    # within range -> rule does not fire (returns None -> defer)
    assert apply_rules(ev, _profile(team_size=5)) is None


def test_ctftime_academic_and_prequalified():
    acad = _ev(elig_text="Academic teams only", source="ctftime")
    assert apply_rules(acad, _profile())[0] == "likely eligible"
    preq = _ev(elig_text="Prequalified teams only", source="ctftime")
    assert apply_rules(preq, _profile())[0] == "not eligible"


def test_no_rule_defers_to_llm():
    assert apply_rules(_ev(elig_text="Open to all developers worldwide."), _profile()) is None
