"""
Tests fuer die Schemaerweiterungen.

Prueft, dass die neuen Felder in ORM-Modellen und Pydantic-Schemas
vorhanden sind und die Default-Werte korrekt sind.
"""

from app.models.source import Source
from app.models.station import Station
from app.models.measurement import Measurement
from app.schemas.source import SourceRead
from app.schemas.station import StationCreate, StationRead
from app.schemas.measurement import MeasurementCreate, MeasurementRead


# --- Source: quellentyp ---


def test_source_model_has_quellentyp():
    """Source-ORM hat die Spalte 'quellentyp' mit server_default 'amtlich'."""
    col = Source.__table__.c.quellentyp
    assert col is not None
    assert col.server_default.arg == "amtlich"
    assert col.nullable is False


def test_source_read_schema_has_quellentyp():
    """SourceRead hat Feld 'quellentyp' mit Default 'amtlich'."""
    src = SourceRead(
        id="bfs_odl",
        name="BfS ODL",
        land="DE",
        typ="amtlich",
        endpoint="https://example.com",
        format="WFS",
        einheit="µSv/h",
        status="aktiv",
    )
    assert src.quellentyp == "amtlich"


# --- Station: station_typ + bestaetigt ---


def test_station_model_has_station_typ_and_bestaetigt():
    """Station-ORM hat station_typ (server_default 'unbekannt') und bestaetigt (server_default true)."""
    typ_col = Station.__table__.c.station_typ
    assert typ_col is not None
    assert typ_col.server_default.arg == "unbekannt"

    bst_col = Station.__table__.c.bestaetigt
    assert bst_col is not None
    assert bst_col.server_default.arg == "true"
    assert bst_col.nullable is False


def test_station_create_defaults():
    """StationCreate hat station_typ='unbekannt' und bestaetigt=True als Default."""
    st = StationCreate(
        source_id="bfs_odl",
        name="Test-Station",
        lat=50.0,
        lon=10.0,
    )
    assert st.station_typ == "unbekannt"
    assert st.bestaetigt is True


def test_station_create_with_buergernetz():
    """StationCreate kann als unbestaegt (Buergernetz) erzeugt werden."""
    st = StationCreate(
        source_id="safecast",
        name="Safecast device 65001",
        lat=34.48,
        lon=136.16,
        station_typ="mobile",
        bestaetigt=False,
    )
    assert st.station_typ == "mobile"
    assert st.bestaetigt is False


def test_station_read_has_new_fields():
    """StationRead hat station_typ und bestaetigt."""
    st = StationRead(
        id=1,
        source_id="bfs_odl",
        name="Test",
        lat=50.0,
        lon=10.0,
        aktiv=True,
        station_typ="fest",
        bestaetigt=True,
    )
    assert st.station_typ == "fest"
    assert st.bestaetigt is True


# --- Measurement: devicetype_id ---


def test_measurement_model_has_devicetype_id():
    """Measurement-ORM hat die Spalte 'devicetype_id' (optional)."""
    col = Measurement.__table__.c.devicetype_id
    assert col is not None
    assert col.nullable is True


def test_measurement_create_has_devicetype_id():
    """MeasurementCreate hat devicetype_id als optionales Feld (Default None)."""
    m = MeasurementCreate(
        zeitstempel="2026-12-05T00:00:00Z",
        rohwert=0.1,
        roheinheit="µSv/h",
        qualitaetsflag="raw_ok",
        source_id="bfs_odl",
    )
    assert m.devicetype_id is None


def test_measurement_create_with_devicetype():
    """MeasurementCreate kann devicetype_id gesetzt werden."""
    m = MeasurementCreate(
        zeitstempel="2026-12-05T00:00:00Z",
        rohwert=46.0,
        roheinheit="cpm",
        qualitaetsflag="cpm_relative",
        source_id="safecast",
        devicetype_id="Pointcast V1",
    )
    assert m.devicetype_id == "Pointcast V1"


def test_measurement_read_has_devicetype_id():
    """MeasurementRead hat devicetype_id."""
    m = MeasurementRead(
        id=1,
        station_id=1,
        zeitstempel="2026-12-05T00:00:00Z",
        rohwert=46.0,
        roheinheit="cpm",
        source_id="safecast",
        devicetype_id="Pointcast V1",
    )
    assert m.devicetype_id == "Pointcast V1"
