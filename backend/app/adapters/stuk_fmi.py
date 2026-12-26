"""
STUK/FMI-Adapter fuer RadiationAtlas.

Quelle: Säteilyturvakeskus (STUK) / Ilmatieteen laitos (FMI), Finnland.
Endpunkt: WFS 2.0.0 — storedquery stuk::observations::external-radiation::latest::simple

Einheiten-Ableitung (aus sources.yaml, Feld ``hinweis``):
    Das XML enthaelt *kein* explizites Einheiten-Feld. Die Einheit µSv/h ist
    aus dem FMI-Dokumentationstitel „dose rate of external radiation" und der
    Wertelage (typisch 0.05–0.30, entsprechend dem finnischen Hintergrund)
    als µSv/h abgeleitet. Siehe sources.yaml id:stuk_fmi, Felder ``einheit``
    und ``hinweis``.

CRS-Hinweis:
    STUK/FMI liefert Koordinaten in EPSG:4258 (ETRS89). Die Datenbank-Spalte
    verwendet EPSG:4326 (WGS84). In Europa sind beide Referenzsysteme
    praktisch identisch (Abweichung < 1 m). Eine explizite
    Konversion findet nicht statt.

Lizenz: CC BY 4.0 (https://en.ilmatieteenlaitos.fi/open-data-licence)
"""

from typing import Any, Dict, List

from defusedxml import ElementTree as ET

from app.adapters.base import BaseAdapter
from app.schemas.measurement import MeasurementCreate
from app.schemas.station import StationCreate

# WFS-2.0- und GML-3.2-Namespaces
NS = {
    "wfs": "http://www.opengis.net/wfs/2.0",
    "gml": "http://www.opengis.net/gml/3.2",
    "BsWfs": "http://xml.fmi.fi/schema/wfs/2.0",
}

# Default-Endpoint aus sources.yaml (id: stuk_fmi)
DEFAULT_ENDPOINT = (
    "https://opendata.fmi.fi/wfs?service=WFS&version=2.0.0"
    "&request=GetFeature"
    "&storedquery_id=stuk::observations::external-radiation::latest::simple"
)


DOSIS_PARAMETER = "DR_PT10M_avg"


class StukFmiAdapter(BaseAdapter):
    """
    Adapter fuer STUK/FMI-WFS-Daten (Finnland, externe Strahlung).

    Parst WFS-2.0-GML-XML in Roh-Messungen und normalisiert sie zu
    MeasurementCreate. Die Werte liegen bereits in µSv/h vor.
    """

    source_id: str = "stuk_fmi"
    endpoint: str = DEFAULT_ENDPOINT

    # fetch() wird von BaseAdapter geerbt — kein redundanter Override noetig.

    def parse(self, raw: Any) -> List[Dict[str, Any]]:
        """
        Parst WFS-2.0-GML-XML in eine Liste von Roh-Messungen.

        Jedes ``wfs:member`` enthaelt ein ``BsWfs:BsWfsElement`` mit:
        - ``BsWfs:Location`` / ``gml:Point`` / ``gml:pos`` (lat lon, EPSG:4258)
        - ``BsWfs:Time`` (ISO-8601)
        - ``BsWfs:ParameterName`` (z. B. DR_PT10M_avg)
        - ``BsWfs:ParameterValue`` (float, z. B. 0.108)

        Gibt ein Dict je Feature zurueck.
        """
        if isinstance(raw, str):
            raw_bytes = raw.encode("utf-8")
        else:
            raw_bytes = raw

        # Leerer Body — kein XML zum Parsen, konsistent mit BfS-Verhalten.
        if not raw_bytes or not raw_bytes.strip():
            return []

        try:
            root = ET.fromstring(raw_bytes)
        except ET.ParseError:
            # Defusedxml wirft bei ungueltigem XML eine ParseError.
            # Leere Liste statt Crash — konsistent mit BfS-Adapter.
            return []

        results: List[Dict[str, Any]] = []

        for member in root.findall("wfs:member", NS):
            element = member.find("BsWfs:BsWfsElement", NS)
            if element is None:
                continue

            # Koordinaten aus gml:pos
            location = element.find("BsWfs:Location", NS)
            lat: float | None = None
            lon: float | None = None
            if location is not None:
                point = location.find("gml:Point", NS)
                if point is not None:
                    pos = point.find("gml:pos", NS)
                    if pos is not None and pos.text:
                        parts = pos.text.strip().split()
                        if len(parts) >= 2:
                            lat = float(parts[0])
                            lon = float(parts[1])

            # Zeit
            time_el = element.find("BsWfs:Time", NS)
            zeitstempel = time_el.text.strip() if time_el is not None and time_el.text else ""

            # Parameter
            param_name_el = element.find("BsWfs:ParameterName", NS)
            parameter_name = (
                param_name_el.text.strip()
                if param_name_el is not None and param_name_el.text
                else ""
            )

            param_value_el = element.find("BsWfs:ParameterValue", NS)
            parameter_value_str = (
                param_value_el.text.strip()
                if param_value_el is not None and param_value_el.text
                else ""
            )

            # Fehlender oder leerer ParameterValue: Feature ueberspringen.
            # Ein Default "0" wuerde eine nicht-existente Messung vortaeuschen.
            # Ohne Messwert gibt es nichts zu normalisieren.
            if not parameter_value_str:
                continue

            # Nur die Dosisleistung uebernehmen. DRS1_PT10M_avg ist laut
            # FMI-Metadaten "Relative uncertainty", keine Messung — gespeichert
            # wuerde sie den Messwert derselben Station/Zeit ueberschreiben.
            if parameter_name != DOSIS_PARAMETER:
                continue

            results.append(
                {
                    "latitude": lat,
                    "longitude": lon,
                    "time": zeitstempel,
                    "parameter_name": parameter_name,
                    "parameter_value": parameter_value_str,
                }
            )

        return results

    def extract_stations(self, parsed: List[Dict[str, Any]]) -> List[StationCreate]:
        """
        Extrahiert eindeutige Stationen aus STUK-Roh-Messungen.

        STUK/FMI liefert im Simple-Format keine Stations-ID und keinen Namen,
        nur Koordinaten (lat/lon, EPSG:4258). Station_key = formatierter
        Koordinaten-String. Mehrere Messungen pro Station (verschiedene
        Zeiten/Parameter) werden ueber den Schluessel dedupliziert.
        """
        seen = set()
        stations: List[StationCreate] = []
        for rm in parsed:
            lat = rm.get("latitude")
            lon = rm.get("longitude")
            if lat is None or lon is None:
                continue
            key = f"{lat:.4f},{lon:.4f}"
            if key in seen:
                continue
            seen.add(key)
            stations.append(
                StationCreate(
                    source_id=self.source_id,
                    name=f"STUK {key}",
                    lat=lat,
                    lon=lon,
                    station_key=key,
                )
            )
        return stations

    def normalize(self, raw_measurement: Any) -> MeasurementCreate:
        """
        Normalisiert eine Roh-Messung zu MeasurementCreate.

        - rohwert = float(ParameterValue)
        - roheinheit = "µSv/h" (aus FMI-Doku abgeleitet, nicht im XML)
        - wert_usvh = rohwert (bereits µSv/h, Faktor 1:1)
        - qualitaetsflag = "raw_ok"
        - messgroesse = "Dosisleistung externer Strahlung (<parameter_name> = 10-Min-Mittel)"
          Der Parameter-Name wird dynamisch eingesetzt (DR_PT10M_avg oder
          DRS1_PT10M_avg), damit die Messgroesse zum echten Parameter passt.
        - source_id = "stuk_fmi"
        - station_key = Koordinaten-String (keine Stations-ID im Simple-Format);
          der Resolver traegt station_id ein.
        """
        rohwert = float(raw_measurement["parameter_value"])
        zeitstempel = raw_measurement["time"]
        parameter_name = raw_measurement.get("parameter_name", "DR_PT10M_avg")
        lat = raw_measurement.get("latitude")
        lon = raw_measurement.get("longitude")
        station_key = (
            f"{lat:.4f},{lon:.4f}" if lat is not None and lon is not None else None
        )

        return MeasurementCreate(
            station_key=station_key,
            zeitstempel=zeitstempel,
            rohwert=rohwert,
            roheinheit="µSv/h",
            wert_usvh=rohwert,
            einheit_usvh="µSv/h",
            qualitaetsflag="raw_ok",
            messgroesse=f"Dosisleistung externer Strahlung ({parameter_name} = 10-Min-Mittel)",
            source_id="stuk_fmi",
        )
