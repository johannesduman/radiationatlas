"""
Tabelle: ingest_runs
Protokoll jedes Datenabrufs.
"""

from sqlalchemy import BigInteger, Boolean, Column, DateTime, ForeignKey, Index, Integer, SmallInteger, String, Text

from app.models.source import Base


class IngestRun(Base):
    __tablename__ = "ingest_runs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    source_id = Column(
        String(64),
        ForeignKey("sources.id"),
        nullable=False,
        index=True,
    )
    gestartet_am = Column(DateTime(timezone=True), nullable=False)
    beendet_am = Column(DateTime(timezone=True))
    status = Column(String(16), nullable=False, server_default="laufend")
    anzahl_neu = Column(Integer, server_default="0")
    anzahl_aktualisiert = Column(Integer, server_default="0")
    # Messungen, die nicht persistiert werden konnten (keine station_id /
    # ungueltiger Zeitstempel) — seit 2026-12-24, sonst bleibt ein stummer
    # Totalausfall (z. B. EPA ohne Stationskoordinaten) unsichtbar.
    anzahl_uebersprungen = Column(Integer, nullable=False, server_default="0")
    fehler = Column(Text)
    timeout = Column(Boolean, server_default="false")
    http_status = Column(SmallInteger)

    __table_args__ = (
        Index("idx_ingest_source_status", "source_id", "status"),
        Index(
            "idx_ingest_gestartet",
            "gestartet_am",
            postgresql_ops={"gestartet_am": "DESC"},
        ),
    )
