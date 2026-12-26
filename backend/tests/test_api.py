"""
API-Tests fuer /api/v1.

Nutzt FastAPI TestClient mit dependency_overrides:
get_repository wird durch eine InMemoryRepository mit festen Testdaten ersetzt.
Keine Live-DB noetig.
"""

import pytest
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient

from app.main import app
from app.api.v1.deps import InMemoryRepository, get_repository
from app.schemas.source import SourceRead
from app.schemas.station import StationRead
from app.schemas.measurement import MeasurementRead


# ── Testdaten (canned) ───────────────────────────────────────────────────────

SOURCES = [
    SourceRead(
        id="bfs_odl",
        name="BfS ODL",
        land="DE",
        betreiber="BfS",
        typ="amtlich",
        endpoint="https://example.com/bfs",
        format="WFS 1.1.0 / GeoJSON",
        einheit="µSv/h",
        messgroesse="Gamma-Ortsdosisleistung",
        intervall="1h",
        stationen_ca=1700,
        status="aktiv",
    ),
    SourceRead(
        id="stuk_fmi",
        name="STUK/FMI",
        land="FI",
        betreiber="STUK / FMI",
        typ="amtlich",
        endpoint="https://example.com/fmi",
        format="WFS 2.0.0 / XML",
        einheit="µSv/h",
        intervall="10 min",
        stationen_ca=255,
        status="aktiv",
    ),
]

STATIONS = [
    StationRead(id=1, source_id="bfs_odl", name="Berlin", lat=52.52, lon=13.405, aktiv=True, hoehe=34.0),
    StationRead(id=2, source_id="bfs_odl", name="Muenchen", lat=48.14, lon=11.58, aktiv=False, hoehe=520.0),
    StationRead(id=3, source_id="stuk_fmi", name="Helsinki", lat=60.17, lon=24.94, aktiv=True),
    StationRead(id=4, source_id="bfs_odl", name="Hamburg", lat=53.55, lon=9.99, aktiv=True),
    StationRead(id=5, source_id="stuk_fmi", name="Tampere", lat=61.50, lon=23.79, aktiv=False),
]

MEASUREMENTS = [
    MeasurementRead(
        id=1, station_id=1, zeitstempel="2026-12-01T10:00:00+00:00",
        rohwert=0.12, roheinheit="µSv/h", wert_usvh=0.12, einheit_usvh="µSv/h",
        qualitaetsflag="raw_ok", source_id="bfs_odl",
    ),
    MeasurementRead(
        id=2, station_id=1, zeitstempel="2026-12-01T11:00:00+00:00",
        rohwert=0.13, roheinheit="µSv/h", wert_usvh=0.13, einheit_usvh="µSv/h",
        qualitaetsflag="raw_ok", source_id="bfs_odl",
    ),
    MeasurementRead(
        id=3, station_id=3, zeitstempel="2026-12-01T10:00:00+00:00",
        rohwert=0.09, roheinheit="µSv/h", wert_usvh=0.09, einheit_usvh="µSv/h",
        qualitaetsflag="raw_ok", source_id="stuk_fmi",
    ),
    MeasurementRead(
        id=4, station_id=2, zeitstempel="2026-12-01T10:30:00+00:00",
        rohwert=0.11, roheinheit="µSv/h", wert_usvh=0.11, einheit_usvh="µSv/h",
        qualitaetsflag="raw_ok", source_id="bfs_odl",
    ),
    MeasurementRead(
        id=5, station_id=4, zeitstempel="2026-12-01T10:30:00+00:00",
        rohwert=0.10, roheinheit="µSv/h", wert_usvh=0.10, einheit_usvh="µSv/h",
        qualitaetsflag="raw_ok", source_id="bfs_odl",
    ),
]


# ── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture
def repo() -> InMemoryRepository:
    return InMemoryRepository(
        sources=SOURCES,
        stations=STATIONS,
        measurements=MEASUREMENTS,
    )


@pytest.fixture
def client(repo: InMemoryRepository) -> TestClient:
    app.dependency_overrides[get_repository] = lambda: repo
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


# ── /health ──────────────────────────────────────────────────────────────────

