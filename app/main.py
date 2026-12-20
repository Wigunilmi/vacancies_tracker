from fastapi import FastAPI

from app.api.v1.auth import router as auth_router
from app.api.v1.health import router as health_router
from app.api.v1.sync import router as sync_router
from app.api.v1.vacancies import router as vacancies_router
from app.core.config import settings

app = FastAPI(title=settings.APP_NAME)
app.include_router(health_router)
app.include_router(auth_router)
app.include_router(vacancies_router)
app.include_router(sync_router)
