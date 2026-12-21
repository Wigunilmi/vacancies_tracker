from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.services.sync import sync_source


def test_profiles_crud_matches_and_user_isolation(
    client: TestClient,
    db_session: Session,
    register_and_login: Callable[[str, str], dict[str, str]],
) -> None:
    sync_source(db_session, "mock")
    h1 = register_and_login("u1@example.com", "password123")
    h2 = register_and_login("u2@example.com", "password123")

    create_resp = client.post(
        "/api/v1/profiles",
        headers=h1,
        json={
            "name": "FastAPI Remote",
            "keywords": ["  FastAPI ", "fastapi", ""],
            "remote_only": True,
            "notify_telegram": True,
        },
    )
    assert create_resp.status_code == 201
    profile = create_resp.json()
    assert profile["keywords"] == ["fastapi"]
    profile_id = profile["id"]

    list_resp = client.get("/api/v1/profiles", headers=h1)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    matches_resp = client.get(f"/api/v1/profiles/{profile_id}/matches", headers=h1)
    assert matches_resp.status_code == 200
    assert matches_resp.json()["total"] == 2
    assert all(item["is_remote"] is True for item in matches_resp.json()["items"])

    # User isolation
    assert (
        client.get(f"/api/v1/profiles/{profile_id}/matches", headers=h2).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/profiles/{profile_id}",
            headers=h2,
            json={"name": "Hijacked"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/profiles/{profile_id}", headers=h2).status_code == 404

    patch_resp = client.patch(
        f"/api/v1/profiles/{profile_id}",
        headers=h1,
        json={"name": "Updated Profile", "keywords": [" Python ", "PYTHON"]},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["name"] == "Updated Profile"
    assert patch_resp.json()["keywords"] == ["python"]

    del_resp = client.delete(f"/api/v1/profiles/{profile_id}", headers=h1)
    assert del_resp.status_code == 204
    assert client.get("/api/v1/profiles", headers=h1).json() == []


def test_applications_crud_status_transition_and_isolation(
    client: TestClient,
    db_session: Session,
    register_and_login: Callable[[str, str], dict[str, str]],
) -> None:
    sync_source(db_session, "mock")
    h1 = register_and_login("app1@example.com", "password123")
    h2 = register_and_login("app2@example.com", "password123")

    vacancy_id = client.get("/api/v1/vacancies?limit=1").json()["items"][0]["id"]

    # Non-existent vacancy -> 404
    missing_resp = client.post(
        "/api/v1/applications",
        headers=h1,
        json={"vacancy_id": 999999, "status": "saved"},
    )
    assert missing_resp.status_code == 404

    create_resp = client.post(
        "/api/v1/applications",
        headers=h1,
        json={"vacancy_id": vacancy_id, "status": "saved", "notes": "Interesting"},
    )
    assert create_resp.status_code == 201
    app_data = create_resp.json()
    assert app_data["status"] == "saved"
    assert app_data["applied_at"] is None
    assert app_data["vacancy"]["id"] == vacancy_id
    app_id = app_data["id"]

    # Duplicate -> 409
    dup_resp = client.post(
        "/api/v1/applications",
        headers=h1,
        json={"vacancy_id": vacancy_id, "status": "saved"},
    )
    assert dup_resp.status_code == 409

    # Isolation for user2
    assert (
        client.patch(
            f"/api/v1/applications/{app_id}",
            headers=h2,
            json={"status": "applied"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/applications/{app_id}", headers=h2).status_code == 404

    # Transition to applied sets applied_at
    patch_resp = client.patch(
        f"/api/v1/applications/{app_id}",
        headers=h1,
        json={"status": "applied", "notes": "CV submitted"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "applied"
    assert patch_resp.json()["applied_at"] is not None

    filtered_resp = client.get("/api/v1/applications?status=applied", headers=h1)
    assert filtered_resp.status_code == 200
    assert len(filtered_resp.json()) == 1
    assert filtered_resp.json()[0]["vacancy"]["id"] == vacancy_id

    saved_resp = client.get("/api/v1/applications?status=saved", headers=h1)
    assert saved_resp.status_code == 200
    assert saved_resp.json() == []

    del_resp = client.delete(f"/api/v1/applications/{app_id}", headers=h1)
    assert del_resp.status_code == 204
    assert client.get("/api/v1/applications", headers=h1).json() == []


def test_profile_matches_multiword_keyword_synonyms(
    client: TestClient,
    db_session: Session,
    register_and_login: Callable[[str, str], dict[str, str]],
) -> None:
    sync_source(db_session, "mock")
    headers = register_and_login("kw@example.com", "password123")

    create_resp = client.post(
        "/api/v1/profiles",
        headers=headers,
        json={
            "name": "Multiword Profile",
            "keywords": ["python backend dev"],
            "remote_only": True,
        },
    )
    assert create_resp.status_code == 201
    profile_id = create_resp.json()["id"]

    matches_resp = client.get(f"/api/v1/profiles/{profile_id}/matches", headers=headers)
    assert matches_resp.status_code == 200
    titles = [item["title"] for item in matches_resp.json()["items"]]
    assert "Junior Python Backend Developer" in titles
    assert "Backend Engineer (Python / FastAPI)" in titles
