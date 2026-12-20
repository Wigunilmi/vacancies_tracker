import logging

from apscheduler.schedulers.background import BackgroundScheduler

from app.core.config import settings
from app.db.session import SessionLocal
from app.services.notifier import notify_matching_profiles
from app.services.sync import sync_source
from app.sources.registry import list_sources

logger = logging.getLogger(__name__)

_scheduler: BackgroundScheduler | None = None


def parse_sync_sources(raw: str) -> list[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


def run_scheduled_sync() -> None:
    sources = parse_sync_sources(settings.SYNC_SOURCES)
    available = set(list_sources())

    for source_name in sources:
        if source_name not in available:
            logger.warning("Unknown sync source '%s', skipping.", source_name)
            continue

        db = SessionLocal()
        try:
            run = sync_source(db, source_name)
            if run.status == "success":
                logger.info(
                    "Scheduled sync finished for '%s': fetched=%d, inserted=%d, updated=%d",
                    source_name,
                    run.fetched_count,
                    run.inserted_count,
                    run.updated_count,
                )
            else:
                logger.error(
                    "Scheduled sync failed for '%s': %s",
                    source_name,
                    run.error_message,
                )
        except Exception:
            logger.exception("Unexpected error during scheduled sync for '%s'", source_name)
        finally:
            db.close()

    if settings.TELEGRAM_BOT_TOKEN.strip():
        notify_db = SessionLocal()
        try:
            sent = notify_matching_profiles(notify_db)
            logger.info("Telegram notifications sent: %d", sent)
        except Exception:
            logger.exception("Unexpected error during Telegram notification dispatch")
        finally:
            notify_db.close()


def get_scheduler() -> BackgroundScheduler | None:
    return _scheduler


def start_scheduler() -> None:
    global _scheduler

    if not settings.SYNC_ENABLED:
        logger.info("Background vacancy sync scheduler is disabled (SYNC_ENABLED=False).")
        return

    if _scheduler is not None and _scheduler.running:
        return

    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        run_scheduled_sync,
        trigger="interval",
        minutes=settings.SYNC_INTERVAL_MINUTES,
        id="periodic_vacancy_sync",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    _scheduler = scheduler
    logger.info(
        "Background vacancy sync scheduler started (interval=%d min, sources=%s).",
        settings.SYNC_INTERVAL_MINUTES,
        settings.SYNC_SOURCES,
    )


def stop_scheduler() -> None:
    global _scheduler

    if _scheduler is not None:
        if _scheduler.running:
            _scheduler.shutdown(wait=False)
        _scheduler = None
        logger.info("Background vacancy sync scheduler stopped.")
