from app.sources.arbeitnow import ArbeitnowSource
from app.sources.base import BaseJobSource
from app.sources.jobicy import JobicySource
from app.sources.mock import MockSource

_SOURCES: dict[str, type[BaseJobSource]] = {
    ArbeitnowSource.name: ArbeitnowSource,
    JobicySource.name: JobicySource,
    MockSource.name: MockSource,
}


def get_source(name: str) -> BaseJobSource:
    source_cls = _SOURCES.get(name)
    if source_cls is None:
        available = ", ".join(sorted(_SOURCES))
        raise ValueError(f"Unknown job source '{name}'. Available: {available}")
    return source_cls()


def list_sources() -> list[str]:
    return sorted(_SOURCES)
