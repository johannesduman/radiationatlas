"""
SQLAlchemy engine, SessionLocal and get_db dependency.

The engine is only created if DB_DSN is set.
Without a DB (local tests), engine stays None.
"""

import asyncio
from typing import Optional

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings

# Pool: 5 + 10 = 15 connections. Requests may use at most 10 of them at once;
# the rest stays free for chat and ingest, which open their own sessions.
_REQUEST_SLOTS = 10
_request_slots = asyncio.Semaphore(_REQUEST_SLOTS)

_engine = None
_SessionLocal: Optional[sessionmaker] = None


def get_engine():
    """Lazy engine creation. Only with a valid DB_DSN."""
    global _engine
    if _engine is None and settings.db_dsn:
        _engine = create_engine(
            settings.db_dsn,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
        )
    return _engine


def get_session_local() -> Optional[sessionmaker]:
    global _SessionLocal
    if _SessionLocal is None and get_engine() is not None:
        _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=get_engine())
    return _SessionLocal


async def get_db():
    """FastAPI dependency: yield one DB session per request.

    Deliberately `async`: surplus requests wait here without occupying a worker
    thread. Waiting inside the pool instead stalls the whole API, because
    requests that already hold a connection also need a thread to finish.
    """
    session_local = get_session_local()
    if session_local is None:
        raise RuntimeError(
            "Datenbank nicht konfiguriert. RADAR_DB_DSN setzen oder "
            "Unit-Tests gegen Fixtures verwenden."
        )
    async with _request_slots:
        db: Session = session_local()
        try:
            yield db
        finally:
            db.close()
