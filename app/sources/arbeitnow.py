from datetime import UTC, datetime
from typing import Any

from app.sources.base import BaseJobSource, NormalizedVacancy, fetch_json_with_retry


class ArbeitnowSource(BaseJobSource):
    name = "arbeitnow"
    api_url = "https://www.arbeitnow.com/api/job-board-api"

    def __init__(self, page: int = 1) -> None:
        self.page = page

    def fetch(self) -> list[NormalizedVacancy]:
        params = {"page": self.page} if self.page > 1 else None
        payload = fetch_json_with_retry(self.api_url, params=params, timeout=15.0, max_attempts=2)
        items: list[dict[str, Any]] = payload.get("data", [])
        return [self._normalize(item) for item in items]

    def _normalize(self, item: dict[str, Any]) -> NormalizedVacancy:
        created_at = item.get("created_at")
        published_at = (
            datetime.fromtimestamp(int(created_at), tz=UTC)
            if created_at is not None
            else None
        )
        raw_tags = item.get("tags") or []
        raw_job_types = item.get("job_types") or []

        return NormalizedVacancy(
            source=self.name,
            external_id=str(item["slug"]),
            title=str(item["title"]),
            company_name=str(item["company_name"]),
            location=item.get("location") or None,
            is_remote=bool(item.get("remote", False)),
            url=str(item["url"]),
            description=item.get("description"),
            tags=[str(tag).strip() for tag in raw_tags if str(tag).strip()],
            job_types=[str(jt).strip() for jt in raw_job_types if str(jt).strip()],
            published_at=published_at,
        )
