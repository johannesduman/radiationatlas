"""
Einstufung von Messwerten.

Ein Messwert wird relativ zur Stations-Basislinie (Median + MAD) eingestuft,
NICHT ueber absolute Schwellenwerte. Die natuerliche Hintergrundstrahlung
variiert regional stark (Geologie, Hoehe, Bodenzusammensetzung).

Schwellen (verbindlich):
- Normal:          wert <= median + 3 × MAD
- Leicht erhöht:    wert <= median + 5 × MAD
- Deutlich erhöht:  wert <= median + 10 × MAD
- Stark erhöht:     wert >  median + 10 × MAD
- Keine Aussage:    keine Basislinie (median/mad None oder n_werte < 7)

Mindeststreuung: Als MAD zaehlen mindestens 10 % des Medians. Sehr ruhige
Stationen (MAD 0,003 bei Median 0,109) wurden sonst schon bei +28 % als
"stark erhoeht" markiert. Mit Untergrenze gilt mindestens: normal bis +30 %,
leicht bis +50 %, deutlich bis +100 %, stark darueber.

CPM-Stationen: Gleiche Logik, aber der Vergleichswert ist rohwert (CPM),
nicht wert_usvh.

Die Einstufung ist KEIN Warndienst — sie markiert Auffaelligkeiten zur
manuellen Pruefung, nicht fuer Alarme.
"""

from datetime import datetime, timezone
from typing import Optional

from app.schemas.baseline import BaselineCreate
from app.schemas.classification import ClassificationRead
from app.schemas.measurement import MeasurementCreate

# Verbindliche Schwellen (× MAD ueber Median).
SCHWELL_FAKTOREN = {
    "normal": 3,
    "leicht_erhoeht": 5,
    "deutlich_erhoeht": 10,
}

# Untergrenze der Streuung, relativ zum Median.
MIN_MAD_ANTEIL = 0.10

# Einstufungs-Werte als Set (fuer Validierung).
EINSTUFUNG_VALUES = frozenset(
    {"normal", "leicht_erhoeht", "deutlich_erhoeht", "stark_erhoeht", "keine_aussage"}
)


def classify(
    measurement: MeasurementCreate,
    baseline: BaselineCreate,
) -> ClassificationRead:
    """
    Stuft einen Messwert relativ zur Basislinie ein.

    Parameter:
        measurement: Die zu pruefende Messung.
        baseline: Die Basislinie der Station (Median + MAD, 30 Tage).

    Rueckgabe: ClassificationRead mit einstufung und Basislinien-Daten.

    Sonderfaelle:
    - Keine Basislinie (median_30d=None oder mad_30d=None oder n_werte<7):
      → "keine_aussage"
    - MAD=0 und Median=0 (sonst greift die Mindeststreuung):
      → "normal" wenn wert==median, sonst "stark_erhoeht" (jede Abweichung
        ist bei 0-Streuung signifikant). Aber: um Fehlalarme bei
        gerundeten Werten zu vermeiden, wird bei MAD=0 und wert<=median
        → "normal", wert>median → "stark_erhoeht" (konservativ).
    - wert_usvh=None (CPM): rohwert als Vergleichswert nutzen.
    """
    station_id = measurement.station_id or 0

    # Keine gueltige Basislinie → keine Aussage.
    if (
        baseline.median_30d is None
        or baseline.mad_30d is None
        or baseline.n_werte < 7
    ):
        return ClassificationRead(
            station_id=station_id,
            einstufung="keine_aussage",
            median_30d=baseline.median_30d,
            mad_30d=baseline.mad_30d,
            n_werte=baseline.n_werte,
        )

    # Vergleichswert extrahieren (µSv/h oder CPM-rohwert).
    wert = measurement.wert_usvh if measurement.wert_usvh is not None else measurement.rohwert

    median = baseline.median_30d
    mad = max(baseline.mad_30d, MIN_MAD_ANTEIL * median)

    # MAD=0 nur noch bei Median 0 (alle Werte 0).
    if mad == 0:
        if wert <= median:
            einstufung = "normal"
        else:
            einstufung = "stark_erhoeht"
        return ClassificationRead(
            station_id=station_id,
            einstufung=einstufung,
            median_30d=median,
            mad_30d=baseline.mad_30d,
            n_werte=baseline.n_werte,
        )

    # Schwellen berechnen (uberschuss ueber Median).
    delta = wert - median
    if delta <= 0:
        # Wert unter oder gleich Median → normal.
        einstufung = "normal"
    elif delta <= SCHWELL_FAKTOREN["normal"] * mad:
        einstufung = "normal"
    elif delta <= SCHWELL_FAKTOREN["leicht_erhoeht"] * mad:
        einstufung = "leicht_erhoeht"
    elif delta <= SCHWELL_FAKTOREN["deutlich_erhoeht"] * mad:
        einstufung = "deutlich_erhoeht"
    else:
        einstufung = "stark_erhoeht"

    return ClassificationRead(
        station_id=station_id,
        einstufung=einstufung,
        median_30d=median,
        mad_30d=baseline.mad_30d,
        n_werte=baseline.n_werte,
    )


def classify_value(
    wert: Optional[float],
    median: Optional[float],
    mad: Optional[float],
    n_werte: int,
    station_id: int = 0,
) -> ClassificationRead:
    """
    Hilfsfunktion: Einstufung ohne MeasurementCreate-Objekt.

    Nutzt classify() mit Dummy-Objekten. Praktisch fuer Tests und
    API-Endpunkte, die nur Werte haben.
    """
    dummy_meas = MeasurementCreate(
        station_id=station_id,
        zeitstempel="2026-12-05T00:00:00Z",
        rohwert=wert if wert is not None else 0.0,
        roheinheit="µSv/h",
        wert_usvh=wert,
        qualitaetsflag="raw_ok",
        source_id="dummy",
    )
    dummy_bl = BaselineCreate(
        station_id=station_id,
        median_30d=median,
        mad_30d=mad,
        berechnet_am=datetime.now(timezone.utc),
        n_werte=n_werte,
    )
    return classify(dummy_meas, dummy_bl)
