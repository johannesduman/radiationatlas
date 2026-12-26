"""
IngestScheduler — verwaltet mehrere Adapter und fuehrt sie periodisch aus.

Kern-Logik:
- Retry mit konfigurierbarer Wiederholungszahl (Initialversuch + retries)
- Circuit Breaker pro Adapter (closed -> open -> half-open)
- IngestRunRecord-Protokoll ueber ein austauschbares Recorder-Interface

Echte periodische Ausfuehrung (asyncio.Task / Loop) kommt in einer spaeteren
Phase. Dieser Modul liefert die testbare Kern-Logik: run_once() fuer einen
einzelnen Lauf und tick() fuer einen Zeitschritt ueber alle Adapter.

Hinweis zum Backoff: exponentielles Backoff wird in der async-Loop der
spaeteren Phase angewendet (mit injizierbarem sleep-Callable). Hier in der
testbaren Kern-Logik findet kein echtes Warten statt.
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
# Clock — injizierbar, damit Tests keine reale Zeit brauchen
# ---------------------------------------------------------------------------

def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# Type-Alias: ein Callable, das datetime.now(timezone.utc) zurueckgibt.
NowCallable = Callable[[], datetime]


# ---------------------------------------------------------------------------
# Qualitaetsflag-Helfer — zaehlt nur gueltige (nicht-verworfene) Messungen
# ---------------------------------------------------------------------------

def _ist_verworfen(qualitaetsflag: Optional[str]) -> bool:
    """
    True wenn qualitaetsflag mit 'rejected_' beginnt oder 'stale' ist.
    Verworfene Messungen werden gespeichert, zaehlen aber nicht als 'neu'.

    Enum-Werte:
    - rejected_negative, rejected_zero_coord, rejected_future_ts,
      rejected_outlier  →  alles mit 'rejected_' beginnend
    - stale             →  Wert älter als Schwelle
    """
    if qualitaetsflag is None:
        return False
    return qualitaetsflag.startswith("rejected_") or qualitaetsflag == "stale"


# ---------------------------------------------------------------------------
# Recorder-Interface
# ---------------------------------------------------------------------------

class IngestRunRecorder(ABC):
    """
    Interface zum Protokollieren eines IngestRunRecord.

    Default: LoggingRecorder (strukturiert ins Log + in-memory Liste).
    DBRecorder schreibt direkt in die PostGIS-Tabelle ingest_runs.
    """

    @abstractmethod
    def record(self, run: IngestRunRecord) -> None:
        """Nimmt einen abgeschlossenen Lauf entgegen."""
        ...


class InMemoryRecorder(IngestRunRecorder):
    """Sammelt alle Records in einer Liste — nuetzlich fuer Tests."""

    def __init__(self) -> None:
        self.runs: List[IngestRunRecord] = []

    def record(self, run: IngestRunRecord) -> None:
        self.runs.append(run)


class LoggingRecorder(InMemoryRecorder):
    """
    Schreibt strukturierte Log-Zeilen und haelt eine in-memory Liste.
    Standard ohne DB-Persister.
    Erbt von InMemoryRecorder — ueberschreibt record() nur um die
    Log-Zeile ergaenzend auszugeben.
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
# Circuit-Breaker-Zustand pro Adapter
# ---------------------------------------------------------------------------

