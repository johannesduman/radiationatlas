"""
SQLAlchemy-Engine, SessionLocal und get_db-Dependency.

Der Engine wird nur erzeugt, wenn DB_DSN gesetzt ist.
Ohne DB (lokale Tests) bleibt engine auf None.
"""

from typing import Optional

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings

_engine = None
_SessionLocal: Optional[sessionmaker] = None


def get_engine():
    """Lazy Engine-Erzeugung. Nur mit gueltigem DB_DSN."""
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


def get_db():
    """FastAPI-Dependency: yield eine DB-Session pro Request."""
    session_local = get_session_local()
    if session_local is None:
        raise RuntimeError(
            "Datenbank nicht konfiguriert. RADAR_DB_DSN setzen oder "
            "Unit-Tests gegen Fixtures verwenden."
        )
    db: Session = session_local()
    try:
        yield db
    finally:
        db.close()
