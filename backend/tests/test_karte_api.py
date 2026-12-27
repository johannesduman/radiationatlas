"""Tests for /map/stations and /map/history (InMemoryRepository)."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.api.v1.deps import InMemoryRepository, get_repository
from app.main import app
from app.schemas.karte import KARTE_FELDER
from app.schemas.measurement import MeasurementRead
from app.schemas.station import StationRead

JETZT = datetime.now(timezone.utc)


def _m(id_, sid, vor: timedelta, wert, einheit="µSv/h", flag="raw_ok"):
    cpm = flag == "cpm_relative"
    return MeasurementRead(
        id=id_, station_id=sid, zeitstempel=(JETZT - vor).isoformat(), rohwert=wert,
        roheinheit=einheit, wert_usvh=None if cpm or flag == "stale" else wert,
        qualitaetsflag=flag, source_id="q",
    )


STATIONEN = [
    StationRead(id=i, source_id="q", name=f"S{i}", lat=50.0 + i, lon=8.0, aktiv=True,
                bestaetigt=i != 3)
    for i in range(1, 6)
]
H = timedelta(hours=1)
MESSUNGEN = (
    # 1: eight values of 0.10, the last 0.25 → strongly elevated
    [_m(i, 1, (10 - i) * H, 0.10) for i in range(1, 9)] + [_m(9, 1, H / 2, 0.25)]
    # 2: most recent row is a temperature, preceded by a real value
    + [_m(20, 2, 2 * H, 0.08), _m(21, 2, H, 25.5, "celcius", "stale")]
    # 3: first µSv/h, then CPM → median from CPM only
    + [_m(30, 3, 3 * H, 0.1), _m(31, 3, 2 * H, 30, "cpm", "cpm_relative"),
       _m(32, 3, H, 34, "cpm", "cpm_relative")]
    # 4: only one value, outside the window; 5: no values
    + [_m(40, 4, timedelta(days=31), 0.1)]
)


@pytest.fixture
def client():
    repo = InMemoryRepository(stations=STATIONEN, measurements=MESSUNGEN)
    app.dependency_overrides[get_repository] = lambda: repo
    yield TestClient(app)
    app.dependency_overrides.clear()


def _zeilen(client):
    daten = client.get("/api/v1/map/stations").json()
    assert daten["felder"] == KARTE_FELDER
    return {z[0]: dict(zip(daten["felder"], z)) for z in daten["stationen"]}


def test_nur_stationen_mit_aktuellem_strahlungswert(client):
    assert set(_zeilen(client)) == {1, 2, 3}


def test_einstufung_und_median(client):
    s = _zeilen(client)[1]
    assert (s["wert"], s["median_30d"], s["n_werte"]) == (0.25, 0.10, 9)
    assert s["einstufung"] == "stark_erhoeht"


def test_temperatur_wird_nie_als_strahlung_gezeigt(client):
    s = _zeilen(client)[2]
    assert s["wert"] == 0.08
    assert s["einstufung"] == "keine_aussage"


def test_cpm_wird_nicht_mit_usvh_gemischt(client):
    s = _zeilen(client)[3]
    assert (s["wert"], s["cpm"], s["bestaetigt"]) == (34, 1, 0)
    assert (s["median_30d"], s["n_werte"]) == (32, 2)


def test_verlauf_mit_luecken(client):
    daten = client.get("/api/v1/map/history").json()
    assert daten["tage"] == 30
    assert set(daten["werte"]) == {"1", "2", "3"}
    reihe = daten["werte"]["1"]
    assert len(reihe) == 30
    assert reihe[0] is None and any(w is not None for w in reihe[-2:])


def test_verlauf_einer_station(client):
    daten = client.get("/api/v1/map/history", params={"station_id": 3}).json()
    assert set(daten["werte"]) == {"3"}
    assert client.get("/api/v1/map/history", params={"station_id": 99}).json()["werte"] == {}


def test_cache_header(client):
    for pfad in ("stations", "history"):
        assert "max-age=300" in client.get(f"/api/v1/map/{pfad}").headers["cache-control"]


# ── Status: current, outdated, under review ──────────────────────────────────

def _status(messungen, source_id="q"):
    """Map row of station 1 with exactly these measurements, otherwise None."""
    st = StationRead(id=1, source_id=source_id, name="S1", lat=50.0, lon=8.0, aktiv=True)
    repo = InMemoryRepository(stations=[st], measurements=messungen)
    app.dependency_overrides[get_repository] = lambda: repo
    try:
        return _zeilen(TestClient(app)).get(1)
    finally:
        app.dependency_overrides.clear()


NORMAL = [_m(i, 1, (10 - i) * H, 0.10) for i in range(1, 9)]


def test_extremwert_zeigt_wert_mit_warnstatus_ohne_basislinie():
    s = _status(NORMAL + [_m(9, 1, H, 60, flag="rejected_outlier")])
    assert (s["status"], s["wert"], s["einstufung"]) == (2, 60, "keine_aussage")
    assert (s["median_30d"], s["n_werte"]) == (0.10, 8)
    assert s["zeit"] == int((JETZT - H).timestamp())


def test_station_nur_mit_extremwert_erscheint():
    s = _status([_m(9, 1, H, 60, flag="rejected_outlier")])
    assert (s["status"], s["wert"], s["median_30d"], s["n_werte"]) == (2, 60, None, 0)


def test_neuer_gueltiger_wert_beendet_die_pruefung():
    s = _status(NORMAL + [_m(9, 1, 5 * H, 60, flag="rejected_outlier")])
    assert (s["status"], s["wert"]) == (0, 0.10)


def test_alter_extremwert_zaehlt_nicht():
    assert _status([_m(9, 1, timedelta(days=31), 60, flag="rejected_outlier")]) is None


@pytest.mark.parametrize(
    "quelle, stunden, status",
    [("q", 5, 0), ("q", 7, 1), ("epa_radnet", 17, 0), ("epa_radnet", 19, 1)],
)
def test_frist_je_quelle(quelle, stunden, status):
    # Eight values of 0.10 and a last one of 0.25: if current, it would be strongly elevated.
    werte = [_m(i, 1, (stunden + 10 - i) * H, 0.10) for i in range(1, 9)]
    s = _status(werte + [_m(9, 1, stunden * H, 0.25)], quelle)
    assert (s["status"], s["wert"]) == (status, 0.25)
    assert s["einstufung"] == ("keine_aussage" if status else "stark_erhoeht")


def test_eine_station(client):
    daten = client.get("/api/v1/map/stations", params={"station_id": 2}).json()
    assert [z[0] for z in daten["stationen"]] == [2]


def test_frist_reicht_fuer_drei_abrufe():
    from app.adapters.epa_radnet import EpaRadNetAdapter
    from app.ingest.aktualitaet import frist

    assert frist("epa_radnet").total_seconds() >= 3 * EpaRadNetAdapter.intervall_sec
    assert frist("bfs_odl").total_seconds() >= 3 * 3600


def test_safecast_position_nur_auf_zwei_stellen():
    for quelle, erwartet in (("safecast", (50.12, 8.99)), ("bfs_odl", (50.1234, 8.9877))):
        st = StationRead(id=1, source_id=quelle, name="S1", lat=50.12344, lon=8.98766, aktiv=True)
        repo = InMemoryRepository(stations=[st], measurements=NORMAL)
        app.dependency_overrides[get_repository] = lambda: repo
        try:
            c = TestClient(app)
            zeile = _zeilen(c)[1]
            einzeln = c.get("/api/v1/stations/1").json()
            liste = c.get("/api/v1/stations").json()[0]
        finally:
            app.dependency_overrides.clear()
        for s in (zeile, einzeln, liste):
            assert (s["lat"], s["lon"]) == erwartet


def test_quellenregister_ohne_mailadressen():
    from app.ingest.seeder import DEFAULT_YAML_PATH
    from app.schemas.source import SourceRead

    assert "@" not in DEFAULT_YAML_PATH.read_text(encoding="utf-8")
    assert "anfrage" not in SourceRead.model_fields
