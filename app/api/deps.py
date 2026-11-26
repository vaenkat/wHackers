"""Shared FastAPI dependencies for user scoping."""

from fastapi import Depends
from sqlalchemy.orm import Session

from app.db.seed import ensure_demo_user
from app.db.session import get_db
from app.models.models import User


def get_current_user(db: Session = Depends(get_db)) -> User:
    """Resolve the active user server-side (seeded demo user for MVP)."""
    return ensure_demo_user(db)
