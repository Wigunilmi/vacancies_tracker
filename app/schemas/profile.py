from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _normalize_keywords(keywords: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for raw in keywords:
        cleaned = raw.strip().lower()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result


class SearchProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    keywords: list[str] = Field(default_factory=list)
    remote_only: bool = False
    notify_telegram: bool = False

    @field_validator("keywords")
    @classmethod
    def normalize_keywords(cls, value: list[str]) -> list[str]:
        return _normalize_keywords(value)


class SearchProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    keywords: list[str] | None = None
    remote_only: bool | None = None
    notify_telegram: bool | None = None

    @field_validator("keywords")
    @classmethod
    def normalize_keywords(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return _normalize_keywords(value)


class SearchProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    name: str
    keywords: list[str]
    remote_only: bool
    notify_telegram: bool
    last_notified_at: datetime | None
    created_at: datetime
