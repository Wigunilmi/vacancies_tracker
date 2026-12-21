from fastapi.testclient import TestClient

from app.core.config import Settings


def test_health_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_database_url_normalization_for_postgres() -> None:
    s1 = Settings(DATABASE_URL="postgres://user:pass@host:5432/dbname")
    assert s1.DATABASE_URL == "postgresql+psycopg://user:pass@host:5432/dbname"

    s2 = Settings(DATABASE_URL="postgresql://user:pass@host:5432/dbname")
    assert s2.DATABASE_URL == "postgresql+psycopg://user:pass@host:5432/dbname"

    s3 = Settings(DATABASE_URL="sqlite:///./app.db")
    assert s3.DATABASE_URL == "sqlite:///./app.db"
