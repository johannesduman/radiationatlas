"""
Tests fuer den EPA-RadNet-Adapter. Gegen die erfundene Fixture
fixtures/epa_birmingham.csv und das Register sources/epa_stations.csv.
Kein Netzwerk.
"""

from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.adapters.epa_radnet import EpaRadNetAdapter, lade_register

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "epa_birmingham.csv"
NAME = "AL: BIRMINGHAM"


@pytest.fixture
def adapter() -> EpaRadNetAdapter:
    return EpaRadNetAdapter(pause_sec=0)


@pytest.fixture
def rows(adapter):
    return adapter.parse(FIXTURE.read_text(encoding="utf-8"))


def test_register_hat_alle_stationen_mit_us_koordinaten(adapter):
    register = lade_register()
    assert len(register) == 140
    assert len({z["location_name"] for z in register}) == 140
    for s in adapter.extract_stations(register):
        assert 17 < s.lat < 72 and -171 < s.lon < -64, s.name


def test_dosis_und_cpm_getrennt(adapter, rows):
    dosis, cpm = adapter.zeilen_auswerten(rows, 1, NAME)
    erste = dosis[0]
    assert erste.wert_usvh == pytest.approx(0.061)
    assert erste.roheinheit == "nSv/h"
    assert erste.zeitstempel == "2026-01-01T00:55:00Z"
    assert erste.station_id == 1
    assert all(m.roheinheit == "nSv/h" for m in dosis)
    assert (cpm[0]["r02"], cpm[0]["r09"]) == (1901.0, 33.0)


def test_ein_wert_je_zeitpunkt(adapter, rows):
    dosis, cpm = adapter.zeilen_auswerten(rows + rows, 1, NAME)
    assert len(dosis) == len({m.zeitstempel for m in dosis})
    assert len(cpm) == len({z["zeitstempel"] for z in cpm})


def test_zeitfenster(adapter, rows):
    seit = datetime(2026, 6, 1, tzinfo=timezone.utc)
    dosis, cpm = adapter.zeilen_auswerten(rows, 1, NAME, seit)
    assert dosis and min(m.zeitstempel for m in dosis) >= "2026-06-01"
    assert min(z["zeitstempel"] for z in cpm) >= seit


def test_leere_dosis_wird_nicht_als_null_gespeichert(adapter):
    zeile = {
        "LOCATION_NAME": NAME,
        "SAMPLE COLLECTION TIME": "01/01/2026 00:55:00",
        "DOSE EQUIVALENT RATE (nSv/h)": "",
        "GAMMA COUNT RATE R02 (CPM)": "1907.00",
    }
    dosis, cpm = adapter.zeilen_auswerten([zeile], 1, NAME)
    assert dosis == []
    assert cpm[0]["r02"] == 1907.0 and cpm[0]["r03"] is None


def test_parse_time():
    assert EpaRadNetAdapter._parse_time("01/01/2026 00:55:00") == "2026-01-01T00:55:00Z"
    assert EpaRadNetAdapter._parse_time("") == ""
    assert EpaRadNetAdapter._parse_time("unsinn") == "unsinn"


def test_nullwert_ist_ungueltig():
    """0 nSv/h bleibt gespeichert, ist aber kein Anzeigewert."""
    m = EpaRadNetAdapter().normalize({
        "LOCATION_NAME": "AL: BIRMINGHAM",
        "SAMPLE COLLECTION TIME": "01/02/2025 03:00:00",
        "DOSE EQUIVALENT RATE (nSv/h)": "0",
    })
    assert m.rohwert == 0
    assert m.qualitaetsflag == "stale"


def test_abruf_behaelt_nur_das_zeitfenster(adapter):
    """Ganze Jahresdateien aller Stationen im Speicher legten den Server lahm."""
    ab = datetime(2026, 6, 1, tzinfo=timezone.utc)
    raw = FIXTURE.read_text(encoding="utf-8")
    alle, fenster = adapter.parse(raw), adapter._im_fenster(raw, ab)
    assert 0 < len(fenster) < len(alle)
    # Gleiches Ergebnis wie beim spaeten Filtern.
    assert adapter.zeilen_auswerten(fenster, 1, NAME, ab) == adapter.zeilen_auswerten(alle, 1, NAME, ab)
