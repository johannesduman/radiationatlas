"""
PostGIS-Integrationstest für DbRepository.

Diese Tests laufen NUR, wenn eine Test-PostGIS-DB erreichbar ist:
    RADAR_DB_DSN_TEST=postgresql+psycopg://user:pw@localhost:5432/ra_test

Ohne die Env-Variable werden sie übersprungen (Skip, kein Fehler). So bleiben
die 368 Unit-Tests (InMemoryRepository) die Default-Suite; dieser Test läuft
lokal (docker compose db) oder in CI mit einem PostGIS-Service-Container.

Warum dieser Test existiert: die InMemoryRepository-Tests faken die SQL-Abfrage
und sehen Fehler darin nicht. Dieser Test führt die echte DbRepository-SQL gegen
PostGIS aus.

Abgedeckte DbRepository-Methoden (nur hier, da SQL/PostGIS-spezifisch):
  - get_classification (Stationen ohne Messungen → keine_aussage)
  - karte_stationen / karte_verlauf (Kartendatensatz, gleiche Regeln wie InMemory)
"""

import os
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

# Ganzes Modul überspringen, wenn keine Test-DB konfiguriert ist.
_TEST_DSN = os.environ.get("RADAR_DB_DSN_TEST", "")
pytestmark = pytest.mark.skipif(
    not _TEST_DSN,
    reason="RADAR_DB_DSN_TEST nicht gesetzt — PostGIS-Integrationstest übersprungen "
    "(Default: Unit-Tests gegen InMemoryRepository). Zum Ausfuehren setzen: "
    "RADAR_DB_DSN_TEST=postgresql+psycopg://ra:PW@db:5432/radiationatlas_test",
)

from geoalchemy2 import WKTElement  # noqa: E402

from app.models import (  # noqa: E402
    Source,
    Station,
    Measurement,
    StationBaseline,
    DuplicateLink,
    IngestRun,
)
from app.models.source import Base  # noqa: E402
from app.api.v1.deps import DbRepository  # noqa: E402


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def engine():
    """Engine + Schema (create_all) für die Test-DB. Drop am Modul-Ende."""
    eng = create_engine(_TEST_DSN, pool_pre_ping=True)
    # PostGIS muss aktiv sein, bevor Tabellen mit geography-Spalten angelegt werden.
    with eng.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        conn.commit()
    # Tabellen aus ORM-Modellen anlegen (DRY — gleiche Definitionen wie Prod).
    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)
    eng.dispose()


@pytest.fixture()
def db(engine):
    """Frische Session mit rollback → jede Testfunktion sieht eine leere DB.

    Äußere Transaktion + Savepoint-Modus: die Session arbeitet in Savepoints
    innerhalb der äußeren Tx, sodass SET LOCAL gilt und ein Rollback am Ende
    alle Einfügungen verwirft, ohne die Verbindung zu schließen.
    """
    conn = engine.connect()
    trans = conn.begin()
    session = Session(bind=conn, join_transaction_mode="create_savepoint")
    yield session
    session.close()
    trans.rollback()
    conn.close()


# ── Seeder ────────────────────────────────────────────────────────────────────

NOW = datetime.now(timezone.utc)


def _seed(db: Session):
    """
    Drei Stationen in zwei Quellen:

      Station 1 (bfs, Berlin): 10 Messungen à 0,10 µSv/h → normal
          (median=0,10, MAD=0, latest=0,10 → wert<=median → normal)
      Station 2 (bfs, ohne Koordinate für Cluster irrelevant): 0 Messungen
          → keine_aussage
      Station 3 (stuk, Helsinki): 9×0,10 + 1×0,50 (latest) → stark_erhoeht
          (median=0,10, MAD=0, latest 0,50 > median → stark_erhoeht)

    Koordinaten so gewählt, dass Station 1 in DE-BBOX (5,47,15,55),
    Station 3 außerhalb liegt.
    """
    db.add(Source(id="bfs", name="BfS", land="DE", typ="odl", status="aktiv",
                  einheit="µSv/h", quellentyp="amtlich"))
    db.add(Source(id="stuk", name="STUK", land="FI", typ="odl", status="aktiv",
                  einheit="µSv/h", quellentyp="amtlich"))
    db.flush()  # Sources zuerst persistieren (Stations FK→sources).

    s1 = Station(id=1, source_id="bfs", name="Himmelpforten", lat=52.0, lon=12.0,
                 geo=WKTElement("POINT(12.0 52.0)", srid=4326))
    s2 = Station(id=2, source_id="bfs", name="Berlin-Mitte", lat=52.5, lon=13.4,
                 geo=WKTElement("POINT(13.4 52.5)", srid=4326))
    s3 = Station(id=3, source_id="stuk", name="Helsinki", lat=60.0, lon=25.0,
                 geo=WKTElement("POINT(25.0 60.0)", srid=4326))
    db.add_all([s1, s2, s3])
    db.flush()  # Stations persistieren, bevor Measurements sie referenzieren.

    # Station 1: 10 identische Messungen (jeweils neuester Stand).
    for i in range(10):
        db.add(Measurement(
            station_id=1, zeitstempel=NOW - timedelta(hours=10 - i),
            rohwert=0.10, roheinheit="µSv/h", wert_usvh=0.10,
            qualitaetsflag="raw_ok", source_id="bfs",
        ))
    # Station 3: 9×0,10 (älter) + 1×0,50 (latest, neuester Zeitstempel).
    for i in range(9):
        db.add(Measurement(
            station_id=3, zeitstempel=NOW - timedelta(hours=20 - i),
            rohwert=0.10, roheinheit="µSv/h", wert_usvh=0.10,
            qualitaetsflag="raw_ok", source_id="stuk",
        ))
    db.add(Measurement(
        station_id=3, zeitstempel=NOW - timedelta(hours=1),
        rohwert=0.50, roheinheit="µSv/h", wert_usvh=0.50,
        qualitaetsflag="raw_ok", source_id="stuk",
    ))
    db.flush()


