from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models import FetchRun, User
from app.db.session import get_db
from app.schemas.sync import FetchRunResponse, SyncSourcesResponse
from app.services.sync import sync_source
from app.sources.registry import list_sources

router = APIRouter(prefix="/api/v1/sync", tags=["sync"])


@router.get("/sources", response_model=SyncSourcesResponse, status_code=status.HTTP_200_OK)
def get_sync_sources() -> SyncSourcesResponse:
    return SyncSourcesResponse(sources=list_sources())


@router.post("/run", response_model=FetchRunResponse, status_code=status.HTTP_200_OK)
def run_sync(
    _current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    source: str = "mock",
) -> FetchRun:
    if source not in list_sources():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown source: {source}",
        )

    run = sync_source(db, source)
    if run.status == "failed":
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=run.error_message or "Sync failed",
        )
    return run


@router.get("/runs", response_model=list[FetchRunResponse], status_code=status.HTTP_200_OK)
def list_sync_runs(
    _current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    source: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
) -> list[FetchRun]:
    stmt = select(FetchRun)
    if source and source.strip():
        stmt = stmt.where(FetchRun.source == source.strip())
    stmt = stmt.order_by(FetchRun.started_at.desc(), FetchRun.id.desc()).limit(limit)
    return list(db.scalars(stmt).all())
