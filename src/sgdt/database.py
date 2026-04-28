"""Database engine and session helpers for SGDT.

SQLite is the default local database, but callers can provide any SQLAlchemy
database URL, including PostgreSQL or Azure SQL URLs, without changing models.
"""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from sgdt.models import Base


DEFAULT_DATABASE_URL = "sqlite:///sgdt.db"


def create_database_engine(database_url: str = DEFAULT_DATABASE_URL) -> Engine:
    """Create an SQLAlchemy engine for the configured database URL."""

    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args, future=True)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return a configured SQLAlchemy session factory."""

    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def initialize_database(engine: Engine) -> None:
    """Create all SGDT tables for the configured database."""

    Base.metadata.create_all(bind=engine)


@contextmanager
def session_scope(session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    """Provide a transactional session scope with rollback on errors."""

    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
