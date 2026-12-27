"""
Tests for the classification (app/ingest/classification.py).

Tests the 5 classifications (normal/leicht_erhoeht/deutlich_erhoeht/
stark_erhoeht/keine_aussage), edge cases (MAD=0, n_werte<7, CPM vs µSv/h).
"""

from datetime import datetime, timezone

from app.ingest.classification import classify, classify_value
from app.schemas.baseline import BaselineCreate
from app.schemas.measurement import MeasurementCreate

NOW = datetime(2026, 12, 5, 12, 0, 0, tzinfo=timezone.utc)

# Test baseline: median=0.1, mad=0.02 (typical background radiation)
# Thresholds: 3×MAD=0.06, 5×MAD=0.10, 10×MAD=0.20
# normal:       <= 0.16 (0.1 + 3×0.02)
# leicht:       <= 0.20 (0.1 + 5×0.02)
# deutlich:     <= 0.30 (0.1 + 10×0.02)
# stark:        >  0.30


def _bl(median=0.1, mad=0.02, n=30, station_id=1):
    return BaselineCreate(
        station_id=station_id,
        median_30d=median,
        mad_30d=mad,
        berechnet_am=NOW,
        n_werte=n,
    )


def _meas(wert_usvh=0.1, rohwert=None, flag="raw_ok", source_id="bfs_odl", station_id=1):
    if rohwert is None:
        rohwert = wert_usvh if wert_usvh is not None else 0.0
    return MeasurementCreate(
        station_id=station_id,
        zeitstempel="2026-12-05T00:00:00Z",
        rohwert=rohwert,
        roheinheit="µSv/h",
        wert_usvh=wert_usvh,
        qualitaetsflag=flag,
        source_id=source_id,
    )


# --- 5 classifications ---


def test_classify_normal():
    """Value within ±3×MAD → normal."""
    m = _meas(0.12)  # 0.1 + 0.02 = 1×MAD → normal
    result = classify(m, _bl())
    assert result.einstufung == "normal"


def test_classify_normal_below_median():
    """Value below median → normal."""
    m = _meas(0.05)
    result = classify(m, _bl())
    assert result.einstufung == "normal"


def test_classify_leicht_erhoeht():
    """Value > 3×MAD but <= 5×MAD → leicht_erhoeht."""
    m = _meas(0.18)  # 0.1 + 0.08 → between 3×(0.06) and 5×(0.10)
    result = classify(m, _bl())
    assert result.einstufung == "leicht_erhoeht"


def test_classify_deutlich_erhoeht():
    """Value > 5×MAD but <= 10×MAD → deutlich_erhoeht."""
    m = _meas(0.25)  # 0.1 + 0.15 → between 5×(0.10) and 10×(0.20)
    result = classify(m, _bl())
    assert result.einstufung == "deutlich_erhoeht"


def test_classify_stark_erhoeht():
    """Value > 10×MAD → stark_erhoeht."""
    m = _meas(0.50)  # 0.1 + 0.40 → > 10×MAD (0.20)
    result = classify(m, _bl())
    assert result.einstufung == "stark_erhoeht"


# --- Edge cases ---


def test_classify_keine_aussage_no_median():
    """No baseline (median=None) → keine_aussage."""
    m = _meas(0.1)
    result = classify(m, _bl(median=None, mad=0.02, n=30))
    assert result.einstufung == "keine_aussage"


def test_classify_keine_aussage_no_mad():
    """No MAD → keine_aussage."""
    m = _meas(0.1)
    result = classify(m, _bl(median=0.1, mad=None, n=30))
    assert result.einstufung == "keine_aussage"


def test_classify_keine_aussage_too_few():
    """n_werte < 7 → keine_aussage."""
    m = _meas(0.1)
    result = classify(m, _bl(n=5))
    assert result.einstufung == "keine_aussage"


def test_classify_mad_zero_normal():
    """MAD=0, value==median → normal."""
    m = _meas(0.1)
    result = classify(m, _bl(median=0.1, mad=0.0, n=30))
    assert result.einstufung == "normal"


def test_classify_mad_zero_above_median():
    """MAD=0 with median>0: minimum spread applies, small deviation is normal."""
    m = _meas(0.11)
    result = classify(m, _bl(median=0.1, mad=0.0, n=30))
    assert result.einstufung == "normal"
    assert result.mad_30d == 0.0  # the real spread is reported


