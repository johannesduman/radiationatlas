"""
Tests fuer die Basislinien-Berechnung (app/ingest/baseline.py).

Testet Median/MAD-Berechnung, Filter nach qualitaetsflag, Zeitfenster,
CPM vs. µSv/h, und die < 7-Werte-Regel.
"""

from datetime import datetime, timedelta, timezone

from app.ingest.baseline import (
    BASELINE_WINDOW_DAYS,
    MIN_WERTE_FOR_BASELINE,
    calculate_baseline,
    calculate_mad,
    calculate_median,
)
from app.schemas.measurement import MeasurementCreate


NOW = datetime(2026, 12, 5, 12, 0, 0, tzinfo=timezone.utc)


def _make_meas(
    wert_usvh,
    flag="raw_ok",
    rohwert=None,
    roheinheit="µSv/h",
    source_id="bfs_odl",
    days_ago=0,
):
    """Hilfsfunktion: MeasurementCreate erzeugen."""
    ts = NOW - timedelta(days=days_ago)
    if rohwert is None:
        rohwert = wert_usvh if wert_usvh is not None else 0.0
    return MeasurementCreate(
        zeitstempel=ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
        rohwert=rohwert,
        roheinheit=roheinheit,
        wert_usvh=wert_usvh,
        qualitaetsflag=flag,
        source_id=source_id,
    )


# --- calculate_median / calculate_mad ---


def test_median_simple():
    assert calculate_median([1.0, 2.0, 3.0]) == 2.0


def test_median_empty():
    assert calculate_median([]) is None


def test_mad_simple():
    """MAD von [1,2,3]: median=2, abweichungen=[1,0,1], median=1."""
    assert calculate_mad([1.0, 2.0, 3.0], 2.0) == 1.0


def test_mad_empty():
    assert calculate_mad([], 2.0) is None


def test_mad_none_median():
    assert calculate_mad([1.0, 2.0], None) is None


# --- calculate_baseline ---


def test_baseline_normal():
    """10 Messungen um 0.1 µSv/h → median≈0.1, n_werte=10."""
    meas = [_make_meas(0.1 + 0.01 * i, days_ago=i) for i in range(10)]
    bl = calculate_baseline(1, meas, now=NOW)
    assert bl.n_werte == 10
    assert bl.median_30d is not None
    assert abs(bl.median_30d - 0.145) < 0.01


def test_baseline_too_few_values():
    """Nur 5 Messungen → keine Basislinie (n_werte < 7)."""
    meas = [_make_meas(0.1, days_ago=i) for i in range(5)]
    bl = calculate_baseline(1, meas, now=NOW)
    assert bl.n_werte == 5
    assert bl.median_30d is None
    assert bl.mad_30d is None


def test_baseline_exactly_7_values():
    """Genau 7 Messungen → Basislinie wird berechnet."""
    meas = [_make_meas(0.1, days_ago=i) for i in range(7)]
    bl = calculate_baseline(1, meas, now=NOW)
    assert bl.n_werte == 7
    assert bl.median_30d == 0.1


def test_baseline_filters_rejected_flags():
    """rejected_negative und stale werden NICHT einbezogen."""
    meas = [
        _make_meas(0.1, flag="raw_ok", days_ago=0),
        _make_meas(0.1, flag="raw_ok", days_ago=1),
        _make_meas(0.1, flag="raw_ok", days_ago=2),
        _make_meas(-5.0, flag="rejected_negative", days_ago=3),
        _make_meas(0.1, flag="stale", days_ago=4),
        _make_meas(0.1, flag="raw_ok", days_ago=5),
        _make_meas(0.1, flag="raw_ok", days_ago=6),
        _make_meas(0.1, flag="converted_from_nSvh", days_ago=7),
    ]
    bl = calculate_baseline(1, meas, now=NOW)
    # Nur 6 gueltige (raw_ok + converted) → < 7 → keine Basislinie
    assert bl.n_werte == 6
    assert bl.median_30d is None


def test_baseline_filters_old_measurements():
    """Messungen älter als 30 Tage werden ausgeschlossen."""
    meas = [_make_meas(0.1, days_ago=i) for i in range(10)]
    # Alle 10 innerhalb 30 Tage
    bl = calculate_baseline(1, meas, now=NOW)
    assert bl.n_werte == 10
    # Jetzt mit 5 Messungen älter als 30 Tage
    old_meas = [_make_meas(0.1, days_ago=40 + i) for i in range(5)]
    bl2 = calculate_baseline(1, meas + old_meas, now=NOW)
    # Die alten werden gefiltert → nur 10
    assert bl2.n_werte == 10


def test_baseline_cpm_uses_rohwert():
    """CPM-Messungen (wert_usvh=None) nutzen rohwert als Vergleichswert."""
    meas = [
        _make_meas(None, flag="cpm_relative", rohwert=50.0 + i, roheinheit="cpm", days_ago=i)
        for i in range(10)
    ]
    bl = calculate_baseline(1, meas, now=NOW)
    assert bl.n_werte == 10
    assert bl.median_30d is not None
    assert abs(bl.median_30d - 54.5) < 0.01  # median von 50..59


def test_baseline_mad_robust_to_outlier():
    """MAD ist robust gegen Ausreißer — ein extremer Wert verzerrt nicht."""
    meas = [_make_meas(0.1, days_ago=i) for i in range(10)]
    # Ein Ausreißer dazumischen (wird als raw_ok akzeptiert, aber MAD robust)
    meas.append(_make_meas(500.0, flag="raw_ok", days_ago=5))
    bl = calculate_baseline(1, meas, now=NOW)
    assert bl.n_werte == 11
    # Median bleibt ~0.1, MAD bleibt klein (robust)
    assert abs(bl.median_30d - 0.1) < 0.01
    assert bl.mad_30d is not None
    assert bl.mad_30d < 0.05  # klein, trotz 500er Ausreißer


def test_baseline_window_default_30_days():
    """Default-Zeitfenster ist 30 Tage."""
    assert BASELINE_WINDOW_DAYS == 30


def test_baseline_min_werte_is_7():
    """Mindestwertanzahl ist 7."""
    assert MIN_WERTE_FOR_BASELINE == 7


def test_baseline_filters_negative_values():
    """Negative Werte (auch mit raw_ok-Flag) werden ausgeschlossen."""
    meas = [_make_meas(0.1, days_ago=i) for i in range(7)]
    # Negative Werte werden gefiltert (nicht physikalisch)
    meas.append(_make_meas(-1.0, flag="raw_ok", days_ago=3))
    bl = calculate_baseline(1, meas, now=NOW)
    # 8 Messungen, aber 1 negativ → 7 gueltig
    assert bl.n_werte == 7
    assert bl.median_30d == 0.1


def test_baseline_mixed_units_separate():
    """
    µSv/h und CPM in derselben Station: beide werden einbezogen, aber auf
    unterschiedlichen Skalen. In der Praxis sollte eine Station nur eine
    Einheit haben. Hier testen wir, dass beide akzeptiert werden.
    """
    meas = [
        _make_meas(0.1, flag="raw_ok", days_ago=i) for i in range(7)
    ] + [
        _make_meas(None, flag="cpm_relative", rohwert=50.0, roheinheit="cpm", days_ago=i)
        for i in range(7)
    ]
    bl = calculate_baseline(1, meas, now=NOW)
    assert bl.n_werte == 14
    # Median ist gemischt — Hauptsache es crasht nicht und n_werte stimmt.
