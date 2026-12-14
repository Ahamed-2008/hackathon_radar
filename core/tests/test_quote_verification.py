"""M4: quote verification — a fabricated quote is downgraded to 'unclear'."""
from __future__ import annotations

from datetime import datetime, timezone

from radar import eligibility, llm
from radar.eligibility import _apply_llm_result, label_events, quote_in_source
from radar.models import Event, Profile, SourceLink

NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)
SOURCE_TEXT = "Participants must be enrolled undergraduate students. Teams of 2 to 4."


def _ev(elig_text=SOURCE_TEXT, raw_text=None):
    return Event(id="t", event_name="Test Hack 1.0", event_url="https://example.test/x",
                 retrieved_at=NOW, eligibility_text=elig_text, raw_text=raw_text,
                 sources=[SourceLink(source="devpost", url="https://example.test/x", retrieved_at=NOW)])


def test_quote_in_source_normalises_whitespace_and_case():
    assert quote_in_source("ENROLLED   undergraduate\nstudents", SOURCE_TEXT) is True
    assert quote_in_source("open to high schoolers", SOURCE_TEXT) is False
    assert quote_in_source("abc", SOURCE_TEXT) is False  # too short


def test_fabricated_quote_is_downgraded():
    ev = _ev()
    _apply_llm_result(ev, {"label": "not eligible", "reason": "made up",
                           "quote": "This event is only for PhD candidates."})
    assert ev.eligibility_label == "unclear"
    assert ev.eligibility_reason == "could not verify against source text"
    assert ev.quote_verified is False


def test_verified_quote_is_kept():
    ev = _ev()
    _apply_llm_result(ev, {"label": "likely eligible", "reason": "undergrads allowed",
                           "quote": "enrolled undergraduate students"})
    assert ev.eligibility_label == "likely eligible"
    assert ev.quote_verified is True


async def test_label_events_downgrades_fabricated_quote_via_fake_llm(monkeypatch):
    ev = _ev(elig_text="Open to all registered developers.")  # no rule fires -> LLM path

    async def fake_generate_json(prompt, **kw):
        return [{"id": ev.id, "label": "not eligible", "reason": "x",
                 "quote": "Strictly invite-only for alumni."}]

    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(eligibility.llm, "generate_json", fake_generate_json)

    out = await label_events([ev], Profile(year_of_study=2, team_size=2, interests=["ai_ml"]))
    assert out[0].eligibility_label == "unclear"
    assert out[0].quote_verified is False


async def test_no_eligibility_text_is_unclear_with_honest_reason():
    ev = _ev(elig_text=None)
    out = await label_events([ev], Profile(year_of_study=2, team_size=2, interests=["ai_ml"]))
    assert out[0].eligibility_label == "unclear"
    assert out[0].eligibility_reason == "source states no eligibility rules"
