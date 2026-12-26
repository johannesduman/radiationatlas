"""
Tests fuer das Plausibilitaetsmodul (app/ingest/plausibility.py) und
die erweiterte validate()-Methode in BaseAdapter.
"""

from app.adapters.bfs import BfsAdapter
from app.ingest.plausibility import (
    ABSOLUTE_OUTLIER_THRESHOLD_USVH,
    is_absolute_outlier,
    is_outlier_vs_baseline,
    is_zero_coord,
)
from app.schemas.measurement import MeasurementCreate


# --- is_absolute_outlier ---


def test_is_absolute_outlier_above_threshold():
    """Wert > 50 µSv/h ist ein Ausreißer."""
    assert is_absolute_outlier(60.0) is True


def test_is_absolute_outlier_at_threshold():
    """Wert genau 50 ist KEIN Ausreißer (strikt größer)."""
    assert is_absolute_outlier(50.0) is False


def test_is_absolute_outlier_normal_value():
    """Normaler Hintergrundwert (0.1 µSv/h) ist kein Ausreißer."""
    assert is_absolute_outlier(0.1) is False


def test_is_absolute_outlier_none_value():
    """CPM-Werte (wert_usvh=None) werden nicht als Ausreißer markiert."""
    assert is_absolute_outlier(None) is False


def test_threshold_value():
    """Schwellwert ist 50 µSv/h (gesenkt 2026-12-24, vorher 1000)."""
    assert ABSOLUTE_OUTLIER_THRESHOLD_USVH == 50.0


# --- is_zero_coord ---


def test_is_zero_coord_exact_zero():
    """(0, 0) ist Null Island."""
    assert is_zero_coord(0.0, 0.0) is True


def test_is_zero_coord_lat_only():
    """Nur lat=0 ist NICHT Null Island (legitim am Äquator)."""
    assert is_zero_coord(0.0, 10.0) is False


def test_is_zero_coord_lon_only():
    """Nur lon=0 ist NICHT Null Island (legitim am Nullmeridian)."""
    assert is_zero_coord(50.0, 0.0) is False


def test_is_zero_coord_normal():
    """Normale Koordinaten sind nicht Null Island."""
    assert is_zero_coord(50.0, 10.0) is False


def test_is_zero_coord_none():
    """None-Koordinaten sind nicht Null Island."""
    assert is_zero_coord(None, None) is False


# --- is_outlier_vs_baseline ---


def test_outlier_vs_baseline_above():
    """Wert > median + 100×MAD ist Ausreißer."""
    # median=0.1, mad=0.02, 100×MAD=2.0, Schwellwert=2.1
    assert is_outlier_vs_baseline(3.0, 0.1, 0.02) is True


def test_outlier_vs_baseline_below():
    """Wert <= median + 100×MAD ist kein Ausreißer."""
    assert is_outlier_vs_baseline(1.0, 0.1, 0.02) is False


def test_outlier_vs_baseline_no_baseline():
    """Ohne Basislinie (None) kein Ausreißer."""
    assert is_outlier_vs_baseline(3.0, None, 0.02) is False
    assert is_outlier_vs_baseline(3.0, 0.1, None) is False


def test_outlier_vs_baseline_mad_zero():
    """MAD=0 (keine Streuung) → kein Ausreißer (Vermeidung Division/Überlauf)."""
    assert is_outlier_vs_baseline(3.0, 0.1, 0.0) is False


def test_outlier_vs_baseline_cpm_none():
    """wert=None (CPM) → kein Ausreißer."""
    assert is_outlier_vs_baseline(None, 0.1, 0.02) is False


# --- validate() Ausreißer-Integration (BfS als Test-Adapter) ---


def _make_measurement(wert_usvh) -> MeasurementCreate:
    """Hilfsfunktion: MeasurementCreate mit gegebenem wert_usvh."""
    if wert_usvh is None:
        return MeasurementCreate(
            zeitstempel="2026-12-05T00:00:00Z",
            rohwert=46.0,
            roheinheit="cpm",
            qualitaetsflag="cpm_relative",
            source_id="safecast",
        )
    return MeasurementCreate(
        zeitstempel="2026-12-05T00:00:00Z",
        rohwert=wert_usvh,
        roheinheit="µSv/h",
        wert_usvh=wert_usvh,
        qualitaetsflag="raw_ok",
        source_id="bfs_odl",
    )


def test_validate_outlier_above_threshold():
    """validate() setzt rejected_outlier bei wert_usvh > 50."""
    adapter = BfsAdapter()
    m = _make_measurement(2000.0)
    result = adapter.validate(m)
    assert result.qualitaetsflag == "rejected_outlier"


def test_validate_outlier_sentinel_999():
    """Safecast-artiger Sentinel 9,99 µSv/h bleibt unter der Schwelle raw_ok
    (die Schwelle fängt Geraetefehler > 50 ab; 9,99 ist untypisch hoch, aber
    physikalisch nicht ausgeschlossen — entspricht der Entscheidung 2026-12-24:
    unterhalb 50 keine Ablehnung, Klassifizierung uebernimmt die MAD-Logik)."""
    adapter = BfsAdapter()
    m = _make_measurement(9.99)
    result = adapter.validate(m)
    assert result.qualitaetsflag == "raw_ok"


def test_validate_outlier_normal_value():
    """validate() belässt normalen Wert auf raw_ok."""
    adapter = BfsAdapter()
    m = _make_measurement(0.15)
    result = adapter.validate(m)
    assert result.qualitaetsflag == "raw_ok"


def test_validate_cpm_not_checked_for_outlier():
    """validate() prüft CPM-Werte (wert_usvh=None) nicht auf Ausreißer."""
    adapter = BfsAdapter()
    m = _make_measurement(None)
    result = adapter.validate(m)
    # cpm_relative bleibt, wird nicht zu rejected_outlier
    assert result.qualitaetsflag == "cpm_relative"


def test_validate_outlier_at_threshold():
    """Wert genau 50 wird NICHT als Ausreißer markiert (strikt größer)."""
    adapter = BfsAdapter()
    m = _make_measurement(50.0)
    result = adapter.validate(m)
    assert result.qualitaetsflag == "raw_ok"
