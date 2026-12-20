from collections import Counter
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Vacancy, utc_now
from app.db.session import get_db
from app.schemas.analytics import (
    AnalyticsSummaryResponse,
    DailyCount,
    SourceCount,
    TagCount,
    TopTagsResponse,
)

router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])


@router.get(
    "/summary",
    response_model=AnalyticsSummaryResponse,
    status_code=status.HTTP_200_OK,
)
def get_analytics_summary(
    db: Annotated[Session, Depends(get_db)],
    days: int = Query(default=7, ge=1, le=90),
) -> AnalyticsSummaryResponse:
    total_vacancies = db.scalar(select(func.count()).select_from(Vacancy)) or 0
    remote_count = (
        db.scalar(
            select(func.count()).select_from(Vacancy).where(Vacancy.is_remote.is_(True))
        )
        or 0
    )
    remote_ratio = (
        round(remote_count / total_vacancies, 2) if total_vacancies > 0 else 0.0
    )

    source_rows = db.execute(
        select(Vacancy.source, func.count().label("cnt"))
        .group_by(Vacancy.source)
        .order_by(func.count().desc(), Vacancy.source.asc())
    ).all()
    by_source = [SourceCount(source=row[0], count=row[1]) for row in source_rows]

    cutoff = utc_now() - timedelta(days=days)
    published_dates = db.scalars(
        select(Vacancy.published_at).where(
            Vacancy.published_at.is_not(None),
            Vacancy.published_at >= cutoff,
        )
    ).all()
    daily_counter = Counter(dt.date().isoformat() for dt in published_dates if dt is not None)
    daily_published = [
        DailyCount(date=day, count=count)
        for day, count in sorted(daily_counter.items())
    ]

    return AnalyticsSummaryResponse(
        total_vacancies=total_vacancies,
        remote_count=remote_count,
        remote_ratio=remote_ratio,
        by_source=by_source,
        daily_published=daily_published,
    )


@router.get(
    "/top-tags",
    response_model=TopTagsResponse,
    status_code=status.HTTP_200_OK,
)
def get_top_tags(
    db: Annotated[Session, Depends(get_db)],
    limit: int = Query(default=15, ge=1, le=50),
) -> TopTagsResponse:
    tag_lists = db.scalars(select(Vacancy.tags)).all()
    counter: Counter[str] = Counter()
    for tags in tag_lists:
        if not tags:
            continue
        for raw_tag in tags:
            cleaned = str(raw_tag).strip().lower()
            if cleaned:
                counter[cleaned] += 1

    sorted_tags = sorted(counter.items(), key=lambda item: (-item[1], item[0]))
    return TopTagsResponse(
        tags=[TagCount(tag=tag, count=count) for tag, count in sorted_tags[:limit]]
    )
