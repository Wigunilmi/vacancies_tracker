from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import String, cast, func, select
from sqlalchemy.orm import Session

from app.db.models import Vacancy
from app.db.session import get_db
from app.schemas.vacancy import VacancyListResponse, VacancyResponse
from app.services.search import build_vacancy_text_condition, tokenize_query

router = APIRouter(prefix="/api/v1/vacancies", tags=["vacancies"])

_SORT_MAPPING = {
    "newest": (Vacancy.published_at.desc().nulls_last(), Vacancy.id.desc()),
    "oldest": (Vacancy.published_at.asc().nulls_last(), Vacancy.id.asc()),
    "title": (Vacancy.title.asc(), Vacancy.id.asc()),
}


@router.get("", response_model=VacancyListResponse, status_code=status.HTTP_200_OK)
def list_vacancies(
    db: Annotated[Session, Depends(get_db)],
    q: str | None = None,
    source: str | None = None,
    remote: bool | None = None,
    tag: str | None = None,
    company: str | None = None,
    sort: Literal["newest", "oldest", "title"] = "newest",
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> VacancyListResponse:
    filters = []

    if q and q.strip():
        tokens = tokenize_query(q)
        if tokens:
            filters.append(
                build_vacancy_text_condition(
                    tokens,
                    [Vacancy.title, Vacancy.company_name, Vacancy.description, Vacancy.tags],
                )
            )

    if source and source.strip():
        filters.append(Vacancy.source == source.strip())

    if remote is not None:
        filters.append(Vacancy.is_remote == remote)

    if tag and tag.strip():
        tag_pattern = f'%"{tag.strip()}"%'
        filters.append(cast(Vacancy.tags, String).ilike(tag_pattern))

    if company and company.strip():
        filters.append(Vacancy.company_name.ilike(f"%{company.strip()}%"))

    total_stmt = select(func.count()).select_from(Vacancy).where(*filters)
    total = db.scalar(total_stmt) or 0

    order_clauses = _SORT_MAPPING[sort]
    items_stmt = (
        select(Vacancy)
        .where(*filters)
        .order_by(*order_clauses)
        .limit(limit)
        .offset(offset)
    )
    items = list(db.scalars(items_stmt).all())
    return VacancyListResponse(
        items=[VacancyResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{vacancy_id}", response_model=VacancyResponse, status_code=status.HTTP_200_OK)
def get_vacancy(
    vacancy_id: int,
    db: Annotated[Session, Depends(get_db)],
) -> Vacancy:
    vacancy = db.get(Vacancy, vacancy_id)
    if vacancy is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Vacancy not found",
        )
    return vacancy