# ── Kartendatensatz ──────────────────────────────────────────────────────────

@pytest.fixture()
def karte(db):
    """_seed + Temperatur-Zeile, CPM/µSv-Wechsel und Zukunftswert."""
    _seed(db)
    zusatz = [
        # Station 2: echter Wert, danach Temperatur (stale) und Zukunftsstempel.
        dict(station_id=2, zeitstempel=NOW - timedelta(hours=2), rohwert=0.08,
             roheinheit="µSv/h", wert_usvh=0.08, qualitaetsflag="raw_ok"),
        dict(station_id=2, zeitstempel=NOW - timedelta(hours=1), rohwert=25.5,
             roheinheit="celcius", qualitaetsflag="stale"),
        dict(station_id=2, zeitstempel=NOW + timedelta(days=300), rohwert=9.99,
             roheinheit="µSv/h", wert_usvh=9.99, qualitaetsflag="rejected_future_ts"),
        # Station 1: juengster Wert in CPM → Vergleich nur mit CPM.
        dict(station_id=1, zeitstempel=NOW - timedelta(minutes=5), rohwert=30,
             roheinheit="cpm", qualitaetsflag="cpm_relative"),
    ]
    for z in zusatz:
        db.add(Measurement(source_id="bfs", **z))
    db.flush()
    DbRepository.karte_cache_leeren()
    yield DbRepository(db)
    DbRepository.karte_cache_leeren()


def test_karte_stationen_sql(karte):
    daten = karte.karte_stationen()
    s = {z[0]: dict(zip(daten.felder, z)) for z in daten.stationen}
    assert set(s) == {1, 2, 3}
    assert (s[1]["wert"], s[1]["cpm"], s[1]["n_werte"]) == (30, 1, 1)
    assert (s[2]["wert"], s[2]["einstufung"]) == (0.08, "keine_aussage")
    assert (s[3]["wert"], s[3]["median_30d"]) == (0.5, 0.1)
    assert s[3]["einstufung"] == "stark_erhoeht"


def test_karte_verlauf_sql(karte):
    alle = karte.karte_verlauf()
    assert set(alle.werte) == {1, 2, 3}
    assert all(len(r) == alle.tage == 30 for r in alle.werte.values())
    assert [w for w in alle.werte[1] if w is not None] == [30]
    assert set(karte.karte_verlauf(station_id=3).werte) == {3}


def test_karte_stationen_wird_gecacht(karte):
    assert karte.karte_stationen() is karte.karte_stationen()


def test_karte_status_sql(karte):
    """Extremwert verdraengt den alten Wert; alte Werte gelten als veraltet."""
    karte.db.add(Measurement(
        source_id="stuk", station_id=3, zeitstempel=NOW, rohwert=60, roheinheit="µSv/h",
        wert_usvh=60, qualitaetsflag="rejected_outlier",
    ))
    karte.db.query(Measurement).filter(Measurement.station_id == 2).filter(
        Measurement.qualitaetsflag == "raw_ok"
    ).update({"zeitstempel": NOW - timedelta(hours=7)}, synchronize_session=False)
    karte.db.flush()
    DbRepository.karte_cache_leeren()
    daten = karte.karte_stationen()
    s = {z[0]: dict(zip(daten.felder, z)) for z in daten.stationen}
    assert (s[1]["status"], s[1]["wert"]) == (0, 30)
    assert (s[2]["status"], s[2]["wert"], s[2]["einstufung"]) == (1, 0.08, "keine_aussage")
    assert (s[3]["status"], s[3]["wert"], s[3]["median_30d"]) == (2, 60, 0.1)


def test_get_classification_db(db):
    """Station 1 (10×0,10) normal, 2 ohne Messung, 3 (0,50 über Median 0,10) stark."""
    _seed(db)
    repo = DbRepository(db)
    ergebnis = {sid: repo.get_classification(sid) for sid in (1, 2, 3)}
    assert ergebnis[1].einstufung == "normal" and ergebnis[1].n_werte == 10
    assert ergebnis[2].einstufung == "keine_aussage" and ergebnis[2].n_werte == 0
    assert ergebnis[3].einstufung == "stark_erhoeht"
