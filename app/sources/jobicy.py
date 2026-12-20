from datetime import UTC, datetime
from typing import Any

from app.sources.base import BaseJobSource, NormalizedVacancy, fetch_json_with_retry


def _normalize_str_list(value: Any, *, lowercase: bool = False) -> list[str]:
    if value is None:
        return []
    items = [value] if isinstance(value, str) else list(value)
    result: list[str] = []
    for item in items:
        text = str(item).strip()
        if not text:
            continue
        result.append(text.lower() if lowercase else text)
    return result


def _parse_iso_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class JobicySource(BaseJobSource):
    name = "jobicy"
    api_url = "https://jobicy.com/api/jobs?count=50"

    def fetch(self) -> list[NormalizedVacancy]:
        payload = fetch_json_with_retry(self.api_url, timeout=15.0, max_attempts=2)
        items: list[dict[str, Any]] = payload.get("jobs", [])
        return [self._normalize(item) for item in items]

    def _normalize(self, item: dict[str, Any]) -> NormalizedVacancy:
        return NormalizedVacancy(
            source=self.name,
            external_id=str(item["id"]),
            title=str(item["jobTitle"]),
            company_name=str(item["companyName"]),
            location=item.get("jobGeo") or None,
            is_remote=True,
            url=str(item["url"]),
            description=item.get("jobDescription"),
            tags=_normalize_str_list(item.get("jobIndustry"), lowercase=True),
            job_types=_normalize_str_list(item.get("jobType")),
            published_at=_parse_iso_utc(item.get("pubDate")),
        )
