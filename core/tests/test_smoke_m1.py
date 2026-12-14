"""M1/M2 smoke tests. Offline only, fake inline data (no real event data, no network).

Pipeline tests monkeypatch the SOURCES registry with a fake source so nothing
touches the network.
"""
from __future__ import annotations

import os
import time
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

os.environ["RADAR_SELFTEST"] = "0"

from radar import config  # noqa: E402
from radar import pipeline as pipeline_mod  # noqa: E402
from radar.api import app  # noqa: E402
from radar.models import Event, Profile, RawEvent, RunState, make_event_id  # noqa: E402
from radar.pipeline import STAGES, run_pipeline  # noqa: E402
from radar.tinyfish_client import RadarTinyFish  # noqa: E402

client = TestClient(app)


def _now():
    return datetime.now(config.IST)


async def _fake_collect(ctx):
    # Obviously fake events, start date inside the window so they survive filtering.
    soon = ctx.today.replace(day=min(ctx.today.day, 28))
    return [
        RawEvent(source="faketest", source_url="https://example.test/a",
                 event_name="Test Hack 1.0", type="hackathon",
                 start_date=soon.isoformat(), mode="Online", themes=["ai"]),
    ]


@pytest.fixture
def fake_sources(monkeypatch):
    monkeypatch.setattr(pipeline_mod, "SOURCES", {"faketest": _fake_collect})


def test_health_reports_key_presence_booleans():
    body = client.get("/api/health").json()
    assert body["ok"] is True
    assert isinstance(body["tinyfish_key_set"], bool)
    assert isinstance(body["gemini_key_set"], bool)


def test_meta_lists_sources_interests_modes():
    body = client.get("/api/meta").json()
    assert body["sources"] == config.SOURCES
    assert body["interests"] == config.INTERESTS
    assert "online" in body["modes"]
    assert body["default_window_days"] == 60


def test_profile_validation_rejects_out_of_range():
    with pytest.raises(Exception):
        Profile(year_of_study=9, team_size=2, interests=["ai_ml"])
    with pytest.raises(Exception):
        Profile(year_of_study=2, team_size=2, interests=[])


def test_models_construct_with_fake_data():
    ev = Event(id=make_event_id("Test Hack 1.0", None), event_name="Test Hack 1.0",
               event_url="https://example.test/x", retrieved_at=_now())
    assert ev.eligibility_label == "unclear"
    assert ev.status == "unverified"


async def test_pipeline_emits_full_stage_sequence_offline(fake_sources):
    collected: list[dict] = []

    async def emit(ev):
        collected.append(ev)

    state = RunState(run_id="testrun",
                     profile=Profile(year_of_study=2, team_size=2, interests=["ai_ml"]),
                     started_at=_now())
    await run_pipeline(state, emit, RadarTinyFish(trace_cb=emit))

    types = [e["type"] for e in collected]
    stages = [e["stage"] for e in collected if e["type"] == "stage"]
    assert "done" in types and "error" not in types
    for expected in STAGES + ["done"]:
        assert expected in stages, f"missing stage {expected}"
    # source lifecycle events present
    assert any(e["type"] == "source_started" for e in collected)
    assert any(e["type"] == "source_done" and e["source"] == "faketest" for e in collected)
    assert state.status == "done"
    assert len(state.events) == 1 and state.events[0].event_name == "Test Hack 1.0"


def test_create_run_endpoint_completes(monkeypatch):
    monkeypatch.setattr(pipeline_mod, "SOURCES", {"faketest": _fake_collect})
    prof = {"year_of_study": 2, "team_size": 2, "interests": ["security", "ai_ml"]}
    with TestClient(app) as c:
        run_id = c.post("/api/runs", json=prof).json()["run_id"]
        deadline = time.time() + 5
        state = None
        while time.time() < deadline:
            state = c.get(f"/api/runs/{run_id}").json()
            if state["status"] in ("done", "error"):
                break
            time.sleep(0.1)
    assert state is not None and state["status"] == "done"
    assert state["finished_at"] is not None


def test_unknown_run_is_404():
    assert client.get("/api/runs/nope").status_code == 404


def test_route_contract_states(monkeypatch):
    monkeypatch.setattr(pipeline_mod, "SOURCES", {"faketest": _fake_collect})
    prof = {"year_of_study": 2, "team_size": 2, "interests": ["web"]}
    with TestClient(app) as c:
        run_id = c.post("/api/runs", json=prof).json()["run_id"]
        # let the (fake, offline) run finish so exports have the event
        deadline = time.time() + 5
        while time.time() < deadline:
            if c.get(f"/api/runs/{run_id}").json()["status"] in ("done", "error"):
                break
            time.sleep(0.1)
        # Rerank: local, no re-scrape -> 200
        r = c.post(f"/api/runs/{run_id}/rerank", json=prof)
        assert r.status_code == 200 and "events" in r.json() and "excluded" in r.json()
        # Exports (M6)
        assert c.get(f"/api/runs/{run_id}/export.csv").status_code == 200
        assert c.get(f"/api/runs/{run_id}/export.json").status_code == 200
        ics = c.get(f"/api/runs/{run_id}/export.ics")
        assert ics.status_code == 200 and "BEGIN:VCALENDAR" in ics.text
        assert c.get(f"/api/runs/{run_id}/digest").status_code == 200
