"""M1 smoke tests. Offline only, fake inline data (no real event data, no network)."""
from __future__ import annotations

import os
import time
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

# Make sure the run skeleton does not touch the network during tests.
os.environ["RADAR_SELFTEST"] = "0"

from radar import config  # noqa: E402
from radar.api import app  # noqa: E402
from radar.models import Event, Profile, RawEvent, RunState, make_event_id  # noqa: E402
from radar.pipeline import STAGES, run_pipeline  # noqa: E402
from radar.tinyfish_client import RadarTinyFish  # noqa: E402

client = TestClient(app)


def _now():
    return datetime.now(config.IST)


def test_health_reports_key_presence_booleans():
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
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
        Profile(year_of_study=2, team_size=2, interests=[])  # needs >=1 interest


def test_models_construct_with_fake_data():
    # Obviously fake, never a real event.
    raw = RawEvent(source="devfolio", source_url="https://example.test/x",
                   event_name="Test Hack 1.0", status_hint="open")
    assert raw.event_name == "Test Hack 1.0"

    ev = Event(
        id=make_event_id("Test Hack 1.0", None),
        event_name="Test Hack 1.0",
        event_url="https://example.test/x",
        retrieved_at=_now(),
    )
    assert ev.eligibility_label == "unclear"  # default honest value
    assert ev.status == "unverified"


async def test_pipeline_emits_full_stage_sequence_offline():
    """Drive the pipeline directly with a collecting emitter (no server, no net)."""
    collected: list[dict] = []

    async def emit(ev):
        collected.append(ev)

    state = RunState(
        run_id="testrun",
        profile=Profile(year_of_study=2, team_size=2, interests=["security", "ai_ml"]),
        started_at=_now(),
    )
    client_ = RadarTinyFish(trace_cb=emit)
    await run_pipeline(state, emit, client_)

    types = [e["type"] for e in collected]
    stages = [e["stage"] for e in collected if e["type"] == "stage"]
    assert "done" in types and "error" not in types
    for expected in STAGES + ["done"]:
        assert expected in stages, f"missing stage {expected}"
    assert state.status == "done"
    assert state.finished_at is not None
    # Self-test off -> no tool calls at all.
    assert state.calls == {"search": 0, "fetch_urls": 0, "agent": 0, "paid_calls": 0}


def test_create_run_endpoint_completes():
    # Context-manage so the app's event loop persists and the background run
    # task is not orphaned between requests (a TestClient-only concern).
    prof = {"year_of_study": 2, "team_size": 2, "interests": ["security", "ai_ml"]}
    with TestClient(app) as c:
        run_id = c.post("/api/runs", json=prof).json()["run_id"]

        # Poll the final-state endpoint until the background run finishes.
        deadline = time.time() + 5
        state = None
        while time.time() < deadline:
            state = c.get(f"/api/runs/{run_id}").json()
            if state["status"] in ("done", "error"):
                break
            time.sleep(0.1)

    assert state is not None and state["status"] == "done"
    assert state["finished_at"] is not None
    assert state["profile"]["interests"] == ["security", "ai_ml"]


def test_unknown_run_is_404():
    assert client.get("/api/runs/nope").status_code == 404


def test_unimplemented_routes_declare_contract():
    # Section-9 routes exist (visible in /docs) but 501 until their milestone.
    prof = {"year_of_study": 2, "team_size": 2, "interests": ["web"]}
    run_id = client.post("/api/runs", json=prof).json()["run_id"]
    assert client.get(f"/api/runs/{run_id}/export.csv").status_code == 501
    assert client.post(f"/api/runs/{run_id}/rerank", json=prof).status_code == 501
