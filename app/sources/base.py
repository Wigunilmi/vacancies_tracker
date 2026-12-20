import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import httpx


def fetch_json_with_retry(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    timeout: float = 15.0,
    max_attempts: int = 2,
    retry_delay: float = 1.0,
) -> dict[str, Any]:
    """Fetch JSON from URL with retry on network errors, 429, or 5xx responses."""
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            with httpx.Client(timeout=timeout, follow_redirects=True) as client:
                response = client.get(url, params=params)
            if response.status_code == 429 or response.status_code >= 500:
                response.raise_for_status()
            response.raise_for_status()
            return response.json()
        except (httpx.RequestError, httpx.HTTPStatusError) as exc:
            last_exc = exc
            is_retryable = isinstance(exc, httpx.RequestError) or (
                isinstance(exc, httpx.HTTPStatusError)
                and (exc.response.status_code == 429 or exc.response.status_code >= 500)
            )
            if not is_retryable or attempt >= max_attempts:
                raise
            time.sleep(retry_delay)

    assert last_exc is not None
    raise last_exc


@dataclass(slots=True)
class NormalizedVacancy:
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


class BaseJobSource(ABC):
    name: str

    @abstractmethod
    def fetch(self) -> list[NormalizedVacancy]:
        """Fetch and normalize vacancies from the source."""
