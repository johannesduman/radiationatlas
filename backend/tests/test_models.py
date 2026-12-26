"""
Tests fuer die ORM-Modelle und Schema-Konvertierung.

Keine Live-DB — prueft SQLAlchemy-Metadaten (Tabellen-Definition,
ForeignKey-Constraints, CheckConstraints, Indexe, server_defaults)
und die Konvertierungshilfe zeitstempel_to_datetime.
"""

import pytest
from datetime import datetime, timezone

# ---------------------------------------------------------------------------
# ORM-Modell-Metadaten
# ---------------------------------------------------------------------------


class TestForeignKeys:
    """MAJOR 1: ForeignKey-Constraints im ORM — 8 REFERENCES aus der Migration."""

    def test_station_source_fk(self):
        from app.models.station import Station
        fk_cols = [str(fk) for fk in Station.source_id.foreign_keys]
        assert any("sources.id" in f for f in fk_cols)

    def test_measurement_station_fk(self):
        from app.models.measurement import Measurement
        fk_cols = [str(fk) for fk in Measurement.station_id.foreign_keys]
        assert any("stations.id" in f for f in fk_cols)

    def test_measurement_source_fk(self):
        from app.models.measurement import Measurement
        fk_cols = [str(fk) for fk in Measurement.source_id.foreign_keys]
        assert any("sources.id" in f for f in fk_cols)

    def test_measurement_ingest_run_fk(self):
        from app.models.measurement import Measurement
        fk_cols = [str(fk) for fk in Measurement.ingest_run_id.foreign_keys]
        assert any("ingest_runs.id" in f for f in fk_cols)

    def test_ingest_run_source_fk(self):
        from app.models.ingest_run import IngestRun
        fk_cols = [str(fk) for fk in IngestRun.source_id.foreign_keys]
        assert any("sources.id" in f for f in fk_cols)

    def test_baseline_station_fk(self):
        from app.models.baseline import StationBaseline
        fk_cols = [str(fk) for fk in StationBaseline.station_id.foreign_keys]
        assert any("stations.id" in f for f in fk_cols)

    def test_duplicate_station_a_fk(self):
        from app.models.duplicate import DuplicateLink
        fk_cols = [str(fk) for fk in DuplicateLink.station_a.foreign_keys]
        assert any("stations.id" in f for f in fk_cols)

    def test_duplicate_station_b_fk(self):
        from app.models.duplicate import DuplicateLink
        fk_cols = [str(fk) for fk in DuplicateLink.station_b.foreign_keys]
        assert any("stations.id" in f for f in fk_cols)


class TestCheckConstraints:
    """MINOR 7: CHECK-Constraints im ORM, passend zur Migration."""

    def test_station_lat_check(self):
        from app.models.station import Station
        checks = [c for c in Station.__table__.constraints if hasattr(c, "sqltext")]
        ck_names = [c.name for c in checks if c.name and c.name.startswith("ck_")]
        assert "ck_stations_lat" in ck_names

    def test_station_lon_check(self):
        from app.models.station import Station
        checks = [c for c in Station.__table__.constraints if hasattr(c, "sqltext")]
        ck_names = [c.name for c in checks if c.name and c.name.startswith("ck_")]
        assert "ck_stations_lon" in ck_names

    def test_measurement_qualitaetsflag_check(self):
        from app.models.measurement import Measurement
        checks = [c for c in Measurement.__table__.constraints if hasattr(c, "sqltext")]
        ck_names = [c.name for c in checks if c.name and c.name.startswith("ck_")]
        assert "ck_measurements_qualitaetsflag" in ck_names

    def test_duplicate_typ_check(self):
        from app.models.duplicate import DuplicateLink
        checks = [c for c in DuplicateLink.__table__.constraints if hasattr(c, "sqltext")]
        ck_names = [c.name for c in checks if c.name and c.name.startswith("ck_")]
        assert "ck_duplicate_links_typ" in ck_names


class TestIndexes:
    """MINOR 5: idx_ingest_gestartet mit DESC-Sortierung."""

    def test_ingest_gestartet_desc(self):
        from app.models.ingest_run import IngestRun
        idx = None
        for i in IngestRun.__table__.indexes:
            if i.name == "idx_ingest_gestartet":
                idx = i
                break
        assert idx is not None, "idx_ingest_gestartet nicht gefunden"
        # postgresql_ops sollte "DESC" fuer gestartet_am enthalten
        ops = idx.dialect_options.get("postgresql", {}).get("ops", {})
        assert ops.get("gestartet_am") == "DESC"

    def test_measurements_station_zeit_desc(self):
        from app.models.measurement import Measurement
        idx = None
        for i in Measurement.__table__.indexes:
            if i.name == "idx_measurements_station_zeit":
                idx = i
                break
        assert idx is not None
        ops = idx.dialect_options.get("postgresql", {}).get("ops", {})
        assert ops.get("zeitstempel") == "DESC"