def test_classify_ruhige_station_keine_scheinerhoehung():
    """BfS Schkeuditz 2026-12-24: +28 % at MAD 0.003 is not anomalous."""
    result = classify(_meas(0.14), _bl(median=0.109, mad=0.003, n=394))
    assert result.einstufung == "normal"


def test_classify_verdopplung_bleibt_stark():
    result = classify(_meas(0.23), _bl(median=0.109, mad=0.003, n=394))
    assert result.einstufung == "stark_erhoeht"


def test_classify_median_null():
    result = classify(_meas(0.01), _bl(median=0.0, mad=0.0, n=30))
    assert result.einstufung == "stark_erhoeht"


def test_classify_mad_zero_below_median():
    """MAD=0, value<median → normal."""
    m = _meas(0.09)
    result = classify(m, _bl(median=0.1, mad=0.0, n=30))
    assert result.einstufung == "normal"


# --- CPM ---


def test_classify_cpm_uses_rohwert():
    """CPM measurement (wert_usvh=None) uses rohwert as the reference value."""
    # CPM baseline: median=50, mad=5
    bl = _bl(median=50.0, mad=5.0, n=30)
    m = MeasurementCreate(
        station_id=1,
        zeitstempel="2026-12-05T00:00:00Z",
        rohwert=60.0,
        roheinheit="cpm",
        wert_usvh=None,
        qualitaetsflag="cpm_relative",
        source_id="safecast",
    )
    result = classify(m, bl)
    # 60 = 50 + 10 → exactly 2×MAD → normal
    assert result.einstufung == "normal"


def test_classify_cpm_stark_erhoeht():
    """CPM measurement strongly elevated."""
    bl = _bl(median=50.0, mad=5.0, n=30)
    m = MeasurementCreate(
        station_id=1,
        zeitstempel="2026-12-05T00:00:00Z",
        rohwert=120.0,
        roheinheit="cpm",
        wert_usvh=None,
        qualitaetsflag="cpm_relative",
        source_id="safecast",
    )
    # 120 = 50 + 70 → 70/5 = 14×MAD → stark_erhoeht
    result = classify(m, bl)
    assert result.einstufung == "stark_erhoeht"


# --- classify_value helper function ---


def test_classify_value_normal():
    result = classify_value(0.12, 0.1, 0.02, 30)
    assert result.einstufung == "normal"


def test_classify_value_stark_erhoeht():
    result = classify_value(0.50, 0.1, 0.02, 30)
    assert result.einstufung == "stark_erhoeht"


def test_classify_value_keine_aussage():
    result = classify_value(0.1, None, 0.02, 30)
    assert result.einstufung == "keine_aussage"


def test_classify_value_none_wert():
    """wert=None (CPM without rohwert) → no statement possible? No, rohwert=0.0."""
    result = classify_value(None, 0.1, 0.02, 30)
    # wert=None → rohwert=0.0 → 0.0 < median → normal
    assert result.einstufung == "normal"


# --- Boundary values (exactly at the threshold) ---


def test_classify_exact_3x_mad_is_normal():
    """Value exactly median+3×MAD → still normal (<=)."""
    m = _meas(0.16)  # 0.1 + 3×0.02 = 0.16
    result = classify(m, _bl())
    assert result.einstufung == "normal"


def test_classify_exact_5x_mad_is_leicht():
    """Value exactly median+5×MAD → still leicht_erhoeht (<=)."""
    m = _meas(0.20)  # 0.1 + 5×0.02 = 0.20
    result = classify(m, _bl())
    assert result.einstufung == "leicht_erhoeht"


def test_classify_exact_10x_mad_is_deutlich():
    """Value exactly median+10×MAD → still deutlich_erhoeht (<=)."""
    m = _meas(0.30)  # 0.1 + 10×0.02 = 0.30
    result = classify(m, _bl())
    assert result.einstufung == "deutlich_erhoeht"


def test_classify_above_10x_mad_is_stark():
    """Value just above median+10×MAD → stark_erhoeht."""
    m = _meas(0.31)
    result = classify(m, _bl())
    assert result.einstufung == "stark_erhoeht"
