from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import FetchRun, Vacancy, utc_now
from app.sources.registry import get_source


def sync_source(db: Session, source_name: str) -> FetchRun:
    fetch_run = FetchRun(
        source=source_name,
        status="running",
        started_at=utc_now(),
    )
    db.add(fetch_run)
    db.commit()
    db.refresh(fetch_run)

    try:
        source = get_source(source_name)
        vacancies = source.fetch()
        fetch_run.fetched_count = len(vacancies)

        now = utc_now()
        inserted_count = 0
        updated_count = 0
        seen: dict[str, Vacancy] = {}

        for item in vacancies:
            existing = seen.get(item.external_id)
            if existing is None:
                existing = db.scalar(
                    select(Vacancy).where(
                        Vacancy.source == item.source,
                        Vacancy.external_id == item.external_id,
                    )
                )

            if existing is None:
                vacancy = Vacancy(
                    source=item.source,
                    external_id=item.external_id,
                    title=item.title,
                    company_name=item.company_name,
                    location=item.location,
                    is_remote=item.is_remote,
                    url=item.url,
                    description=item.description,
                    tags=item.tags,
                    job_types=item.job_types,
                    published_at=item.published_at,
                    fetched_at=now,
                    created_at=now,
                    updated_at=now,
                )
                db.add(vacancy)
                seen[item.external_id] = vacancy
                inserted_count += 1
            else:
                existing.title = item.title
                existing.company_name = item.company_name
                existing.location = item.location
                existing.is_remote = item.is_remote
                existing.url = item.url
                existing.description = item.description
                existing.tags = item.tags
                existing.job_types = item.job_types
                existing.published_at = item.published_at
                existing.fetched_at = now
                existing.updated_at = now
                seen[item.external_id] = existing
                updated_count += 1

        fetch_run.status = "success"
        fetch_run.inserted_count = inserted_count
        fetch_run.updated_count = updated_count
        fetch_run.finished_at = utc_now()
        db.commit()
        db.refresh(fetch_run)
        return fetch_run
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        fetch_run.status = "failed"
        fetch_run.error_message = str(exc)
        fetch_run.finished_at = utc_now()
        db.commit()
        db.refresh(fetch_run)
        return fetch_run