class TestHealth:
    def test_health_returns_200(self, client: TestClient):
        resp = client.get("/api/v1/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert "version" in data

    def test_health_top_level(self, client: TestClient):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"


# ── /sources ─────────────────────────────────────────────────────────────────

class TestSources:
    def test_list_sources(self, client: TestClient):
        resp = client.get("/api/v1/sources")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        ids = {item["id"] for item in data}
        assert ids == {"bfs_odl", "stuk_fmi"}

    def test_source_fields(self, client: TestClient):
        resp = client.get("/api/v1/sources")
        first = resp.json()[0]
        assert "id" in first
        assert "name" in first
        assert "land" in first
        assert "einheit" in first
        assert "status" in first


# ── /stations ────────────────────────────────────────────────────────────────

class TestStations:
    def test_list_stations_no_filter(self, client: TestClient):
        resp = client.get("/api/v1/stations")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 5

    def test_list_stations_filter_source_bfs(self, client: TestClient):
        resp = client.get("/api/v1/stations?source_id=bfs_odl")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 3
        for item in data:
            assert item["source_id"] == "bfs_odl"

    def test_list_stations_filter_source_stuk(self, client: TestClient):
        resp = client.get("/api/v1/stations?source_id=stuk_fmi")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        for item in data:
            assert item["source_id"] == "stuk_fmi"

    def test_list_stations_filter_aktiv_true(self, client: TestClient):
        resp = client.get("/api/v1/stations?aktiv=true")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 3
        for item in data:
            assert item["aktiv"] is True

    def test_list_stations_filter_aktiv_false(self, client: TestClient):
        resp = client.get("/api/v1/stations?aktiv=false")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        for item in data:
            assert item["aktiv"] is False

    def test_list_stations_combined_filters(self, client: TestClient):
        resp = client.get("/api/v1/stations?source_id=bfs_odl&aktiv=true")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        for item in data:
            assert item["source_id"] == "bfs_odl"
            assert item["aktiv"] is True

    def test_station_fields(self, client: TestClient):
        resp = client.get("/api/v1/stations")
        first = resp.json()[0]
        for key in ("id", "source_id", "name", "lat", "lon", "aktiv"):
            assert key in first

    def test_pagination_limit(self, client: TestClient):
        resp = client.get("/api/v1/stations?limit=2")
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    def test_pagination_offset(self, client: TestClient):
        resp_all = client.get("/api/v1/stations").json()
        resp_off = client.get("/api/v1/stations?offset=2").json()
        assert len(resp_off) == len(resp_all) - 2

    def test_pagination_limit_and_offset(self, client: TestClient):
        resp = client.get("/api/v1/stations?limit=2&offset=1")
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    def test_get_station_found(self, client: TestClient):
        resp = client.get("/api/v1/stations/1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == 1
        assert data["name"] == "Berlin"

    def test_get_station_not_found(self, client: TestClient):
        resp = client.get("/api/v1/stations/9999")
        assert resp.status_code == 404
        assert "detail" in resp.json()


# ── /measurements ────────────────────────────────────────────────────────────

class TestMeasurements:
    def test_list_measurements_no_filter(self, client: TestClient):
        resp = client.get("/api/v1/measurements")
        assert resp.status_code == 200
        assert len(resp.json()) == 5

    def test_measurements_filter_station_id(self, client: TestClient):
        resp = client.get("/api/v1/measurements?station_id=1")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        for item in data:
            assert item["station_id"] == 1

    def test_measurements_filter_source_id(self, client: TestClient):
        resp = client.get("/api/v1/measurements?source_id=stuk_fmi")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["source_id"] == "stuk_fmi"

    def test_measurements_filter_both(self, client: TestClient):
        resp = client.get("/api/v1/measurements?station_id=1&source_id=bfs_odl")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2

    def test_measurements_pagination(self, client: TestClient):
        resp = client.get("/api/v1/measurements?limit=2&offset=1")
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    def test_measurement_fields(self, client: TestClient):
        resp = client.get("/api/v1/measurements?limit=1")
        first = resp.json()[0]
        for key in ("id", "station_id", "zeitstempel", "rohwert", "roheinheit", "source_id"):
            assert key in first


# ── /measurements/latest (Bulk-Latest) ─────────────────────────

# ── /summary ─────────────────────────────────────────────────────────────────

# ── Leerfall (leere DB) ─────────────────────────────────────────────────────

class TestEmptyRepo:
    def test_empty_sources(self):
        empty = InMemoryRepository()
        app.dependency_overrides[get_repository] = lambda: empty
        try:
            c = TestClient(app)
            resp = c.get("/api/v1/sources")
            assert resp.status_code == 200
            assert resp.json() == []
        finally:
            app.dependency_overrides.clear()

    def test_empty_stations(self):
        empty = InMemoryRepository()
        app.dependency_overrides[get_repository] = lambda: empty
        try:
            c = TestClient(app)
            resp = c.get("/api/v1/stations")
            assert resp.status_code == 200
            assert resp.json() == []
        finally:
            app.dependency_overrides.clear()


# ── Pagination-Validierung (MINOR E) ────────────────────────────────────────

class TestPaginationValidation:
    """
    limit/offset werden ueber FastAPI Query-Parameter validiert.
    Negative Werte und limit=0 erzeugen 422 Unprocessable Entity.
    """

    def test_stations_limit_negative_rejected(self, client: TestClient):
        resp = client.get("/api/v1/stations?limit=-1")
        assert resp.status_code == 422

    def test_stations_limit_zero_rejected(self, client: TestClient):
        resp = client.get("/api/v1/stations?limit=0")
        assert resp.status_code == 422

    def test_stations_offset_negative_rejected(self, client: TestClient):
        resp = client.get("/api/v1/stations?offset=-1")
        assert resp.status_code == 422

    def test_measurements_limit_negative_rejected(self, client: TestClient):
        resp = client.get("/api/v1/measurements?limit=-1")
        assert resp.status_code == 422

    def test_measurements_limit_zero_rejected(self, client: TestClient):
        resp = client.get("/api/v1/measurements?limit=0")
        assert resp.status_code == 422

    def test_measurements_offset_negative_rejected(self, client: TestClient):
        resp = client.get("/api/v1/measurements?offset=-1")
        assert resp.status_code == 422

    def test_stations_limit_too_large_rejected(self, client: TestClient):
        resp = client.get("/api/v1/stations?limit=1001")
        assert resp.status_code == 422


# ── Sortierreihenfolge (MAJOR B) ────────────────────────────────────────────

class TestSortOrder:
    """
    InMemoryRepository sortiert identisch zu DbRepository:
    - stations: nach id aufsteigend
    - measurements: nach zeitstempel absteigend
    """

    def test_stations_sorted_by_id_asc(self, client: TestClient):
        resp = client.get("/api/v1/stations")
        data = resp.json()
        ids = [item["id"] for item in data]
        assert ids == sorted(ids), "Stations muessen nach id aufsteigend sortiert sein"

    def test_measurements_sorted_by_zeitstempel_desc(self, client: TestClient):
        resp = client.get("/api/v1/measurements")
        data = resp.json()
        timestamps = [item["zeitstempel"] for item in data]
        assert timestamps == sorted(timestamps, reverse=True), (
            "Measurements muessen nach zeitstempel absteigend sortiert sein"
        )


# ── /stations/{id}/baseline, /classification, /duplicates ────────────────────

# Eigene Fixture: zwei Stationen sehr nah beieinander (Berlin-Mitte, ~13 m)
# + 10 Messungen in den letzten 20 Tagen fuer eine gueltige Basislinie.

def _iso(days_ago: int, hour: int = 10) -> str:
    """ISO-Zeitstempel `days_ago` Tage vor heute (deterministisch im 30-Tage-Fenster)."""
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).replace(
        hour=hour, minute=0, second=0, microsecond=0
    ).isoformat()


DETAIL_SOURCES = [
    SourceRead(
        id="bfs_odl", name="BfS ODL", land="DE", betreiber="BfS", typ="amtlich",
        endpoint="https://example.com/bfs", format="GeoJSON", einheit="µSv/h",
        messgroesse="Gamma-Ortsdosisleistung", intervall="1h",
        stationen_ca=1700, status="aktiv",
    ),
]

DETAIL_STATIONS = [
    # Station 1: Berlin-Mitte
    StationRead(id=1, source_id="bfs_odl", name="Berlin-Mitte", lat=52.52, lon=13.405, aktiv=True, hoehe=34.0),
    # Station 2: ~13 m entfernt (gleicher_ort + koordinaten_nah)
    StationRead(id=2, source_id="bfs_odl", name="Berlin-Naehe", lat=52.5201, lon=13.4051, aktiv=True, hoehe=35.0),
    # Station 3: weit weg (Hamburg) — kein Duplikat
    StationRead(id=3, source_id="bfs_odl", name="Hamburg", lat=53.55, lon=9.99, aktiv=True),
]

DETAIL_MEASUREMENTS = [
    # 10 Messungen fuer Station 1 in den letzten 20 Tagen (>= 7 Werte => gueltige Basislinie)
    *[
        MeasurementRead(
            id=i + 1, station_id=1, zeitstempel=_iso(20 - i),
            rohwert=0.10 + (i % 3) * 0.01, roheinheit="µSv/h",
            wert_usvh=0.10 + (i % 3) * 0.01, einheit_usvh="µSv/h",
            qualitaetsflag="raw_ok", source_id="bfs_odl",
        )
        for i in range(10)
    ],
    # 2 Messungen fuer Station 2
    MeasurementRead(
        id=101, station_id=2, zeitstempel=_iso(1),
        rohwert=0.12, roheinheit="µSv/h", wert_usvh=0.12, einheit_usvh="µSv/h",
        qualitaetsflag="raw_ok", source_id="bfs_odl",
    ),
]


@pytest.fixture
def detail_repo() -> InMemoryRepository:
    return InMemoryRepository(
        sources=DETAIL_SOURCES,
        stations=DETAIL_STATIONS,
        measurements=DETAIL_MEASUREMENTS,
    )


@pytest.fixture
def detail_client(detail_repo: InMemoryRepository) -> TestClient:
    app.dependency_overrides[get_repository] = lambda: detail_repo
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


class TestStationBaseline:
    def test_baseline_200(self, detail_client: TestClient):
        resp = detail_client.get("/api/v1/stations/1/baseline")
        assert resp.status_code == 200
        data = resp.json()
        assert data["station_id"] == 1

    def test_baseline_has_fields(self, detail_client: TestClient):
        data = detail_client.get("/api/v1/stations/1/baseline").json()
        for key in ("station_id", "median_30d", "mad_30d", "berechnet_am", "n_werte"):
            assert key in data

    def test_baseline_valid_values(self, detail_client: TestClient):
        """Station 1 hat 10 Werte im Fenster => gueltige Basislinie."""
        data = detail_client.get("/api/v1/stations/1/baseline").json()
        assert data["n_werte"] >= 7
        assert data["median_30d"] is not None
        assert data["mad_30d"] is not None

    def test_baseline_no_data(self, detail_client: TestClient):
        """Station 3 hat keine Messungen => n_werte=0, median None."""
        data = detail_client.get("/api/v1/stations/3/baseline").json()
        assert data["n_werte"] == 0
        assert data["median_30d"] is None

    def test_baseline_station_not_found(self, detail_client: TestClient):
        resp = detail_client.get("/api/v1/stations/9999/baseline")
        assert resp.status_code == 404


class TestStationClassification:
    def test_classification_200(self, detail_client: TestClient):
        resp = detail_client.get("/api/v1/stations/1/classification")
        assert resp.status_code == 200
        data = resp.json()
        assert data["station_id"] == 1

    def test_classification_fields(self, detail_client: TestClient):
        data = detail_client.get("/api/v1/stations/1/classification").json()
        for key in ("station_id", "einstufung", "median_30d", "mad_30d", "n_werte"):
            assert key in data

    def test_classification_valid_einstufung(self, detail_client: TestClient):
        """Station 1 hat gueltige Basislinie => eine der 5 Einstufungen."""
        data = detail_client.get("/api/v1/stations/1/classification").json()
        assert data["einstufung"] in {
            "normal", "leicht_erhoeht", "deutlich_erhoeht", "stark_erhoeht", "keine_aussage"
        }

    def test_classification_no_data_keine_aussage(self, detail_client: TestClient):
        """Station 3 ohne Messungen => keine_aussage."""
        data = detail_client.get("/api/v1/stations/3/classification").json()
        assert data["einstufung"] == "keine_aussage"

    def test_classification_station_not_found(self, detail_client: TestClient):
        resp = detail_client.get("/api/v1/stations/9999/classification")
        assert resp.status_code == 404


class TestStationDuplicates:
    def test_duplicates_200_list(self, detail_client: TestClient):
        resp = detail_client.get("/api/v1/stations/1/duplicates")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_duplicates_finds_near_station(self, detail_client: TestClient):
        """Station 1 + 2 sind ~13 m entfernt => Duplikat (gleicher_ort)."""
        data = detail_client.get("/api/v1/stations/1/duplicates").json()
        assert len(data) >= 1
        partner_ids = {d["station_a"] for d in data} | {d["station_b"] for d in data}
        assert 1 in partner_ids and 2 in partner_ids
        typen = {d["typ"] for d in data}
        assert "gleicher_ort" in typen

    def test_duplicates_fields(self, detail_client: TestClient):
        data = detail_client.get("/api/v1/stations/1/duplicates").json()
        if data:
            first = data[0]
            for key in ("id", "station_a", "station_b", "typ"):
                assert key in first

    def test_duplicates_far_station_empty(self, detail_client: TestClient):
        """Station 3 (Hamburg) hat keine nahen Stationen => leere Liste."""
        data = detail_client.get("/api/v1/stations/3/duplicates").json()
        assert data == []

    def test_duplicates_station_not_found(self, detail_client: TestClient):
        resp = detail_client.get("/api/v1/stations/9999/duplicates")
        assert resp.status_code == 404


def _kartenwerte(repo: InMemoryRepository, station_id: int) -> list[float]:
    """Alle Werte, die die Karte für eine Station als Anzeigewert zulässt."""
    seit = datetime(2000, 1, 1, tzinfo=timezone.utc)
    return [w for _, _, w in repo._karte_werte(seit).get(station_id, [])]


def test_zukunftsstempel_zaehlen_nicht_als_messwert():
    """Safecast liefert Zeitstempel bis 2029; die sind nie 'neuester Wert'."""
    zukunft = MeasurementRead(
        id=99, station_id=1, zeitstempel="2029-01-01T00:00:00+00:00",
        rohwert=9.9, roheinheit="µSv/h", wert_usvh=9.9, einheit_usvh="µSv/h",
        qualitaetsflag="rejected_future_ts", source_id="bfs_odl",
    )
    repo = InMemoryRepository(
        sources=SOURCES, stations=STATIONS, measurements=MEASUREMENTS + [zukunft],
    )
    assert 9.9 not in _kartenwerte(repo, 1)
    assert 99 not in [m.id for m in repo.list_measurements(station_id=1)]


def test_stale_und_rejected_sind_nie_letzter_messwert():
    """Fremdmessgroessen (stale) und rejected_outlier sind nie Anzeigewert
    (Fix 2026-12-24: vorher waren 15 Stationen mit Temperatur/PM10 als
    'neuester Messwert' eingestuft worden)."""
    stale = MeasurementRead(
        id=100, station_id=2, zeitstempel="2026-12-05T00:00:00+00:00",
        rohwert=25.5, roheinheit="celcius", wert_usvh=None,
        einheit_usvh="µSv/h", qualitaetsflag="stale", source_id="stuk_fmi",
    )
    outlier = MeasurementRead(
        id=101, station_id=1, zeitstempel="2026-12-05T00:00:00+00:00",
        rohwert=999.0, roheinheit="µSv/h", wert_usvh=999.0,
        einheit_usvh="µSv/h", qualitaetsflag="rejected_outlier",
        source_id="bfs_odl",
    )
    repo = InMemoryRepository(
        sources=SOURCES, stations=STATIONS,
        measurements=MEASUREMENTS + [stale, outlier],
    )
    assert 25.5 not in _kartenwerte(repo, 2)
    assert 999.0 not in _kartenwerte(repo, 1)
    # Rohdaten-Ansicht zeigt beide (nur rejected_future_ts ist dort gefiltert).
    alle_ids = [m.id for m in repo.list_measurements()]
    assert 100 in alle_ids
    assert 101 in alle_ids
