import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.sources.base import BaseJobSource, NormalizedVacancy

MOCK_DATA_PATH = Path(__file__).with_name("mock_data.json")


class MockSource(BaseJobSource):
    name = "mock"

    def __init__(self, data_path: Path = MOCK_DATA_PATH) -> None:
        self.data_path = data_path

    def fetch(self) -> list[NormalizedVacancy]:
        raw_items: list[dict[str, Any]] = json.loads(
            self.data_path.read_text(encoding="utf-8")
        )
        return [self._normalize(item) for item in raw_items]

    def _normalize(self, item: dict[str, Any]) -> NormalizedVacancy:
        published_raw = item.get("published_at")
        published_at = (
            datetime.fromisoformat(published_raw).astimezone(UTC)
            if published_raw
            else None
        )
        return NormalizedVacancy(
            source=self.name,
            external_id=str(item["external_id"]),
            title=str(item["title"]),
            company_name=str(item["company_name"]),
            location=item.get("location"),
            is_remote=bool(item.get("is_remote", False)),
            url=str(item["url"]),
            description=item.get("description"),
            tags=[str(tag) for tag in item.get("tags", [])],
            job_types=[str(jt) for jt in item.get("job_types", [])],
            published_at=published_at,
        )
