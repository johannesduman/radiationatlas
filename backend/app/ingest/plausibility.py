"""
Plausibilitaetsfilter fuer Messwerte.

Zentralisierte Hilfsfunktionen, die von Adaptern oder der Pipeline
genutzt werden koennen. Die einfachen Filter (negativ, Zukunft, 0/0-Koord)
sind bereits in BaseAdapter.validate() integriert. Dieses Modul bietet
zusaetzliche Funktionen fuer:

- Ausreißererkennung gegen eine Basislinie (Median + MAD)
- 0/0-Koordinaten-Check (fuer Stationen)
- Schwellen-Validierung

Die Einstufung (Normal/Erhoeht/Stark) liegt in app.ingest.classification.
"""

from typing import Optional

# absolute Schwelle: Werte > 50 µSv/h sind mit sehr hoher Wahrscheinlichkeit
# Messfehler oder Geraete-Sentinel (natuerliche Hintergrundstrahlung < 1 µSv/h,
# BfS-Farbklasse endet bei 0,60 µSv/h; 50 µSv/h ≈ 50× Hintergrund).
# Echte nukleare Vorfaelle koennen hohe Werte liefern — diese werden markiert
# (rejected_outlier), aus der Basislinie ausgeschlossen, auf der Karte mit
# Warnhinweis („ungewoehnlicher Wert, manuell pruefen“) angezeigt und per Mail
# gemeldet (ingest/mailer.py).
# Seit 2026-12-24 (vorher 1000); Anzeige mit
# Warnhinweis seit 2026-12-26. Der Safecast-Fehlwert 9,99 µSv/h liegt darunter;
# ihn faengt adapters/safecast.py ab.
ABSOLUTE_OUTLIER_THRESHOLD_USVH = 50.0


def is_absolute_outlier(wert_usvh: Optional[float]) -> bool:
    """
    Prueft, ob ein µSv/h-Wert den absoluten Ausreißer-Schwellwert ueberschreitet.

    CPM-Werte (wert_usvh=None) werden NICHT als Ausreißer markiert — sie haben
    eine andere Skala und werden separat behandelt.
    """
    if wert_usvh is None:
        return False
    return wert_usvh > ABSOLUTE_OUTLIER_THRESHOLD_USVH


def is_zero_coord(lat: Optional[float], lon: Optional[float]) -> bool:
    """
    Prueft, ob Koordinaten den Null-Island-Punkt (0, 0) im Golf von Guinea
    treffen. Dies entsteht typischerweise, wenn fehlende Koordinaten durch 0
    ersetzt werden.

    Nur exakt (0, 0) wird als Null-Island gewertet — einzelne Stationen am
    Aequator oder Nullmeridian sind legitim und werden nicht abgelehnt.
    """
    if lat is None or lon is None:
        return False
    return lat == 0.0 and lon == 0.0


def is_outlier_vs_baseline(
    wert: Optional[float],
    median: Optional[float],
    mad: Optional[float],
    factor: float = 100.0,
) -> bool:
    """
    Prueft, ob ein Wert > factor × MAD ueber dem Median liegt.

    Default factor=100: Ein Wert, der mehr als 100× MAD ueber dem Median
    liegt, ist ein extremer Ausreißer (z. B. Sensor-Defekt). Die
    Einstufungs-Schwellen (3/5/10 × MAD) sind weniger streng und liegen
    in classification.py.

    Wenn median/mad None sind (keine Basislinie), wird False zurueckgegeben
    — ohne Basislinie kann kein relativer Ausreißer bestimmt werden.
    """
    if wert is None or median is None or mad is None:
        return False
    if mad <= 0:
        return False
    return wert > median + factor * mad
