from pydantic import BaseModel


class SourceCount(BaseModel):
    source: str
    count: int


class DailyCount(BaseModel):
    date: str
    count: int


class AnalyticsSummaryResponse(BaseModel):
    total_vacancies: int
    remote_count: int
    remote_ratio: float
    by_source: list[SourceCount]
    daily_published: list[DailyCount]


class TagCount(BaseModel):
    tag: str
    count: int


class TopTagsResponse(BaseModel):
    tags: list[TagCount]
