"""M6: exports. Fake inline events only."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from radar import config
from radar.export import to_csv, to_digest, to_ics, to_json
from radar.models import Event, Profile, RunState, SourceLink

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=config.IST)


def _run():
    ev = Event(
        id="t", event_name="Test Hack 1.0", event_url="https://example.test/x",
        registration_url="https://example.test/x", retrieved_at=NOW,
        start_date=date(2027, 1, 15), end_date=date(2027, 1, 16),
        registration_deadline=NOW + timedelta(days=10), days_remaining=10,
        mode="online", eligibility_label="likely eligible", status="open",
        score=72.0, themes=["ai", "security"],
        raw_text="SECRET SOURCE TEXT that must never be exported",
        sources=[SourceLink(source="devpost", url="https://example.test/x", retrieved_at=NOW)],
    )
    excl = Event(id="t2", event_name="Invite Only Hack", event_url="https://example.test/y",
                 retrieved_at=NOW, eligibility_label="not eligible", status="open",
                 sources=[SourceLink(source="devpost", url="https://example.test/y", retrieved_at=NOW)])
    return RunState(run_id="r1", profile=Profile(year_of_study=2, team_size=2, interests=["ai_ml", "security"]),
                    events=[ev], excluded=[excl], started_at=NOW, finished_at=NOW)


def test_json_excludes_raw_text_and_status_hint():
    data = to_json(_run())
    blob = str(data)
    assert "SECRET SOURCE TEXT" not in blob
    assert "raw_text" not in data["events"][0]
    assert "status_hint" not in data["events"][0]
    assert data["events"][0]["event_name"] == "Test Hack 1.0"


def test_csv_has_header_excludes_raw_text():
    out = to_csv(_run())
    assert "SECRET SOURCE TEXT" not in out
    assert out.splitlines()[0].startswith("event_name,")
    assert "Test Hack 1.0" in out and "Invite Only Hack" in out  # excluded events included in CSV


def test_ics_has_event_and_deadline_vevents():
    out = to_ics(_run())
    assert "BEGIN:VCALENDAR" in out and out.count("BEGIN:VEVENT") == 2  # event + deadline
    assert "DTSTART;VALUE=DATE:20270115" in out      # correct start date (no off-by-one)
    assert "Deadline: Test Hack 1.0" in out
    assert "https://example.test/x" in out


def test_digest_top_events_and_disclaimer():
    out = to_digest(_run())
    assert "Test Hack 1.0" in out
    assert "likely eligible" in out and "10 days left" in out
    assert "confirm on the official page" in out.lower()
