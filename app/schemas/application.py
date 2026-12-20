from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.vacancy import VacancyResponse

ApplicationStatus = Literal["saved", "applied", "interview", "offer", "rejected"]


class ApplicationCreate(BaseModel):
    vacancy_id: int
    status: ApplicationStatus = "saved"
    notes: str | None = None


class ApplicationUpdate(BaseModel):
    status: ApplicationStatus | None = None
    notes: str | None = None


class ApplicationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    vacancy_id: int
    status: str
    notes: str | None
    applied_at: datetime | None
    updated_at: datetime
    vacancy: VacancyResponse | None = None
