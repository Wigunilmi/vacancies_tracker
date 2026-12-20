from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import FetchRun
from app.sources import arbeitnow as arbeitnow_mod
from app.sources import jobicy as jobicy_mod
from app.sources.mock import MockSource


def test_sync_sources_and_idempotent_mock_run(
    client: TestClient,
    register_and_login: Callable[[str, str], dict[str, str]],
) -> None:
    sources_resp = client.get("/api/v1/sync/sources")
    assert sources_resp.status_code == 200
    assert set(sources_resp.json()["sources"]) == {"arbeitnow", "jobicy", "mock"}

    unauth_resp = client.post("/api/v1/sync/run?source=mock")
    assert unauth_resp.status_code == 401

    headers = register_and_login("syncer@example.com", "password123")

    run1 = client.post("/api/v1/sync/run?source=mock", headers=headers)
    assert run1.status_code == 200
    assert run1.json()["status"] == "success"
    assert run1.json()["inserted_count"] == 6
    assert run1.json()["updated_count"] == 0

    run2 = client.post("/api/v1/sync/run?source=mock", headers=headers)
    assert run2.status_code == 200
    assert run2.json()["status"] == "success"
    assert run2.json()["inserted_count"] == 0
    assert run2.json()["updated_count"] == 6

    unknown = client.post("/api/v1/sync/run?source=unknown", headers=headers)
    assert unknown.status_code == 400

    runs_resp = client.get("/api/v1/sync/runs", headers=headers)
    assert runs_resp.status_code == 200
    runs = runs_resp.json()
    assert len(runs) == 2
    assert runs[0]["id"] > runs[1]["id"]


def test_sync_failure_returns_502_and_logs_failed_run(
    client: TestClient,
    db_session: Session,
    register_and_login: Callable[[str, str], dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = register_and_login("fail@example.com", "password123")

    def broken_fetch(self: MockSource) -> list[object]:
        raise RuntimeError("upstream timeout")

    monkeypatch.setattr(MockSource, "fetch", broken_fetch)

    resp = client.post("/api/v1/sync/run?source=mock", headers=headers)
    assert resp.status_code == 502
    assert "upstream timeout" in resp.json()["detail"]

    failed_run = db_session.scalar(select(FetchRun).order_by(FetchRun.id.desc()))
    assert failed_run is not None
    assert failed_run.status == "failed"
    assert failed_run.error_message == "upstream timeout"


def test_arbeitnow_source_mapping(monkeypatch: pytest.MonkeyPatch) -> None:
    sample_payload = {
        "data": [
            {
                "slug": "python-dev-123",
                "title": "Python Backend Developer",
                "company_name": "BerlinTech",
                "location": "Berlin",
                "remote": True,
                "url": "https://www.arbeitnow.com/view/python-dev-123",
                "description": "<p>FastAPI & SQLAlchemy</p>",
                "tags": ["Python", "FastAPI"],
                "job_types": ["Full-time"],
                "created_at": 1700000000,
            }
        ]
    }
    monkeypatch.setattr(
        arbeitnow_mod,
        "fetch_json_with_retry",
        lambda *_args, **_kwargs: sample_payload,
    )

    items = arbeitnow_mod.ArbeitnowSource().fetch()
    assert len(items) == 1
    item = items[0]
    assert item.source == "arbeitnow"
    assert item.external_id == "python-dev-123"
    assert item.title == "Python Backend Developer"
    assert item.company_name == "BerlinTech"
    assert item.location == "Berlin"
    assert item.is_remote is True
    assert item.tags == ["Python", "FastAPI"]
    assert item.job_types == ["Full-time"]
    assert item.published_at == datetime.fromtimestamp(1700000000, tz=UTC)


def test_jobicy_source_mapping(monkeypatch: pytest.MonkeyPatch) -> None:
    sample_payload = {
        "jobs": [
            {
                "id": 45678,
                "jobTitle": "Remote Python Engineer",
                "companyName": "RemoteCorp",
                "jobGeo": "Anywhere",
                "url": "https://jobicy.com/jobs/45678",
                "jobDescription": "Build APIs",
                "jobIndustry": ["Engineering", "Software Development"],
                "jobType": ["full-time"],
                "pubDate": "2026-12-18T12:30:00Z",
            }
        ]
    }
    monkeypatch.setattr(
        jobicy_mod,
        "fetch_json_with_retry",
        lambda *_args, **_kwargs: sample_payload,
    )

    items = jobicy_mod.JobicySource().fetch()
    assert len(items) == 1
    item = items[0]
    assert item.source == "jobicy"
    assert item.external_id == "45678"
    assert item.title == "Remote Python Engineer"
    assert item.company_name == "RemoteCorp"
    assert item.location == "Anywhere"
    assert item.is_remote is True
    assert item.tags == ["engineering", "software development"]
    assert item.job_types == ["full-time"]
    assert item.published_at == datetime(2026, 12, 18, 12, 30, tzinfo=UTC)
