import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.security import hash_password
from app.db.models import FetchRun, SearchProfile, User, Vacancy
from app.services import notifier as notifier_mod
from app.services import scheduler as scheduler_mod
from app.services.sync import sync_source


def test_analytics_summary_empty_and_after_sync(
    client: TestClient,
    db_session: Session,
) -> None:
    empty_resp = client.get("/api/v1/analytics/summary?days=30")
    assert empty_resp.status_code == 200
    empty_data = empty_resp.json()
    assert empty_data["total_vacancies"] == 0
    assert empty_data["remote_count"] == 0
    assert empty_data["remote_ratio"] == 0.0
    assert empty_data["by_source"] == []

    sync_source(db_session, "mock")

    filled_resp = client.get("/api/v1/analytics/summary?days=30")
    assert filled_resp.status_code == 200
    data = filled_resp.json()
    assert data["total_vacancies"] == 6
    assert data["remote_count"] == 3
    assert data["remote_ratio"] == 0.5
    assert data["by_source"] == [{"source": "mock", "count": 6}]
    assert sum(item["count"] for item in data["daily_published"]) == 6


def test_analytics_top_tags(
    client: TestClient,
    db_session: Session,
) -> None:
    sync_source(db_session, "mock")

    resp = client.get("/api/v1/analytics/top-tags?limit=5")
    assert resp.status_code == 200
    tags = resp.json()["tags"]
    assert 1 <= len(tags) <= 5
    counts = [item["count"] for item in tags]
    assert counts == sorted(counts, reverse=True)
    assert tags[0]["tag"] == "python"
    assert tags[0]["count"] == 6


def test_notify_matching_profiles(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sync_source(db_session, "mock")

    user = User(
        email="tg-notify@example.com",
        password_hash=hash_password("password123"),
        telegram_chat_id="123456789",
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    profile = SearchProfile(
        user_id=user.id,
        name="FastAPI Remote",
        keywords=["fastapi"],
        remote_only=True,
        notify_telegram=True,
    )
    db_session.add(profile)
    db_session.commit()
    db_session.refresh(profile)

    sent_messages: list[tuple[str, str]] = []

    def fake_send(chat_id: str, text: str) -> bool:
        sent_messages.append((chat_id, text))
        return True

    monkeypatch.setattr(notifier_mod, "send_telegram_message", fake_send)

    first_count = notifier_mod.notify_matching_profiles(db_session)
    db_session.refresh(profile)
    assert first_count == 1
    assert len(sent_messages) == 1
    assert sent_messages[0][0] == "123456789"
    assert "FastAPI Remote" in sent_messages[0][1]
    assert profile.last_notified_at is not None

    second_count = notifier_mod.notify_matching_profiles(db_session)
    assert second_count == 0
    assert len(sent_messages) == 1


def test_run_scheduled_sync_skips_unknown_source(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bind = db_session.get_bind()
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=bind)

    monkeypatch.setattr(scheduler_mod, "SessionLocal", TestSession)
    monkeypatch.setattr(settings, "SYNC_SOURCES", "mock,unknown")
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "")

    scheduler_mod.run_scheduled_sync()

    total_vacancies = db_session.scalar(select(func.count()).select_from(Vacancy))
    runs = list(db_session.scalars(select(FetchRun)).all())
    assert total_vacancies == 6
    assert len(runs) == 1
    assert runs[0].source == "mock"
    assert runs[0].status == "success"
