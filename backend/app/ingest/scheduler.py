"""
IngestScheduler — manages multiple adapters and runs them periodically.

Core logic:
- Retry with a configurable number of retries (initial attempt + retries)
- Circuit breaker per adapter (closed -> open -> half-open)
- IngestRunRecord log via an interchangeable recorder interface

The periodic loop runs in app/main.py. This module provides the testable
core logic: run_once() for a single run and tick() for one time step
across all adapters.

Note on backoff: retries follow each other immediately, there is no
backoff.
"""

import logging
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

import httpx
from sqlalchemy.orm import Session

from app.adapters.base import BaseAdapter
from app.config import settings
from app.ingest.persister import MeasurementPersister
from app.ingest.station_resolver import DbStationResolver
from app.schemas.ingest_run import IngestRunRecord

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Clock — injectable so that tests do not need real time
# ---------------------------------------------------------------------------

def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# Type alias: a callable that returns datetime.now(timezone.utc).
NowCallable = Callable[[], datetime]


# ---------------------------------------------------------------------------
# Quality flag helper — counts only valid (non-rejected) measurements
# ---------------------------------------------------------------------------

def _ist_verworfen(qualitaetsflag: Optional[str]) -> bool:
    """
    True if qualitaetsflag starts with 'rejected_' or is 'stale'.
    Rejected measurements are stored but do not count as 'new'.

    Enum values:
    - rejected_negative, rejected_zero_coord, rejected_future_ts,
      rejected_outlier  →  everything starting with 'rejected_'
    - stale             →  value older than the threshold
    """
    if qualitaetsflag is None:
        return False
    return qualitaetsflag.startswith("rejected_") or qualitaetsflag == "stale"


# ---------------------------------------------------------------------------
# Recorder interface
# ---------------------------------------------------------------------------

class IngestRunRecorder(ABC):
    """
    Interface for logging an IngestRunRecord.

    Default: LoggingRecorder (structured to the log + in-memory list).
    Other implementations can write to the PostGIS table ingest_runs.
    """

    @abstractmethod
    def record(self, run: IngestRunRecord) -> None:
        """Accepts a completed run."""
        ...


class InMemoryRecorder(IngestRunRecorder):
    """Collects all records in a list — useful for tests."""

    def __init__(self) -> None:
        self.runs: List[IngestRunRecord] = []

    def record(self, run: IngestRunRecord) -> None:
        self.runs.append(run)


class LoggingRecorder(InMemoryRecorder):
    """
    Writes structured log lines and keeps an in-memory list.
    Default when there is no DB persister.
    Inherits from InMemoryRecorder — overrides record() only to
    additionally emit the log line.
    """

    def record(self, run: IngestRunRecord) -> None:
        super().record(run)
        logger.info(
            "ingest_run source=%s status=%s neu=%d aktualisiert=%d "
            "uebersprungen=%d fehler=%s",
            run.source_id,
            run.status,
            run.anzahl_neu,
            run.anzahl_aktualisiert,
            getattr(run, "anzahl_uebersprungen", 0),
            run.fehler,
        )


# ---------------------------------------------------------------------------
# Circuit breaker state per adapter
# ---------------------------------------------------------------------------

class _BreakerState:
    """
    State of the circuit breaker for a single adapter.

    States:
    - closed: normal operation, errors are counted.
    - open: adapter is paused, fetch is not called.
    - half-open: a single trial run after the cooldown; on success -> closed,
      on failure -> open.

    threshold=0 means: breaker disabled. It never opens, regardless of
    the number of consecutive errors. Useful as a fallback when
    circuit breaking is not wanted.
    """

    def __init__(self, threshold: int, cooldown_sec: float) -> None:
        self.threshold = threshold
        self.cooldown_sec = cooldown_sec
        self.consecutive_failures: int = 0
        self.state: str = "closed"  # closed | open | half-open
        self.opened_at: Optional[datetime] = None

    def record_success(self) -> None:
        self.consecutive_failures = 0
        self.state = "closed"
        self.opened_at = None

    def record_failure(self, now: datetime) -> None:
        self.consecutive_failures += 1
        # threshold=0 → breaker disabled: never open.
        if self.threshold <= 0:
            return
        if self.consecutive_failures >= self.threshold:
            self.state = "open"
            self.opened_at = now

    def should_attempt(self, now: datetime) -> bool:
        """
        Checks whether a fetch attempt is allowed.
        - closed: always yes.
        - open: only if the cooldown has elapsed (then half-open).
        - half-open: yes (the one trial run).
        """
        if self.state == "closed":
            return True
        if self.state == "half-open":
            return True
        # state == "open"
        if self.opened_at is None:
            return False
        elapsed = (now - self.opened_at).total_seconds()
        if elapsed >= self.cooldown_sec:
            self.state = "half-open"
            return True
        return False


