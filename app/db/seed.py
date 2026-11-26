"""Idempotent demo user seed for MVP development."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.models import User


def ensure_demo_user(db: Session) -> User:
    """Return the seeded demo user, creating it if absent."""
    settings = get_settings()
    existing = db.scalar(select(User).where(User.email == settings.demo_user_email))
    if existing is not None:
        return existing

    user = User(
        email=settings.demo_user_email,
        display_name=settings.demo_user_name,
        timezone=settings.demo_user_timezone,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
