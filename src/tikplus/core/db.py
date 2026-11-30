"""SQLAlchemy 2.0 engine, session factory, and declarative Base.

Provides the project-wide ``Base`` model class, cached engine/sessionmaker
bound to ``DATABASE_URL``, and the ``get_db`` FastAPI session dependency.
"""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from tikplus.core.config import get_settings


class Base(DeclarativeBase):
    """Project-wide SQLAlchemy declarative base class."""


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Create and cache the SQLAlchemy engine bound to ``DATABASE_URL``."""
    settings = get_settings()
    return create_engine(
        settings.database_url,
        echo=False,
        pool_pre_ping=True,
    )


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Return a cached ``sessionmaker`` bound to the default engine."""
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """Yield a synchronous SQLAlchemy ``Session`` and close it on exit."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()
