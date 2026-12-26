"""
Abstraktes Adapter-Interface (adapters/base.py).

Pipeline: fetch -> parse -> normalize -> validate -> run.

Jede Datenquelle (BfS, STUK, Safecast, Health Canada, EPA, TW AEC)
erbt von BaseAdapter und implementiert parse() und normalize().

Konfigurierbar: intervall, timeout, retry, circuit_breaker.
Retry und Circuit-Breaker liegen in app/ingest/scheduler.py.

Hinweis: XML-Quellen (STUK/FMI) nutzen defusedxml in parse()
(siehe adapters/stuk_fmi.py).
"""

from abc import ABC, abstractmethod
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx

from app.ingest.station_resolver import StationResolver
from app.schemas.measurement import MeasurementCreate
from app.schemas.station import StationCreate

logger = logging.getLogger(__name__)


class BaseAdapter(ABC):
    """
    Abstrakte Basisklasse fuer alle Quellen-Adapter.

    Attribute (konfigurierbar pro Quelle):
        source_id: Kuerzel aus sources.yaml (z.B. 'bfs_odl')
        endpoint: URL des Datenendpunkts
        intervall_sec: Abrufintervall in Sekunden
        timeout_sec: HTTP-Timeout in Sekunden
        retry: Anzahl Wiederholungen bei Fehler
        circuit_breaker_threshold: max. Fehler bevor Adapter pausiert
    """

    source_id: str = ""
    endpoint: str = ""
    intervall_sec: int = 3600
    timeout_sec: int = 30
    retry: int = 3
    circuit_breaker_threshold: int = 5
    # Optional: StationResolver. Ohne Resolver bleibt station_id=None
    # (Tests ohne DB). Mit Resolver fuellt run() die station_id.
    resolver: Optional[StationResolver] = None
    # Optional: RawArchiver. Wird in __init__ aus settings
    # erzeugt, wenn RADAR_RAW_ARCHIVE_DIR gesetzt; sonst None (Tests/DEV).
    # run() archiviert jede Rohantwort direkt nach fetch().
    archiver: Optional["RawArchiver"] = None

    def __init__(self, endpoint: Optional[str] = None, **kwargs: Any):
        if endpoint:
            self.endpoint = endpoint
        for key, value in kwargs.items():
            if hasattr(self, key):
                setattr(self, key, value)
        # Auto-Verdrahtung: falls noch kein archiver gesetzt und ein
        # Archiv-Verzeichnis konfiguriert ist, einen erzeugen. So archiviert
        # jeder Adapter in beiden Prod-Pfaden (Ingest-Loop + CLI) automatisch,
        # ohne dass die Verdrahtung pro Aufrufstelle gepflegt werden muss.
        if self.archiver is None:
            from app.config import settings
            from app.ingest.raw_archive import RawArchiver
            if settings.raw_archive_dir:
                self.archiver = RawArchiver(settings.raw_archive_dir)

    async def fetch(self) -> Any:
        """
        HTTP-Abruf der Quelldaten. Gibt raw bytes/str zurueck.
        Nutzt httpx mit konfiguriertem Timeout.

        Nicht mehr @abstractmethod — konkrete Adapter koennen diese
        Implementierung erben oder ueberschreiben (z.B. BfS mit eigenem
        httpx-Call, StukFmi erbt direkt).
        """
        async with httpx.AsyncClient(timeout=self.timeout_sec) as client:
            response = await client.get(self.endpoint)
            response.raise_for_status()
            return response.text

    @abstractmethod
    def parse(self, raw: Any) -> List[Any]:
        """
        Parst die Rohdaten in eine Liste von Roh-Messungen.
        Quellen-spezifisch (GeoJSON, XML/GML, CSV, REST JSON).

        Fuer XML-Quellen: defusedxml verwenden statt xml.etree.ElementTree,
        um XML-Bomben und XXE-Angriffe zu verhindern.
        """
        ...

    @abstractmethod
    def normalize(self, raw_measurement: Any) -> MeasurementCreate:
        """
        Normalisiert eine Roh-Messung zu MeasurementCreate.
        - rohwert und roheinheit bleiben erhalten
        - wert_usvh wird berechnet
        - qualitaetsflag wird gesetzt
        """
        ...

    def normalize_additional(self, raw_measurement: Any) -> List[MeasurementCreate]:
        """
        Optionale Zusatz-Messungen aus derselben Roh-Zeile.

        Default: leere Liste. Wird von run() nach normalize() aufgerufen.
        EPA RadNet nutzt dies, um die 8 CPM-Kanaele R02-R09 als separate
        Messungen zu speichern (die Dosisleistung bleibt die Hauptmessung
        aus normalize()). Alle Zusatz-Messungen durchlaufen ebenfalls
        validate() und werden an results angehaengt.
        """
        return []

    def extract_stations(self, parsed: List[Any]) -> List[StationCreate]:
        """
        Extrahiert eindeutige Stationen aus den geparsten Roh-Daten.

        Default: leere Liste (neue
        Adapter implementieren diese Methode). Die hier gelieferten Stationen
        werden in run() an den Resolver uebergeben; der Resolver liefert
        station_key -> id, das in die Messungen eingetragen wird.

        Implementierungen muessen Stationen deduplizieren (gleicher
        station_key nur einmal), damit der Resolver stabil arbeitet.
        """
        return []

    def validate(self, normalized: MeasurementCreate) -> MeasurementCreate:
        """
        Plausibilitaetspruefung. Gibt das normalisierte Measurement zurueck
        oder setzt qualitaetsflag auf rejected_*.

        Implementierte Regeln:
        - negativer Wert -> rejected_negative
        - leerer/fehlender Zeitstempel -> stale
        - Zukunftszeitstempel (Toleranz 5 Minuten) -> rejected_future_ts
        - ungueltiger Zeitstempel -> stale
        - Ausreißer: wert_usvh > ABSOLUTE_OUTLIER_THRESHOLD_USVH (50 µSv/h)
          -> rejected_outlier (natuerliche Hintergrundstrahlung < 1
          µSv/h; Sentinel-/Geraetefehler werden markiert, nicht geloescht.)

        Hinweis: rejected_zero_coord (Koordinaten 0/0) wird hier (noch) nicht
        geprueft. Die Koordinatenvalidierung erfolgt auf Stationsebene,
        wenn die Station zugeordnet wird.
        """
        # Negativer Wert
        if normalized.rohwert < 0:
            normalized.qualitaetsflag = "rejected_negative"

        # Leerer oder fehlender Zeitstempel — kein Datum fuer Pruefung
        # verfuegbar. 'stale' ist das passendste Flag aus dem Enum, weil
        # ohne Zeitstempel das Alter der Messung nicht bestimmbar ist.
        if not normalized.zeitstempel or not normalized.zeitstempel.strip():
            normalized.qualitaetsflag = "stale"
            return normalized

        # Zukunftszeitstempel (Toleranz: 5 Minuten)
        try:
            ts = datetime.fromisoformat(normalized.zeitstempel.replace("Z", "+00:00"))
            # Naive Zeitstempel ohne Offset als UTC annehmen, damit der
            # Vergleich mit dem aware 'now' nicht in TypeError laeuft.
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            now = datetime.now(timezone.utc)
            tolerance_seconds = 300  # 5 Minuten
            ts_diff = (ts - now).total_seconds()
            if ts_diff > tolerance_seconds:
                normalized.qualitaetsflag = "rejected_future_ts"
        except (ValueError, AttributeError, TypeError):
            # ValueError: ungueltiges ISO-Format
            # AttributeError: zeitstempel ist None (sollte oben abgefangen sein)
            # TypeError: ts - now mit inkompatiblen Typen (Sicherheitsnetz)
            normalized.qualitaetsflag = "stale"

        # Ausreißer: wert_usvh > 50 µSv/h (Schwelle gesenkt 2026-12-24,
        # vorher 1000 — natuerliche Hintergrundstrahlung < 1 µSv/h, Sentinel- und
        # Geraetefehlerwerte ueber 50 µSv/h werden markiert, nicht geloescht.)
        # Nur pruefen wenn ein normalisierter Wert vorhanden ist (CPM hat
        # wert_usvh=None und wird hier nicht geprueft).
        from app.ingest.plausibility import ABSOLUTE_OUTLIER_THRESHOLD_USVH

        if (
            normalized.wert_usvh is not None
            and normalized.wert_usvh > ABSOLUTE_OUTLIER_THRESHOLD_USVH
        ):
            normalized.qualitaetsflag = "rejected_outlier"

        return normalized

    def fuer_archiv(self, raw: Any) -> Any:
        """Rohantwort, wie sie ins Archiv darf. Quellen mit Personenbezug kuerzen."""
        return raw

    async def run(self) -> List[MeasurementCreate]:
        """
        Orchestrator: fetch -> parse -> extract_stations -> normalize
        -> validate -> station_id auftloesen.

        Wenn ein Resolver gesetzt ist, werden die extrahierten Stationen
        upserted und die zurueckgelieferten IDs in die Messungen eingetragen
        (via station_key). Ohne Resolver bleibt station_id=None
        (Tests ohne DB).

        Gibt die Liste validierter MeasurementCreate zurueck.
        """
        raw = await self.fetch()
        # Rohantwort archivieren (append-only), bevor sie geparst
        # wird. Schreibfehler blockieren den Ingest nicht (s. RawArchiver).
        if self.archiver is not None:
            try:
                self.archiver.archive(self.source_id, self.fuer_archiv(raw))
            except Exception:  # noqa: BLE001
                logger.warning(
                    "RawArchiver für %s warf unerwartet (ignoriert)",
                    self.source_id,
                    exc_info=True,
                )
        raw_measurements = self.parse(raw)

        # Stationen extrahieren + aufloesen, falls ein Resolver vorhanden ist.
        key2id: Dict[str, int] = {}
        if self.resolver is not None:
            stations = self.extract_stations(raw_measurements)
            if stations:
                key2id = self.resolver.upsert_all(self.source_id, stations)

        results: List[MeasurementCreate] = []
        for raw_m in raw_measurements:
            normalized = self.normalize(raw_m)
            validated = self.validate(normalized)
            if key2id and validated.station_key:
                sid = key2id.get(validated.station_key)
                if sid is not None:
                    validated.station_id = sid
            results.append(validated)

            # Zusatz-Messungen aus derselben Roh-Zeile (z.B. EPA CPM-Kanaele)
            for extra in self.normalize_additional(raw_m):
                extra_validated = self.validate(extra)
                if key2id and extra_validated.station_key:
                    sid = key2id.get(extra_validated.station_key)
                    if sid is not None:
                        extra_validated.station_id = sid
                results.append(extra_validated)

        return results
