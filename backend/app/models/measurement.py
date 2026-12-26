"""
Tabelle: measurements
Einzelne Messwerte. Groesste Tabelle (>10 Mio. Zeilen erwartbar).
Deutsche Spaltennamen: rohwert, roheinheit, wert_usvh, einheit_usvh,
qualitaetsflag, messgroesse, zeitstempel.
"""

from sqlalchemy import BigInteger, CheckConstraint, Column, DateTime, Double, ForeignKey, Index, String

from app.models.source import Base


class Measurement(Base):
    __tablename__ = "measurements"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    station_id = Column(
        BigInteger,
        ForeignKey("stations.id"),
        nullable=False,
        index=True,
    )
    zeitstempel = Column(DateTime(timezone=True), nullable=False)
    rohwert = Column(Double, nullable=False)
    roheinheit = Column(String(16), nullable=False)
    wert_usvh = Column(Double)
    einheit_usvh = Column(String(16), server_default="µSv/h")
    qualitaetsflag = Column(String(32))
    messgroesse = Column(String(64))
    source_id = Column(
        String(64),
        ForeignKey("sources.id"),
        nullable=False,
        index=True,
    )
    ingest_run_id = Column(
        BigInteger,
        ForeignKey("ingest_runs.id"),
        index=True,
    )
    # Safecast devicetype_id (z. B. "Pointcast V1" = fixed, None = mobile)
    devicetype_id = Column(String(64))

    __table_args__ = (
        CheckConstraint(
            "qualitaetsflag IN ("
            "'raw_ok','converted_from_nSvh','converted_from_nGyh',"
            "'cpm_relative','rejected_negative','rejected_zero_coord',"
            "'rejected_future_ts','rejected_outlier','stale'"
            ")",
            name="ck_measurements_qualitaetsflag",
        ),
        Index("idx_measurements_station_zeit", "station_id", "zeitstempel", postgresql_ops={"zeitstempel": "DESC"}),
        Index("idx_measurements_zeitstempel", "zeitstempel"),
    )