class _BreakerState:
    """
    Zustand des Circuit Breakers fuer einen einzelnen Adapter.

    Zustaende:
    - closed: normaler Betrieb, Fehler werden gezaehlt.
    - open: Adapter ist pausiert, fetch wird nicht aufgerufen.
    - half-open: ein einzelner Probelauf nach dem Cooldown; bei Erfolg -> closed,
      bei Misserfolg -> open.

    threshold=0 bedeutet: Breaker deaktiviert. Er oeffnet nie, unabhaengig
    der Anzahl aufeinanderfolgender Fehler. Nuetzlich als Fallback wenn
    Circuit Breaking nicht gewuenscht ist.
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
        # threshold=0 → Breaker deaktiviert: nie oeffnen.
        if self.threshold <= 0:
            return
        if self.consecutive_failures >= self.threshold:
            self.state = "open"
            self.opened_at = now

    def should_attempt(self, now: datetime) -> bool:
        """
        Pruft, ob ein Fetch-Versuch erlaubt ist.
        - closed: immer ja.
        - open: nur wenn Cooldown abgelaufen ist (dann half-open).
        - half-open: ja (der eine Probelauf).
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
    Verwaltet mehrere Adapter und fuehrt sie mit Retry, Circuit Breaker und
    Lauf-Protokollierung aus.

    Parameter:
        recorder: IngestRunRecorder-Implementierung (Default: LoggingRecorder).
        now: injizierbare Uhr (Callable[[], datetime]), Default: datetime.now(utc).
        retry: globaler Default fuer Anzahl ZUSATZLICHER Wiederholungen (kann
               pro Adapter ueberschrieben werden). Gesamtversuche = retry + 1.
        circuit_breaker_threshold: globaler Default (kann pro Adapter
               ueberschrieben werden). 0 = Breaker deaktiviert.
        cooldown_sec: globaler Default fuer Circuit-Breaker-Cooldown in
               Sekunden (kann pro Adapter ueberschrieben werden).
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
        # optionale DB-Persistenz. Ohne Persister zaehlt
        # run_once nur nicht-verworfene Messungen (Test-Kompatibilitaet).
        # Mit Persister wird pro Lauf eine Session geoeffnet, ein
        # DbStationResolver auf den Adapter gesetzt und am Ende persist+commit
        # ausgefuehrt (echte neu/aktualisiert-Zaehler).
        self.persister = persister

        self._adapters: Dict[str, BaseAdapter] = {}
        self._breakers: Dict[str, _BreakerState] = {}
        self._last_run: Dict[str, datetime] = {}

    # -- Adapter-Registrierung -----------------------------------------------

    def register(self, adapter: BaseAdapter) -> None:
        """
        Fuegt einen Adapter hinzu und initialisiert den Circuit Breaker.
        Ueberschreibt vorhandene Adapter mit gleicher source_id.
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

    # -- Retry-Logik ---------------------------------------------------------

    def _get_retry_count(self, adapter: BaseAdapter) -> int:
        """
        Anzahl ZUSATZLICHER Wiederholungen fuer diesen Adapter.
        Gesamtversuche = _get_retry_count(adapter) + 1 (der Initialversuch).
        """
        return getattr(adapter, "retry", self.default_retry)

    async def _run_with_retry(
        self, adapter: BaseAdapter, total_attempts: int
    ) -> tuple[List[Any], Optional[str], bool, Optional[int]]:
        """
        Fuehrt adapter.run() mit bis zu total_attempts Versuchen aus.

        total_attempts = retry + 1 (mindestens 1).
        Gibt zurueck: (measurements, fehler_text, is_timeout, http_status).
        Bei Erfolg: (results, None, False, None).
        Bei anhaltendem Fehler: ([], fehler_text, is_timeout, http_status).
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

            # Exponentielles Backoff wird in der async-Loop
            # angewendet. Hier kein sleep — Tests nutzen die injizierbare
            # Clock und erwarten keine Wartezeit.

        return [], last_error, is_timeout, http_status

    # -- Einzelner Lauf -------------------------------------------------------

    async def run_once(self, adapter: BaseAdapter) -> IngestRunRecord:
        """
        Fuehrt einen einzelnen Lauf fuer den gegebenen Adapter aus.
        Beruecksichtigt Circuit Breaker, Retry und protokolliert den Lauf.
        """
        sid = adapter.source_id
        started = self.now()

        # Circuit Breaker pruefen
        breaker = self._breakers.get(sid)
        if breaker is None:
            # Adapter nicht registriert — temporär registrieren
            self.register(adapter)
            breaker = self._breakers[sid]

        if not breaker.should_attempt(started):
            # Adapter ist pausiert (open)
            run = IngestRunRecord(
                source_id=sid,
                gestartet_am=started,
                beendet_am=self.now(),
                status="paused",
                fehler="Circuit breaker open",
            )
            self.recorder.record(run)
            return run

        # Lauf starten
        # retry = Anzahl ZUSATZLICHER Wiederholungen; Gesamt = retry + 1 (mind. 1).
        retry = self._get_retry_count(adapter)
        total_attempts = max(1, retry + 1)
        run = IngestRunRecord(
            source_id=sid,
            gestartet_am=started,
            status="laufend",
        )

        # bei konfiguriertem Persister pro Lauf eine DB-Session
        # oeffnen und den Adapter mit einem DbStationResolver (shared Session)
        # ausstatten, damit Stationen + Messungen in einer Transaktion landen.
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
            # Unerwarteter Fehler ausserhalb der Retry-Logik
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
            # Resolver wiederherstellen (Adapter nicht dauerhaft an Session binden).
            adapter.resolver = original_resolver

        finished = self.now()

        if fehler is not None:
            # Alle Versuche fehlgeschlagen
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
                # Echte Persistenz: Stationen wurden bereits im run() per
                # DbStationResolver angelegt (shared Session). Jetzt Messungen
                # + IngestRun schreiben, echten neu/aktualisiert-Zaehler fuellen.
                try:
                    run = self.persister.persist(sid, run, measurements, session)
                    breaker.record_success()
                except Exception as exc:
                    session.rollback()
                    run.status = "fehlgeschlagen"
                    run.fehler = f"Persist fehlgeschlagen: {type(exc).__name__}: {exc}"
                    # Sonst unsichtbar: der IngestRun wird mit zurueckgerollt.
                    logger.warning("Adapter %s: %s", sid, run.fehler[:500])
                    breaker.record_failure(self.now())
                finally:
                    session.close()
            else:
                # Ohne Persister (Tests): nur nicht-verworfene Messungen zaehlen.
                # Verworfene Messungen werden gespeichert, gelten aber nicht
                # als erfolgreich importiert.
                run.anzahl_neu = sum(
                    1 for m in measurements
                    if not _ist_verworfen(getattr(m, "qualitaetsflag", None))
                )
                breaker.record_success()
            run.beendet_am = self.now()

        self._last_run[sid] = run.beendet_am or finished
        self.recorder.record(run)
        return run

    # -- Tick: alle Adapter pruefen -------------------------------------------

    async def tick(self) -> List[IngestRunRecord]:
        """
        Ein Zeitschritt: prueft fuer jeden registrierten Adapter, ob ein Lauf
        faellig ist (Intervall abgelaufen), und fuehrt ihn ggf. aus.

        Die Intervall-Pruefung nutzt self.now() — in Tests injizierbar.
        Gibt die Liste der erzeugten IngestRunRecords zurueck.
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
