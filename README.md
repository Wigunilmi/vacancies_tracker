# Job & Internship Tracker API

A backend REST API for aggregating job and internship listings from multiple sources, matching them against personal search profiles, tracking application statuses, and viewing market analytics. Built with FastAPI, SQLAlchemy 2.0, and Alembic.

## DEMO URL: https://vacancies-tracker.streamlit.app/


## DEMO URL (backend): https://job-tracker-api-5toq.onrender.com/docs 
might take a minute for first resfresh after long time-no use

## Stack & Architecture

- **Framework:** FastAPI + Pydantic v2 (`pydantic-settings`)
- **Database & Migrations:** SQLAlchemy 2.0 + Alembic (SQLite by default, PostgreSQL-ready via `DATABASE_URL`)
- **Ingestion (Adapter Pattern):** `BaseJobSource` interface with `ArbeitnowSource`, `JobicySource`, and `MockSource` (`app/sources/mock_data.json`), plus idempotent upsert syncing (`FetchRun` audit log)
- **Scheduling:** In-process `APScheduler` (`BackgroundScheduler`) managed via FastAPI `lifespan` — no Redis or Celery required
- **Auth:** JWT (`python-jose`) + `bcrypt` password hashing (`OAuth2PasswordBearer`)
- **Notifications:** Optional Telegram Bot API alerts (`httpx`) for matching `SearchProfile`s
- **Quality:** `pytest` (isolated temp SQLite DB, mocked external HTTP) and `ruff`

## Database Schema

5 tables in `app/db/models.py`:

- `users` — registered accounts (`email` unique, `password_hash`, `telegram_chat_id`)
- `vacancies` — normalized job listings with `UNIQUE(source, external_id)`
- `search_profiles` — user keyword/remote filters (`user_id` FK with `ON DELETE CASCADE`)
- `applications` — job application tracker (`saved` / `applied` / `interview` / `offer` / `rejected`) with `UNIQUE(user_id, vacancy_id)` and `ON DELETE CASCADE`
- `fetch_runs` — sync execution history and counters (`fetched_count`, `inserted_count`, `updated_count`, `status`)

## API Endpoints

| Group | Endpoints | Auth |
| --- | --- | --- |
| Health | `GET /health` | Public |
| Auth | `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `GET /api/v1/auth/me`, `PATCH /api/v1/auth/me` | Public (`register`/`login`), Bearer (`me`) |
| Vacancies | `GET /api/v1/vacancies` (`q`, `source`, `remote`, `tag`, `company`, `sort`, `limit`, `offset`), `GET /api/v1/vacancies/{id}` | Public |
| Sync | `GET /api/v1/sync/sources`, `POST /api/v1/sync/run`, `GET /api/v1/sync/runs` | Public (`sources`), Bearer (`run`/`runs`) |
| Profiles | `GET /api/v1/profiles`, `POST /api/v1/profiles`, `PATCH /api/v1/profiles/{id}`, `DELETE /api/v1/profiles/{id}`, `GET /api/v1/profiles/{id}/matches` | Bearer |
| Applications | `GET /api/v1/applications`, `POST /api/v1/applications`, `PATCH /api/v1/applications/{id}`, `DELETE /api/v1/applications/{id}` | Bearer |
| Analytics | `GET /api/v1/analytics/summary`, `GET /api/v1/analytics/top-tags` | Public |

## Local Setup (Windows PowerShell, no Docker)

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m scripts.seed
.\.venv\Scripts\uvicorn.exe app.main:app --reload
```

Open Swagger UI at `http://127.0.0.1:8000/docs`.

### Demo Credentials

- **Email:** `demo@example.com`
- **Password:** `demo12345`

## Testing & Linting

```powershell
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\ruff.exe check .
```

## Source Choice Note

External adapters target public, keyless JSON APIs (**Arbeitnow** and **Jobicy**) so anyone can test live syncing without API key setup. A local **Mock** adapter (`app/sources/mock_data.json`) is included for deterministic tests and offline demos.
