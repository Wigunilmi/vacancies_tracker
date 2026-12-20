from sqlalchemy import func, select

from app.core.security import hash_password
from app.db.models import Application, SearchProfile, User, Vacancy, utc_now
from app.db.session import SessionLocal
from app.services.sync import sync_source

DEMO_EMAIL = "demo@example.com"
DEMO_PASSWORD = "demo12345"
DEMO_PROFILE_NAME = "Python Backend Remote"


def seed_demo_data() -> None:
    db = SessionLocal()
    try:
        mock_count = (
            db.scalar(
                select(func.count())
                .select_from(Vacancy)
                .where(Vacancy.source == "mock")
            )
            or 0
        )
        if mock_count == 0:
            run = sync_source(db, "mock")
            print(f"Synced mock vacancies: inserted={run.inserted_count}")
        else:
            print(f"Mock vacancies already present: {mock_count}")

        user = db.scalar(select(User).where(User.email == DEMO_EMAIL))
        if user is None:
            user = User(
                email=DEMO_EMAIL,
                password_hash=hash_password(DEMO_PASSWORD),
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            print(f"Created demo user: {DEMO_EMAIL}")
        else:
            print(f"Demo user already exists: {DEMO_EMAIL}")

        profile = db.scalar(
            select(SearchProfile).where(
                SearchProfile.user_id == user.id,
                SearchProfile.name == DEMO_PROFILE_NAME,
            )
        )
        if profile is None:
            profile = SearchProfile(
                user_id=user.id,
                name=DEMO_PROFILE_NAME,
                keywords=["python", "fastapi"],
                remote_only=True,
                notify_telegram=False,
            )
            db.add(profile)
            db.commit()
            print(f"Created search profile: {DEMO_PROFILE_NAME}")
        else:
            print(f"Search profile already exists: {DEMO_PROFILE_NAME}")

        mock_vacancies = list(
            db.scalars(
                select(Vacancy)
                .where(Vacancy.source == "mock")
                .order_by(Vacancy.id.asc())
                .limit(2)
            ).all()
        )
        desired_apps = [
            ("applied", "Applied via company careers page."),
            ("saved", "Interesting backend role to review later."),
        ]
        created_apps = 0
        for vacancy, (app_status, notes) in zip(mock_vacancies, desired_apps, strict=False):
            existing_app = db.scalar(
                select(Application).where(
                    Application.user_id == user.id,
                    Application.vacancy_id == vacancy.id,
                )
            )
            if existing_app is None:
                db.add(
                    Application(
                        user_id=user.id,
                        vacancy_id=vacancy.id,
                        status=app_status,
                        notes=notes,
                        applied_at=utc_now() if app_status == "applied" else None,
                    )
                )
                created_apps += 1
        if created_apps:
            db.commit()
        print(f"Demo applications created: {created_apps}")
    finally:
        db.close()


if __name__ == "__main__":
    seed_demo_data()
