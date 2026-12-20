import logging
from datetime import datetime

import httpx
from sqlalchemy import String, cast, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.db.models import SearchProfile, User, Vacancy, utc_now

logger = logging.getLogger(__name__)


def send_telegram_message(chat_id: str, text: str) -> bool:
    token = settings.TELEGRAM_BOT_TOKEN.strip()
    if not token:
        logger.debug("TELEGRAM_BOT_TOKEN is empty; skipping Telegram notification.")
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "disable_web_page_preview": True,
    }
    try:
        with httpx.Client(timeout=10.0) as client:
            response = client.post(url, json=payload)
        if response.status_code == 200:
            return True
        logger.warning(
            "Telegram API returned status %d: %s",
            response.status_code,
            response.text,
        )
        return False
    except httpx.RequestError as exc:
        logger.warning("Failed to send Telegram message: %s", exc)
        return False


def _find_profile_matches(
    db: Session,
    profile: SearchProfile,
    since: datetime | None,
) -> list[Vacancy]:
    filters = []
    if profile.remote_only:
        filters.append(Vacancy.is_remote.is_(True))

    if profile.keywords:
        kw_clauses = []
        for kw in profile.keywords:
            pattern = f"%{kw}%"
            kw_clauses.append(Vacancy.title.ilike(pattern))
            kw_clauses.append(Vacancy.description.ilike(pattern))
            kw_clauses.append(cast(Vacancy.tags, String).ilike(pattern))
        filters.append(or_(*kw_clauses))

    if since is not None:
        filters.append(
            or_(Vacancy.published_at > since, Vacancy.created_at > since)
        )

    stmt = (
        select(Vacancy)
        .where(*filters)
        .order_by(Vacancy.published_at.desc().nulls_last(), Vacancy.id.desc())
        .limit(5)
    )
    return list(db.scalars(stmt).all())


def notify_matching_profiles(db: Session, since: datetime | None = None) -> int:
    profiles = list(
        db.scalars(
            select(SearchProfile)
            .join(SearchProfile.user)
            .options(joinedload(SearchProfile.user))
            .where(
                SearchProfile.notify_telegram.is_(True),
                User.telegram_chat_id.is_not(None),
                User.telegram_chat_id != "",
            )
        ).all()
    )

    sent_count = 0
    for profile in profiles:
        chat_id = (profile.user.telegram_chat_id or "").strip()
        if not chat_id:
            continue

        effective_since = profile.last_notified_at or since
        matches = _find_profile_matches(db, profile, effective_since)
        if not matches:
            continue

        lines = [f"New vacancies for '{profile.name}':"]
        for vacancy in matches:
            lines.append(f"- {vacancy.title} — {vacancy.company_name}\n  {vacancy.url}")
        message_text = "\n".join(lines)

        if send_telegram_message(chat_id, message_text):
            profile.last_notified_at = utc_now()
            db.commit()
            sent_count += 1

    return sent_count
