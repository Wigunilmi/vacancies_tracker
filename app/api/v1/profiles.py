from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models import SearchProfile, User, Vacancy
from app.db.session import get_db
from app.schemas.profile import (
    SearchProfileCreate,
    SearchProfileResponse,
    SearchProfileUpdate,
)
from app.schemas.vacancy import VacancyListResponse, VacancyResponse
from app.services.search import build_vacancy_text_condition, tokenize_query

router = APIRouter(prefix="/api/v1/profiles", tags=["profiles"])


def _get_user_profile(db: Session, user_id: int, profile_id: int) -> SearchProfile:
    profile = db.scalar(
        select(SearchProfile).where(
            SearchProfile.id == profile_id,
            SearchProfile.user_id == user_id,
        )
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Search profile not found",
        )
    return profile


@router.get("", response_model=list[SearchProfileResponse], status_code=status.HTTP_200_OK)
def list_profiles(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[SearchProfile]:
    stmt = (
        select(SearchProfile)
        .where(SearchProfile.user_id == current_user.id)
        .order_by(SearchProfile.id.desc())
    )
    return list(db.scalars(stmt).all())


@router.post("", response_model=SearchProfileResponse, status_code=status.HTTP_201_CREATED)
def create_profile(
    payload: SearchProfileCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> SearchProfile:
    profile = SearchProfile(
        user_id=current_user.id,
        name=payload.name.strip(),
        keywords=payload.keywords,
        remote_only=payload.remote_only,
        notify_telegram=payload.notify_telegram,
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


@router.patch(
    "/{profile_id}",
    response_model=SearchProfileResponse,
    status_code=status.HTTP_200_OK,
)
def update_profile(
    profile_id: int,
    payload: SearchProfileUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> SearchProfile:
    profile = _get_user_profile(db, current_user.id, profile_id)
    updates = payload.model_dump(exclude_unset=True)
    if "name" in updates and updates["name"] is not None:
        updates["name"] = updates["name"].strip()

    for field, value in updates.items():
        setattr(profile, field, value)

    db.commit()
    db.refresh(profile)
    return profile


@router.delete("/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile(
    profile_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    profile = _get_user_profile(db, current_user.id, profile_id)
    db.delete(profile)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{profile_id}/matches",
    response_model=VacancyListResponse,
    status_code=status.HTTP_200_OK,
)
def get_profile_matches(
    profile_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> VacancyListResponse:
    profile = _get_user_profile(db, current_user.id, profile_id)
    filters = []

    if profile.remote_only:
        filters.append(Vacancy.is_remote.is_(True))

    if profile.keywords:
        keyword_clauses = []
        for kw in profile.keywords:
            kw_tokens = tokenize_query(kw)
            if kw_tokens:
                keyword_clauses.append(
                    build_vacancy_text_condition(
                        kw_tokens,
                        [Vacancy.title, Vacancy.description, Vacancy.tags],
                    )
                )
        if keyword_clauses:
            filters.append(or_(*keyword_clauses))

    total = db.scalar(select(func.count()).select_from(Vacancy).where(*filters)) or 0
    items = list(
        db.scalars(
            select(Vacancy)
            .where(*filters)
            .order_by(Vacancy.published_at.desc().nulls_last(), Vacancy.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return VacancyListResponse(
        items=[VacancyResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )
