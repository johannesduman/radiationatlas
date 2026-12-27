"""
Abstract adapter interface (adapters/base.py).

Pipeline: fetch -> parse -> normalize -> validate -> run.

Every data source (BfS, STUK, Safecast, Health Canada, EPA, TW AEC)
inherits from BaseAdapter and implements parse() and normalize().

Configurable: intervall, timeout, retry, circuit_breaker.
Retry and circuit breaker live in app/ingest/scheduler.py.

Note: XML sources (STUK/FMI) use defusedxml in parse()
(see adapters/stuk_fmi.py).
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
    Abstract base class for all source adapters.

    Attributes (configurable per source):
        source_id: short code from sources.yaml (e.g. 'bfs_odl')
        endpoint: URL of the data endpoint
        intervall_sec: fetch interval in seconds
        timeout_sec: HTTP timeout in seconds
        retry: number of retries on error
        circuit_breaker_threshold: max. errors before the adapter pauses
    """

    source_id: str = ""
    endpoint: str = ""
    intervall_sec: int = 3600
    timeout_sec: int = 30
    retry: int = 3
    circuit_breaker_threshold: int = 5
    # Optional: StationResolver. Without a resolver, station_id stays None
    # (tests without DB). With a resolver, run() fills in station_id.
    resolver: Optional[StationResolver] = None
    # Optional: RawArchiver. Created from settings in __init__
    # if RADAR_RAW_ARCHIVE_DIR is set; otherwise None (tests/DEV).
    # run() archives every raw response directly after fetch().
    archiver: Optional["RawArchiver"] = None

    def __init__(self, endpoint: Optional[str] = None, **kwargs: Any):
        if endpoint:
            self.endpoint = endpoint
        for key, value in kwargs.items():
            if hasattr(self, key):
                setattr(self, key, value)
        # Auto-wiring: if no archiver is set yet and an archive directory
        # is configured, create one. This way every adapter archives
        # automatically in both prod paths (ingest loop + CLI), without
        # having to maintain the wiring at each call site.
        if self.archiver is None:
            from app.config import settings
            from app.ingest.raw_archive import RawArchiver
            if settings.raw_archive_dir:
                self.archiver = RawArchiver(settings.raw_archive_dir)

    async def fetch(self) -> Any:
        """
        HTTP fetch of the source data. Returns raw bytes/str.
        Uses httpx with the configured timeout.

        No longer @abstractmethod — concrete adapters can inherit this
        implementation or override it (e.g. BfS with its own
        httpx call, StukFmi inherits directly).
        """
        async with httpx.AsyncClient(timeout=self.timeout_sec) as client:
            response = await client.get(self.endpoint)
            response.raise_for_status()
            return response.text

    @abstractmethod
    def parse(self, raw: Any) -> List[Any]:
        """
        Parses the raw data into a list of raw measurements.
        Source-specific (GeoJSON, XML/GML, CSV, REST JSON).

        For XML sources: use defusedxml instead of xml.etree.ElementTree
        to prevent XML bombs and XXE attacks.
        """
        ...

    @abstractmethod
    def normalize(self, raw_measurement: Any) -> MeasurementCreate:
        """
        Normalizes a raw measurement to MeasurementCreate.
        - rohwert and roheinheit are preserved
        - wert_usvh is calculated
        - qualitaetsflag is set
        """
        ...

    def normalize_additional(self, raw_measurement: Any) -> List[MeasurementCreate]:
        """
        Optional additional measurements from the same raw row.

        Default: empty list. Called by run() after normalize().
        Adapters can override this if a row holds more than the main measurement
        from normalize(). EPA RadNet does not use it: its CPM channels go to the
        table epa_cpm. All additional measurements also pass through
        validate() and are appended to results.
        """
        return []

    def extract_stations(self, parsed: List[Any]) -> List[StationCreate]:
        """
        Extracts unique stations from the parsed raw data.

        Default: empty list (new
        adapters implement this method). The stations returned here
        are passed to the resolver in run(); the resolver returns
        station_key -> id, which is entered into the measurements.

        Implementations must deduplicate stations (same
        station_key only once) so that the resolver works reliably.
        """
        return []

    def validate(self, normalized: MeasurementCreate) -> MeasurementCreate:
        """
        Plausibility check. Returns the normalized measurement
        or sets qualitaetsflag to rejected_*.

        Implemented rules:
        - negative value -> rejected_negative
        - empty/missing timestamp -> stale
        - future timestamp (tolerance 5 minutes) -> rejected_future_ts
        - invalid timestamp -> stale
        - outlier: wert_usvh > ABSOLUTE_OUTLIER_THRESHOLD_USVH (50 µSv/h)
          -> rejected_outlier (natural background radiation < 1
          µSv/h; sentinel/device errors are flagged, not deleted.)

        Note: rejected_zero_coord (coordinates 0/0) is not checked here (yet).
        Coordinate validation takes place at station level,
        when the station is assigned.
        """
        # Negative value
        if normalized.rohwert < 0:
            normalized.qualitaetsflag = "rejected_negative"

        # Empty or missing timestamp — no date available for the check.
        # 'stale' is the most fitting flag from the enum, because
        # without a timestamp the age of the measurement cannot be determined.
        if not normalized.zeitstempel or not normalized.zeitstempel.strip():
            normalized.qualitaetsflag = "stale"
            return normalized

        # Future timestamp (tolerance: 5 minutes)
        try:
            ts = datetime.fromisoformat(normalized.zeitstempel.replace("Z", "+00:00"))
            # Treat naive timestamps without offset as UTC so that the
            # comparison with the aware 'now' does not end in a TypeError.
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            now = datetime.now(timezone.utc)
            tolerance_seconds = 300  # 5 minutes
            ts_diff = (ts - now).total_seconds()
            if ts_diff > tolerance_seconds:
                normalized.qualitaetsflag = "rejected_future_ts"
        except (ValueError, AttributeError, TypeError):
            # ValueError: invalid ISO format
            # AttributeError: zeitstempel is None (should be caught above)
            # TypeError: ts - now with incompatible types (safety net)
            normalized.qualitaetsflag = "stale"

        # Outlier: wert_usvh > 50 µSv/h (threshold lowered 2026-12-24,
        # previously 1000 — natural background radiation < 1 µSv/h, sentinel and
        # device error values above 50 µSv/h are flagged, not deleted.)
        # Only check if a normalized value is present (CPM has
        # wert_usvh=None and is not checked here).
        from app.ingest.plausibility import ABSOLUTE_OUTLIER_THRESHOLD_USVH

        if (
            normalized.wert_usvh is not None
            and normalized.wert_usvh > ABSOLUTE_OUTLIER_THRESHOLD_USVH
        ):
            normalized.qualitaetsflag = "rejected_outlier"

        return normalized

    def fuer_archiv(self, raw: Any) -> Any:
        """Raw response as it may be archived. Trim sources containing personal data."""
        return raw

    async def run(self) -> List[MeasurementCreate]:
        """
        Orchestrator: fetch -> parse -> extract_stations -> normalize
        -> validate -> resolve station_id.

        If a resolver is set, the extracted stations are
        upserted and the returned IDs are entered into the measurements
        (via station_key). Without a resolver, station_id stays None
        (tests without DB).

        Returns the list of validated MeasurementCreate.
        """
        raw = await self.fetch()
        # Archive the raw response (append-only) before it is parsed.
        # Write errors do not block the ingest (see RawArchiver).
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

        # Extract + resolve stations if a resolver is present.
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

            # Additional measurements from the same raw row
            for extra in self.normalize_additional(raw_m):
                extra_validated = self.validate(extra)
                if key2id and extra_validated.station_key:
                    sid = key2id.get(extra_validated.station_key)
                    if sid is not None:
                        extra_validated.station_id = sid
                results.append(extra_validated)

        return results
