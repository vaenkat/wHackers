"""FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.seed import ensure_demo_user
from app.db.session import SessionLocal, get_db


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Ensure the demo user exists on startup when the database is reachable."""
    db = SessionLocal()
    try:
        ensure_demo_user(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="Procrastination Bouncer",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/api/health")
def health_check(db: Session = Depends(get_db)) -> dict[str, str]:
    """Verify API and PostgreSQL database connectivity."""
    settings = get_settings()
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connectivity check failed.",
        ) from exc

    return {
        "status": "ok",
        "environment": settings.app_env,
        "database": "connected",
    }
