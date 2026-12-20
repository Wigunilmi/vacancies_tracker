from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user
from app.db.models import Application, User, Vacancy, utc_now
from app.db.session import get_db
from app.schemas.application import (
    ApplicationCreate,
    ApplicationResponse,
    ApplicationStatus,
    ApplicationUpdate,
)

router = APIRouter(prefix="/api/v1/applications", tags=["applications"])


def _get_user_application(
    db: Session,
    user_id: int,
    app_id: int,
    *,
    with_vacancy: bool = False,
) -> Application:
    stmt = select(Application).where(
        Application.id == app_id,
        Application.user_id == user_id,
    )
    if with_vacancy:
        stmt = stmt.options(joinedload(Application.vacancy))

    application = db.scalar(stmt)
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found",
        )
    return application


@router.get("", response_model=list[ApplicationResponse], status_code=status.HTTP_200_OK)
def list_applications(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    status_filter: Annotated[ApplicationStatus | None, Query(alias="status")] = None,
) -> list[Application]:
    stmt = (
        select(Application)
        .options(joinedload(Application.vacancy))
        .where(Application.user_id == current_user.id)
    )
    if status_filter is not None:
        stmt = stmt.where(Application.status == status_filter)
    stmt = stmt.order_by(Application.updated_at.desc(), Application.id.desc())
    return list(db.scalars(stmt).all())


@router.post("", response_model=ApplicationResponse, status_code=status.HTTP_201_CREATED)
def create_application(
    payload: ApplicationCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Application:
    vacancy = db.get(Vacancy, payload.vacancy_id)
    if vacancy is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Vacancy not found",
        )

    existing = db.scalar(
        select(Application).where(
            Application.user_id == current_user.id,
            Application.vacancy_id == payload.vacancy_id,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Application for this vacancy already exists",
        )

    applied_at = utc_now() if payload.status == "applied" else None
    application = Application(
        user_id=current_user.id,
        vacancy_id=payload.vacancy_id,
        status=payload.status,
        notes=payload.notes,
        applied_at=applied_at,
    )
    db.add(application)
    db.commit()
    db.refresh(application)
    application.vacancy = vacancy
    return application


@router.patch(
    "/{app_id}",
    response_model=ApplicationResponse,
    status_code=status.HTTP_200_OK,
)
def update_application(
    app_id: int,
    payload: ApplicationUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Application:
    application = _get_user_application(
        db, current_user.id, app_id, with_vacancy=True
    )
    updates = payload.model_dump(exclude_unset=True)

    if "status" in updates and updates["status"] is not None:
        application.status = updates["status"]
        if updates["status"] == "applied" and application.applied_at is None:
            application.applied_at = utc_now()

    if "notes" in updates:
        application.notes = updates["notes"]

    db.commit()
    db.refresh(application)
    return application


@router.delete("/{app_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application(
    app_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    application = _get_user_application(db, current_user.id, app_id)
    db.delete(application)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
