from datetime import datetime

from pydantic import BaseModel, ConfigDict


class VacancyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    external_id: str
    title: str
    company_name: str
    location: str | None
    is_remote: bool
    url: str
    description: str | None
    tags: list[str]
    job_types: list[str]
    published_at: datetime | None
    fetched_at: datetime
    created_at: datetime
    updated_at: datetime


class VacancyListResponse(BaseModel):
    items: list[VacancyResponse]
    total: int
    limit: int
    offset: int
