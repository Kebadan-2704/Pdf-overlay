from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.processors.docx_reflow import find_libreoffice_binary

router = APIRouter(prefix="/system", tags=["System"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    lo_bin = find_libreoffice_binary()
    return {
        "status": "healthy" if db_ok else "degraded",
        "app_name": settings.APP_NAME,
        "database_connected": db_ok,
        "database_dialect": "postgresql" if "postgresql" in settings.DATABASE_URL else "sqlite",
        "libreoffice_available": lo_bin is not None,
        "celery_mode": (
            "redis"
            if (settings.REDIS_URL and not settings.CELERY_TASK_ALWAYS_EAGER)
            else "eager_in_process"
        ),
        "clamav_enabled": settings.CLAMAV_ENABLED,
    }
