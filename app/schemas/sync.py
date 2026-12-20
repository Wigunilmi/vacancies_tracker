from datetime import datetime

from pydantic import BaseModel, ConfigDict


class FetchRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    status: str
    fetched_count: int
    inserted_count: int
    updated_count: int
    error_message: str | None
    started_at: datetime
    finished_at: datetime | None


class SyncSourcesResponse(BaseModel):
    sources: list[str]
