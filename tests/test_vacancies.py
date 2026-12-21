from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import Vacancy
from app.services.sync import sync_source


def test_vacancies_filtering_sorting_and_pagination(
    client: TestClient,
    db_session: Session,
) -> None:
    sync_source(db_session, "mock")

    resp_q = client.get("/api/v1/vacancies?q=fastapi&remote=true&tag=FastAPI")
    assert resp_q.status_code == 200
    data_q = resp_q.json()
    assert data_q["total"] == 2
    assert all(item["is_remote"] is True for item in data_q["items"])

    resp_company = client.get("/api/v1/vacancies?source=mock&company=cloudpulse")
    assert resp_company.status_code == 200
    assert resp_company.json()["total"] == 1
    assert resp_company.json()["items"][0]["company_name"] == "CloudPulse Labs"

    resp_newest = client.get("/api/v1/vacancies?sort=newest&limit=2&offset=0")
    resp_oldest = client.get("/api/v1/vacancies?sort=oldest&limit=2&offset=0")
    resp_title = client.get("/api/v1/vacancies?sort=title&limit=2&offset=1")
    assert resp_newest.status_code == 200
    assert resp_oldest.status_code == 200
    assert resp_title.status_code == 200

    assert resp_newest.json()["total"] == 6
    assert len(resp_newest.json()["items"]) == 2
    assert (
        resp_newest.json()["items"][0]["published_at"]
        >= resp_newest.json()["items"][1]["published_at"]
    )
    assert (
        resp_oldest.json()["items"][0]["published_at"]
        <= resp_oldest.json()["items"][1]["published_at"]
    )
    titles = [item["title"] for item in resp_title.json()["items"]]
    assert titles == sorted(titles)


def test_vacancy_detail_and_404(
    client: TestClient,
    db_session: Session,
) -> None:
    sync_source(db_session, "mock")

    list_resp = client.get("/api/v1/vacancies?limit=1")
    vacancy_id = list_resp.json()["items"][0]["id"]

    ok_resp = client.get(f"/api/v1/vacancies/{vacancy_id}")
    assert ok_resp.status_code == 200
    assert ok_resp.json()["id"] == vacancy_id

    not_found_resp = client.get("/api/v1/vacancies/999999")
    assert not_found_resp.status_code == 404


def test_vacancies_smart_search_word_order_and_synonyms(
    client: TestClient,
    db_session: Session,
) -> None:
    sync_source(db_session, "mock")
    db_session.add_all(
        [
            Vacancy(
                source="custom",
                external_id="jr-py-intern",
                title="Junior Python Intern",
                company_name="StartUpLabs",
                location="Remote",
                is_remote=True,
                url="https://example.com/jobs/jr-py-intern",
                description="Great internship for junior python developers.",
                tags=["python", "intern"],
                job_types=["internship"],
            ),
            Vacancy(
                source="custom",
                external_id="swe-role",
                title="Software Engineer",
                company_name="TechCore",
                location="Berlin",
                is_remote=False,
                url="https://example.com/jobs/swe-role",
                description="Build scalable backend services.",
                tags=["software", "backend"],
                job_types=["full-time"],
            ),
        ]
    )
    db_session.commit()

    # Word order independent + dev -> developer
    resp_dev = client.get("/api/v1/vacancies?q=backend python dev")
    assert resp_dev.status_code == 200
    titles_dev = [item["title"] for item in resp_dev.json()["items"]]
    assert "Junior Python Backend Developer" in titles_dev

    # engineer <-> developer
    resp_eng = client.get("/api/v1/vacancies?q=python backend engineer")
    assert resp_eng.status_code == 200
    titles_eng = [item["title"] for item in resp_eng.json()["items"]]
    assert "Junior Python Backend Developer" in titles_eng

    # jr + py abbreviations
    resp_jr = client.get("/api/v1/vacancies?q=jr py intern")
    assert resp_jr.status_code == 200
    titles_jr = [item["title"] for item in resp_jr.json()["items"]]
    assert "Junior Python Intern" in titles_jr

    # swe and software engineer
    resp_swe = client.get("/api/v1/vacancies?q=swe")
    assert resp_swe.status_code == 200
    titles_swe = [item["title"] for item in resp_swe.json()["items"]]
    assert "Software Engineer" in titles_swe

    resp_se = client.get("/api/v1/vacancies?q=software engineer")
    assert resp_se.status_code == 200
    titles_se = [item["title"] for item in resp_se.json()["items"]]
    assert "Software Engineer" in titles_se

    # AND semantics: missing mandatory token yields 0 results
    resp_none = client.get("/api/v1/vacancies?q=python rust")
    assert resp_none.status_code == 200
    assert resp_none.json()["total"] == 0
