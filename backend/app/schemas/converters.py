"""
Konvertierungshilfen fuer die Persistenzgrenze.

Adapter liefern Zeitstempel als ISO-8601-Strings (``str``).
Das ORM erwartet ``datetime`` mit ``timezone=True``.
Diese Helfer uebernehmen die Konvertierung robust:

- ``zeitstempel_to_datetime`` — fuer ``MeasurementCreate.zeitstempel``
  und jedes andere Feld, das einen ISO-String in ein timezone-aware
  ``datetime`` wandelt.

Gilt ebenso fuer ``StationRead.erste_messung`` / ``letzte_messung``
(``Optional[str]`` im Schema, ``DateTime(timezone=True)`` im ORM).
"""

from datetime import datetime, timezone
from typing import Optional


def zeitstempel_to_datetime(s: str) -> Optional[datetime]:
    """Wandelt einen ISO-8601-String in ein timezone-aware datetime.

    Regeln:
    - ``Z`` am Ende wird zu ``+00:00`` ersetzt.
    - String mit Offset (``+HH:MM`` / ``-HH:MM``) wird direkt geparst.
    - Naiver String (kein Offset, kein Z) wird als UTC interpretiert.
    - Bei unbrauchbarem String (leer, falsches Format) wird ``None``
      zurueckgegeben — kein Crash an der Persistenzgrenze.

    Beispiele::

        >>> zeitstempel_to_datetime("2026-12-04T11:40:00Z")
        datetime(2026, 12, 4, 11, 40, tzinfo=timezone.utc)
        >>> zeitstempel_to_datetime("2026-12-04T11:40:00+00:00")
        datetime(2026, 12, 4, 11, 40, tzinfo=timezone.utc)
        >>> zeitstempel_to_datetime("2026-12-04T11:40:00")
        datetime(2026, 12, 4, 11, 40, tzinfo=timezone.utc)
        >>> zeitstempel_to_datetime("kaputt") is None
        True
    """
    if not s or not isinstance(s, str):
        return None

    s = s.strip()
    if not s:
        return None

    # "Z" → "+00:00" (fromisoformat versteht "Z" erst ab Python 3.11)
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"

    try:
        dt = datetime.fromisoformat(s)
    except (ValueError, TypeError):
        return None

    # Naiv → UTC annehmen
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)

    return dt