class TestServerDefaults:
    """MAJOR 3: duplicate_links.erstellt_am hat server_default=now()."""

    def test_duplicate_erstellt_am_server_default(self):
        from app.models.duplicate import DuplicateLink
        col = DuplicateLink.__table__.c.erstellt_am
        assert col.server_default is not None, "erstellt_am braucht server_default"


class TestUnusedImports:
    """MAJOR 2: Ungenutzte Imports entfernt."""

    def test_source_no_get_engine(self):
        import app.models.source as mod
        source_code = open(mod.__file__).read()
        assert "get_engine" not in source_code

    def test_station_no_relationship(self):
        import app.models.station as mod
        source_code = open(mod.__file__).read()
        assert "relationship" not in source_code


# ---------------------------------------------------------------------------
# Schema: qualitaetsflag Literal (MINOR 6)
# ---------------------------------------------------------------------------


class TestQualitaetsflagLiteral:
    """MINOR 6: MeasurementCreate.qualitaetsflag ist Literal mit 9 Werten."""

    @pytest.mark.parametrize("flag", [
        "raw_ok",
        "converted_from_nSvh",
        "converted_from_nGyh",
        "cpm_relative",
        "rejected_negative",
        "rejected_zero_coord",
        "rejected_future_ts",
        "rejected_outlier",
        "stale",
    ])
    def test_valid_flags_accepted(self, flag):
        from app.schemas.measurement import MeasurementCreate
        m = MeasurementCreate(
            zeitstempel="2026-12-04T11:00:00Z",
            rohwert=0.1,
            roheinheit="µSv/h",
            qualitaetsflag=flag,
            source_id="test",
        )
        assert m.qualitaetsflag == flag

    def test_invalid_flag_rejected(self):
        from app.schemas.measurement import MeasurementCreate
        from pydantic import ValidationError
        with pytest.raises(ValidationError):
            MeasurementCreate(
                zeitstempel="2026-12-04T11:00:00Z",
                rohwert=0.1,
                roheinheit="µSv/h",
                qualitaetsflag="nicht_erlaubt",
                source_id="test",
            )


# ---------------------------------------------------------------------------
# Konvertierungshilfe: zeitstempel_to_datetime (MAJOR 4)
# ---------------------------------------------------------------------------


class TestZeitstempelToDatetime:
    """MAJOR 4: ISO-String → timezone-aware datetime."""

    def test_z_suffix(self):
        from app.schemas.converters import zeitstempel_to_datetime
        result = zeitstempel_to_datetime("2026-12-04T11:40:00Z")
        assert result == datetime(2026, 12, 4, 11, 40, 0, tzinfo=timezone.utc)

    def test_offset_plus(self):
        from app.schemas.converters import zeitstempel_to_datetime
        result = zeitstempel_to_datetime("2026-12-04T11:40:00+00:00")
        assert result is not None
        assert result.tzinfo is not None

    def test_offset_nonzero(self):
        from app.schemas.converters import zeitstempel_to_datetime
        result = zeitstempel_to_datetime("2026-12-04T12:40:00+01:00")
        assert result is not None
        assert result.tzinfo is not None

    def test_naive_becomes_utc(self):
        from app.schemas.converters import zeitstempel_to_datetime
        result = zeitstempel_to_datetime("2026-12-04T11:40:00")
        assert result == datetime(2026, 12, 4, 11, 40, 0, tzinfo=timezone.utc)

    def test_empty_string_returns_none(self):
        from app.schemas.converters import zeitstempel_to_datetime
        assert zeitstempel_to_datetime("") is None

    def test_whitespace_returns_none(self):
        from app.schemas.converters import zeitstempel_to_datetime
        assert zeitstempel_to_datetime("   ") is None

    def test_invalid_string_returns_none(self):
        from app.schemas.converters import zeitstempel_to_datetime
        assert zeitstempel_to_datetime("kaputt") is None

    def test_none_returns_none(self):
        from app.schemas.converters import zeitstempel_to_datetime
        assert zeitstempel_to_datetime(None) is None  # type: ignore[arg-type]

    def test_result_is_always_timezone_aware(self):
        """Alle gueltigen Ergebnisse haben tzinfo gesetzt."""
        from app.schemas.converters import zeitstempel_to_datetime
        for s in [
            "2026-12-04T11:40:00Z",
            "2026-12-04T11:40:00+00:00",
            "2026-12-04T11:40:00+05:30",
            "2026-12-04T11:40:00",
        ]:
            result = zeitstempel_to_datetime(s)
            assert result is not None
            assert result.tzinfo is not None, f"tzinfo fehlt fuer {s}"
