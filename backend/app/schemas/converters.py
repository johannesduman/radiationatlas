"""
Conversion helpers for the persistence boundary.

Adapters deliver timestamps as ISO 8601 strings (``str``).
The ORM expects ``datetime`` with ``timezone=True``.
These helpers handle the conversion robustly:

- ``zeitstempel_to_datetime`` — for ``MeasurementCreate.zeitstempel``
  and any other field that converts an ISO string into a timezone-aware
  ``datetime``.

Also applies to ``StationRead.erste_messung`` / ``letzte_messung``
(``Optional[str]`` in the schema, ``DateTime(timezone=True)`` in the ORM).
"""

from datetime import datetime, timezone
from typing import Optional


def zeitstempel_to_datetime(s: str) -> Optional[datetime]:
    """Converts an ISO 8601 string into a timezone-aware datetime.

    Rules:
    - A trailing ``Z`` is replaced with ``+00:00``.
    - A string with an offset (``+HH:MM`` / ``-HH:MM``) is parsed directly.
    - A naive string (no offset, no Z) is interpreted as UTC.
    - For an unusable string (empty, wrong format) ``None``
      is returned — no crash at the persistence boundary.

    Examples::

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

    # "Z" → "+00:00" (fromisoformat only understands "Z" from Python 3.11 on)
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"

    try:
        dt = datetime.fromisoformat(s)
    except (ValueError, TypeError):
        return None

    # Naive → assume UTC
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)

    return dt
