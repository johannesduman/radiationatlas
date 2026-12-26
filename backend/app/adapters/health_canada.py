"""
Health-Canada-Adapter fuer das Fixed Point Surveillance Network (FPSN).

Quelle: Health Canada (Canadian Radiation Protection Bureau)
Endpunkt: ESRI MapServer REST JSON (Layer 1)
Einheit: nSv/h → Umrechnung in µSv/h (÷1000).
Lizenz: Open Government Licence Canada
status: aktiv

Besonderheit: Die ESRI-Geometrie (x/y) liegt im projizierten CRS EPSG:3978
(Lambert Conformal Conic, Meter) vor und wird NICHT fuer Lat/Lon verwendet.
Stattdessen enthaelt das Feld ``location_name`` die WGS84-Koordinaten direkt
im Format ``1000_<id>_<lat>_<lon>``, z.B. ``1000_10_43.8173_-79.0614``.
Diese werden per Regex extrahiert.
"""

import json
import re
from datetime import datetime, timezone
from typing import Any, List

from app.adapters.base import BaseAdapter
from app.schemas.measurement import MeasurementCreate
from app.schemas.station import StationCreate

# Regex: die letzten beiden Dezimalzahlen am Ende von location_name sind
# lat und lon (WGS84). Muster: _<zahl>.<zahl>_<zahl>.<zahl>$
_LATLON_RE = re.compile(r"_(-?\d+\.\d+)_(-?\d+\.\d+)$")


class HealthCanadaAdapter(BaseAdapter):
    """Adapter fuer Health Canada FPSN (ESRI REST JSON)."""

    source_id: str = "health_canada_fps"
    endpoint: str = (
        "https://maps-cartes.services.geo.ca/server_serveur/rest/services/"
        "HC/fpsn_en/MapServer/1/query"
        "?where=1=1&outFields=*&returnGeometry=true&f=json"
    )

    # fetch() wird von BaseAdapter geerbt.

    def parse(self, raw: Any) -> List[dict]:
        """
        Parst ESRI REST JSON in eine Liste von Feature-Dicts.

        Die Antwort enthaelt ein ``features``-Array auf oberster Ebene.
        Bei Fehler oder leerer Antwort wird eine leere Liste zurueckgegeben.
        """
        try:
            data = json.loads(raw)
            return data.get("features", [])
        except (json.JSONDecodeError, TypeError, AttributeError):
            return []

    def extract_stations(self, parsed: List[dict]) -> List[StationCreate]:
        """
        Extrahiert eindeutige Stationen aus den geparsten Features.

        Lat/Lon werden aus ``location_name`` geparst (WGS84, direkt im
        Namen eingebettet). Die ESRI-Geometrie (EPSG:3978, projiziert)
        wird nicht verwendet.

        location_name dient als station_key und als Name.
        Ungueltige location_name (keine Koordinaten erkennbar) werden
        uebersprungen. Deduplizierung nach station_key.
        """
        stations: List[StationCreate] = []
        seen_keys: set[str] = set()

        for feature in parsed:
            attrs = feature.get("attributes", {})
            location_name = attrs.get("location_name", "")
            if not location_name:
                continue

            # Lat/Lon aus location_name extrahieren
            match = _LATLON_RE.search(location_name)
            if not match:
                continue
            try:
                lat = float(match.group(1))
                lon = float(match.group(2))
            except (TypeError, ValueError):
                continue

            # Deduplizierung
            if location_name in seen_keys:
                continue
            seen_keys.add(location_name)

            stations.append(
                StationCreate(
                    source_id=self.source_id,
                    name=location_name,
                    lat=lat,
                    lon=lon,
                    station_key=location_name,
                )
            )
        return stations

    def normalize(self, feature: dict) -> MeasurementCreate:
        """
        Normalisiert ein ESRI-Feature zu MeasurementCreate.

        - rohwert = latest_value_nSvHr (int, in nSv/h)
        - Umrechnung: wert_usvh = rohwert / 1000
        - qualitaetsflag = "converted_from_nSvh"
        - Zeitstempel: epoch-ms → ISO UTC mit Z-Suffix
        - station_key = location_name (vollstaendig, eindeutig)
        - messgroesse = "Gamma-Dosisleistung (Terrestrial Gamma)"

        Bei fehlendem oder ungueltigem latest_value_nSvHr:
        rohwert=0.0, wert_usvh=None, qualitaetsflag="stale".
        """
        attrs = feature.get("attributes", {})

        # float-Konvertierung absichern: KeyError (Feld fehlt), TypeError
        # (None), ValueError (nicht-numerisch). Bei Fehlschlag
        # rohwert=0.0 und qualitaetsflag='stale'.
        try:
            rohwert = float(attrs["latest_value_nSvHr"])
            qualitaetsflag = "converted_from_nSvh"
            wert_usvh = rohwert / 1000
        except (KeyError, TypeError, ValueError):
            rohwert = 0.0
            qualitaetsflag = "stale"
            wert_usvh = None

        roheinheit = "nSv/h"

        # Zeitstempel: epoch-ms in ISO UTC mit Z-Suffix
        zeitstempel = ""
        raw_time = attrs.get("time")
        if raw_time is not None:
            try:
                dt = datetime.fromtimestamp(raw_time / 1000, tz=timezone.utc)
                zeitstempel = dt.isoformat().replace("+00:00", "Z")
            except (TypeError, ValueError, OSError, OverflowError):
                zeitstempel = ""

        # station_key = location_name
        station_key = attrs.get("location_name", "")

        return MeasurementCreate(
            station_key=station_key,
            zeitstempel=zeitstempel,
            rohwert=rohwert,
            roheinheit=roheinheit,
            wert_usvh=wert_usvh,
            qualitaetsflag=qualitaetsflag,
            messgroesse="Gamma-Dosisleistung (Terrestrial Gamma)",
            source_id=self.source_id,
        )
