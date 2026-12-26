"""
BfS-Adapter fuer das ODL-IMS (Integriertes Mess- und Informationssystem).

Quelle: Bundesamt fuer Strahlenschutz (BfS)
Endpunkt: WFS 1.1.0 / GeoJSON (odlinfo_odl_1h_latest)
Einheit: µSv/h — keine Umrechnung noetig.
Lizenz: dl-de/by-2-0
"""

import json
from typing import Any, List

from app.adapters.base import BaseAdapter
from app.schemas.measurement import MeasurementCreate
from app.schemas.station import StationCreate


class BfsAdapter(BaseAdapter):
    """Adapter fuer BfS ODL GeoJSON-WFS."""

    source_id: str = "bfs_odl"
    endpoint: str = (
        "https://www.imis.bfs.de/ogc/opendata/ows"
        "?service=WFS&version=1.1.0&request=GetFeature"
        "&typeName=opendata:odlinfo_odl_1h_latest"
        "&outputFormat=application/json"
    )

    # fetch() wird von BaseAdapter geerbt — kein redundanter Override noetig.

    def parse(self, raw: Any) -> List[dict]:
        """Parst GeoJSON-Text in Liste von Feature-Dicts."""
        data = json.loads(raw)
        return data.get("features", [])

    def extract_stations(self, parsed: List[dict]) -> List[StationCreate]:
        """
        Extrahiert eindeutige Stationen aus GeoJSON-Features.

        BfS liefert je Feature: properties.name, properties.kenn (stabile
        BfS-Kennung), geometry.coordinates [lon, lat], height_above_sea.
        station_key = kenn (stabil, eindeutig pro BfS-Station).
        """
        seen = set()
        stations: List[StationCreate] = []
        for feature in parsed:
            props = feature.get("properties", {})
            geom = feature.get("geometry") or {}
            coords = geom.get("coordinates")
            if not coords or len(coords) < 2:
                continue
            try:
                lon = float(coords[0])
                lat = float(coords[1])
            except (TypeError, ValueError):
                continue
            name = props.get("name") or ""
            if not name:
                continue
            kenn = props.get("kenn") or name
            if kenn in seen:
                continue
            seen.add(kenn)
            hoehe = props.get("height_above_sea")
            try:
                hoehe = float(hoehe) if hoehe is not None else None
            except (TypeError, ValueError):
                hoehe = None
            stations.append(
                StationCreate(
                    source_id=self.source_id,
                    name=name,
                    lat=lat,
                    lon=lon,
                    hoehe=hoehe,
                    station_key=kenn,
                )
            )
        return stations

    def normalize(self, feature: dict) -> MeasurementCreate:
        """Normalisiert ein GeoJSON-Feature zu MeasurementCreate."""
        props = feature.get("properties", {})

        # float-Konvertierung absichern: KeyError (Feld fehlt), TypeError
        # (None), ValueError (nicht-numerisch wie "n/a"). Bei Fehlschlag
        # rohwert=0.0 und qualitaetsflag='stale' — kein Pipeline-Crash.
        try:
            rohwert = float(props["value"])
            qualitaetsflag = "raw_ok"
            wert_usvh = rohwert
        except (KeyError, TypeError, ValueError):
            rohwert = 0.0
            qualitaetsflag = "stale"
            wert_usvh = None

        roheinheit = props.get("unit", "µSv/h")

        # Zeitstempel: end_measure, Fallback start_measure. .get(…, "")
        # liefert None, wenn der Schluessel mit Wert null existiert — daher
        # explizites ``or ""``, damit zeitstempel immer ein String ist
        # (leer → validate() setzt 'stale', Persister ueberspringt).
        zeitstempel = props.get("end_measure") or props.get("start_measure") or ""

        # station_key = kenn (stabile BfS-Kennung); Resolver traegt station_id ein.
        station_key = props.get("kenn") or props.get("name")

        return MeasurementCreate(
            station_key=station_key,
            zeitstempel=zeitstempel,
            rohwert=rohwert,
            roheinheit=roheinheit,
            wert_usvh=wert_usvh,
            qualitaetsflag=qualitaetsflag,
            messgroesse="Gamma-Ortsdosisleistung (1h-Mittel)",
            source_id=self.source_id,
        )
