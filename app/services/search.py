import re
from collections.abc import Sequence
from typing import Any

from sqlalchemy import JSON, String, and_, cast, or_, true
from sqlalchemy.sql.elements import ColumnElement

SYNONYM_GROUPS: dict[str, list[str]] = {
    "backend": ["backend", "back-end", "back end"],
    "back-end": ["backend", "back-end", "back end"],
    "frontend": ["frontend", "front-end", "front end"],
    "front-end": ["frontend", "front-end", "front end"],
    "fullstack": ["fullstack", "full-stack", "full stack"],
    "full-stack": ["fullstack", "full-stack", "full stack"],
    "dev": ["dev", "developer", "engineer"],
    "developer": ["developer", "dev", "engineer"],
    "eng": ["eng", "engineer", "developer"],
    "engineer": ["engineer", "eng", "developer"],
    "software": ["software", "swe"],
    "swe": ["swe", "software engineer", "software developer", "software engineering"],
    "jr": ["jr", "junior"],
    "junior": ["junior", "jr"],
    "sr": ["sr", "senior"],
    "senior": ["senior", "sr"],
    "intern": ["intern", "internship", "trainee"],
    "internship": ["internship", "intern", "trainee"],
    "trainee": ["trainee", "intern", "internship"],
    "py": ["py", "python"],
    "python": ["python", "py"],
    "js": ["js", "javascript"],
    "javascript": ["javascript", "js"],
    "ts": ["ts", "typescript"],
    "typescript": ["typescript", "ts"],
    "ml": ["ml", "machine learning"],
    "qa": ["qa", "quality assurance", "tester"],
    "tester": ["tester", "qa", "quality assurance"],
    "devops": ["devops", "sre"],
    "sre": ["sre", "devops"],
}


def expand_token(token: str) -> list[str]:
    normalized = token.strip().lower()
    if not normalized:
        return []
    variants = SYNONYM_GROUPS.get(normalized, [normalized])
    result: list[str] = []
    seen: set[str] = set()
    for item in [normalized, *variants]:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def tokenize_query(query: str) -> list[str]:
    parts = re.split(r"[\s,/]+", query.strip().lower())
    result: list[str] = []
    seen: set[str] = set()
    for part in parts:
        if part and part not in seen:
            seen.add(part)
            result.append(part)
    return result


def build_vacancy_text_condition(
    tokens: list[str],
    columns: Sequence[Any],
) -> ColumnElement[bool]:
    if not tokens or not columns:
        return true()

    text_columns = [
        cast(col, String) if isinstance(getattr(col, "type", None), JSON) else col
        for col in columns
    ]

    token_groups: list[ColumnElement[bool]] = []
    for token in tokens:
        variants = expand_token(token)
        term_clauses = [
            col_expr.ilike(f"%{term}%")
            for term in variants
            for col_expr in text_columns
        ]
        token_groups.append(or_(*term_clauses))

    return and_(*token_groups)