# ---------------------------------------------------------------------------
# Scheduler
# ---------------------------------------------------------------------------

class IngestScheduler:
    """
    Manages multiple adapters and runs them with retry, circuit breaker and
    run logging.

    Parameters:
        recorder: IngestRunRecorder implementation (default: LoggingRecorder).
        now: injectable clock (Callable[[], datetime]), default: datetime.now(utc).
        retry: global default for the number of ADDITIONAL retries (can be
               overridden per adapter). Total attempts = retry + 1.
        circuit_breaker_threshold: global default (can be overridden per
               adapter). 0 = breaker disabled.
        cooldown_sec: global default for the circuit breaker cooldown in
               seconds (can be overridden per adapter).
    """

    def __init__(
        self,
        recorder: Optional[IngestRunRecorder] = None,
        now: Optional[NowCallable] = None,
        retry: Optional[int] = None,
        circuit_breaker_threshold: Optional[int] = None,
        cooldown_sec: float = 60.0,
        persister: Optional[MeasurementPersister] = None,
    ) -> None:
        self.recorder = recorder or LoggingRecorder()
        self.now = now or _utcnow
        self.default_retry = retry if retry is not None else settings.adapter_default_retry
        self.default_threshold = (
            circuit_breaker_threshold
            if circuit_breaker_threshold is not None
            else settings.adapter_circuit_breaker_threshold
        )
        self.default_cooldown_sec = cooldown_sec
        # optional DB persistence. Without a persister, run_once
        # counts only non-rejected measurements (test compatibility).
        # With a persister, a session is opened per run, a
        # DbStationResolver is set on the adapter, and persist+commit is
        # executed at the end (real new/updated counters).
        self.persister = persister

        self._adapters: Dict[str, BaseAdapter] = {}
        self._breakers: Dict[str, _BreakerState] = {}
        self._last_run: Dict[str, datetime] = {}

    # -- Adapter registration ------------------------------------------------

    def register(self, adapter: BaseAdapter) -> None:
        """
        Adds an adapter and initializes the circuit breaker.
        Overwrites existing adapters with the same source_id.
        """
        self._adapters[adapter.source_id] = adapter
        threshold = getattr(
            adapter, "circuit_breaker_threshold", self.default_threshold
        )
        cooldown = getattr(adapter, "cooldown_sec", self.default_cooldown_sec)
        self._breakers[adapter.source_id] = _BreakerState(
            threshold=threshold, cooldown_sec=cooldown
        )
        self._last_run[adapter.source_id] = datetime.min.replace(tzinfo=timezone.utc)

    @property
    def adapters(self) -> Dict[str, BaseAdapter]:
        return dict(self._adapters)

    # -- Retry logic ---------------------------------------------------------

    def _get_retry_count(self, adapter: BaseAdapter) -> int:
        """
        Number of ADDITIONAL retries for this adapter.
        Total attempts = _get_retry_count(adapter) + 1 (the initial attempt).
        """
        return getattr(adapter, "retry", self.default_retry)

    async def _run_with_retry(
        self, adapter: BaseAdapter, total_attempts: int
    ) -> tuple[List[Any], Optional[str], bool, Optional[int]]:
        """
        Runs adapter.run() with up to total_attempts attempts.

        total_attempts = retry + 1 (at least 1).
        Returns: (measurements, fehler_text, is_timeout, http_status).
        On success: (results, None, False, None).
        On persistent failure: ([], fehler_text, is_timeout, http_status).
        """
        last_error: Optional[str] = None
        is_timeout = False
        http_status: Optional[int] = None

        for attempt in range(1, total_attempts + 1):
            try:
                results = await adapter.run()
                return results, None, False, None
            except httpx.TimeoutException as exc:
                last_error = f"Timeout: {exc}"
                is_timeout = True
                http_status = None
                logger.warning(
                    "Adapter %s Versuch %d/%d: Timeout",
                    adapter.source_id,
                    attempt,
                    total_attempts,
                )
            except httpx.HTTPStatusError as exc:
                last_error = f"HTTP {exc.response.status_code}: {exc}"
                is_timeout = False
                http_status = exc.response.status_code
                logger.warning(
                    "Adapter %s Versuch %d/%d: HTTP-Fehler %s",
                    adapter.source_id,
                    attempt,
                    total_attempts,
                    http_status,
                )
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                is_timeout = False
                http_status = None
                logger.warning(
                    "Adapter %s Versuch %d/%d: %s",
                    adapter.source_id,
                    attempt,
                    total_attempts,
                    last_error,
                )

            # No backoff and no sleep here — tests use the
            # injectable clock and expect no waiting time.

        return [], last_error, is_timeout, http_status

    # -- Single run -----------------------------------------------------------

    async def run_once(self, adapter: BaseAdapter) -> IngestRunRecord:
        """
        Executes a single run for the given adapter.
        Takes circuit breaker and retry into account and logs the run.
        """
        sid = adapter.source_id
        started = self.now()

        # Check circuit breaker
        breaker = self._breakers.get(sid)
        if breaker is None:
            # Adapter not registered — register temporarily
            self.register(adapter)
            breaker = self._breakers[sid]

        if not breaker.should_attempt(started):
            # Adapter is paused (open)
            run = IngestRunRecord(
                source_id=sid,
                gestartet_am=started,
                beendet_am=self.now(),
                status="paused",
                fehler="Circuit breaker open",
            )
            self.recorder.record(run)
            return run

        # Start run
        # retry = number of ADDITIONAL retries; total = retry + 1 (at least 1).
        retry = self._get_retry_count(adapter)
        total_attempts = max(1, retry + 1)
        run = IngestRunRecord(
            source_id=sid,
            gestartet_am=started,
            status="laufend",
        )

        # if a persister is configured, open one DB session per run
        # and equip the adapter with a DbStationResolver (shared session)
        # so that stations + measurements land in one transaction.
        session: Optional[Session] = None
        original_resolver = adapter.resolver
        if self.persister is not None:
            session = self.persister.open_session()
            if not isinstance(original_resolver, DbStationResolver):
                adapter.resolver = DbStationResolver(session)

        try:
            measurements, fehler, is_timeout, http_status = (
                await self._run_with_retry(adapter, total_attempts)
            )
        except Exception as exc:
            # Unexpected error outside the retry logic
            if session is not None:
                session.rollback()
                session.close()
            run.beendet_am = self.now()
            run.status = "fehlgeschlagen"
            run.fehler = f"Unerwartet: {type(exc).__name__}: {exc}"
            self.recorder.record(run)
            breaker.record_failure(self.now())
            return run
        finally:
            # Restore the resolver (do not bind the adapter to the session permanently).
            adapter.resolver = original_resolver

        finished = self.now()

        if fehler is not None:
            # All attempts failed
            if session is not None:
                session.rollback()
                session.close()
            run.beendet_am = finished
            run.status = "timeout" if is_timeout else "fehlgeschlagen"
            run.fehler = fehler
            run.timeout = is_timeout
            run.http_status = http_status
            breaker.record_failure(finished)
        else:
            run.status = "erfolgreich"
            if self.persister is not None and session is not None:
                # Real persistence: stations were already created in run() via
                # DbStationResolver (shared session). Now write measurements
                # + IngestRun and fill the real new/updated counters.
                try:
                    run = self.persister.persist(sid, run, measurements, session)
                    breaker.record_success()
                except Exception as exc:
                    session.rollback()
                    run.status = "fehlgeschlagen"
                    run.fehler = f"Persist fehlgeschlagen: {type(exc).__name__}: {exc}"
                    # Otherwise invisible: the IngestRun is rolled back as well.
                    logger.warning("Adapter %s: %s", sid, run.fehler[:500])
                    breaker.record_failure(self.now())
                finally:
                    session.close()
            else:
                # Without a persister (tests): count only non-rejected measurements.
                # Rejected measurements are stored but are not considered
                # successfully imported.
                run.anzahl_neu = sum(
                    1 for m in measurements
                    if not _ist_verworfen(getattr(m, "qualitaetsflag", None))
                )
                breaker.record_success()
            run.beendet_am = self.now()

        self._last_run[sid] = run.beendet_am or finished
        self.recorder.record(run)
        return run

    # -- Tick: check all adapters ---------------------------------------------

    async def tick(self) -> List[IngestRunRecord]:
        """
        One time step: checks for each registered adapter whether a run
        is due (interval elapsed) and executes it if so.

        The interval check uses self.now() — injectable in tests.
        Returns the list of IngestRunRecords created.
        """
        results: List[IngestRunRecord] = []
        current_time = self.now()

        for sid, adapter in self._adapters.items():
            last = self._last_run.get(sid, datetime.min.replace(tzinfo=timezone.utc))
            intervall = getattr(adapter, "intervall_sec", settings.adapter_default_intervall_sec)
            elapsed = (current_time - last).total_seconds()

            if elapsed >= intervall:
                run = await self.run_once(adapter)
                results.append(run)

        return results
