"""
Tests fuer den IngestScheduler.

FakeAdapter: konfigurierbar (fail_n_times dann success, immer fail, Timeout).
Zaehlt fetch-Aufrufe. Keine Live-Netzwerkaufrufe.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, List
from unittest.mock import AsyncMock

import httpx
import pytest

from app.adapters.base import BaseAdapter
from app.ingest.scheduler import (
    InMemoryRecorder,
    IngestScheduler,
    LoggingRecorder,
    _ist_verworfen,
)
from app.schemas.ingest_run import IngestRunRecord
from app.schemas.measurement import MeasurementCreate


# ---------------------------------------------------------------------------
# FakeAdapter
# ---------------------------------------------------------------------------

class FakeAdapter(BaseAdapter):
    """
    Konfigurierbarer Test-Adapter.

    Modi:
    - fail_n_times=N: die ersten N fetch()-Aufrufe werfen eine Exception,
      danach Erfolg.
    - always_fail=True: jeder fetch()-Aufruf wirft eine Exception.
    - always_timeout=True: jeder fetch()-Aufruf wirft httpx.TimeoutException.
    - rejected_count=N: die ersten N normalisierten Messungen bekommen
      qualitaetsflag='rejected_negative', der Rest 'raw_ok'.
    """

    source_id: str = "fake"
    endpoint: str = "http://fake.example"
    intervall_sec: int = 0  # Immer faellig fuer Tests
    timeout_sec: int = 5
    retry: int = 3
    circuit_breaker_threshold: int = 5

    def __init__(
        self,
        source_id: str = "fake",
        fail_n_times: int = 0,
        always_fail: bool = False,
        always_timeout: bool = False,
        measurements: int = 3,
        rejected_count: int = 0,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self.source_id = source_id
        self.fail_n_times = fail_n_times
        self.always_fail = always_fail
        self.always_timeout = always_timeout
        self._fetch_count = 0
        self._measurement_count = measurements
        self._rejected_count = rejected_count
        self._normalize_counter = 0

    @property
    def fetch_count(self) -> int:
        return self._fetch_count

    async def fetch(self) -> Any:
        self._fetch_count += 1

        if self.always_timeout:
            raise httpx.TimeoutException("Simulierter Timeout")

        if self.always_fail:
            response = httpx.Response(status_code=500, request=httpx.Request("GET", self.endpoint))
            raise httpx.HTTPStatusError("Simulierter HTTP-Fehler", request=response.request, response=response)

        if self._fetch_count <= self.fail_n_times:
            response = httpx.Response(status_code=503, request=httpx.Request("GET", self.endpoint))
            raise httpx.HTTPStatusError(
                f"Voruebergehender Fehler (Versuch {self._fetch_count})",
                request=response.request,
                response=response,
            )

        return "fake_raw_data"

    def parse(self, raw: Any) -> List[Any]:
        return list(range(self._measurement_count))

    def normalize(self, raw_measurement: Any) -> MeasurementCreate:
        self._normalize_counter += 1
        if self._normalize_counter <= self._rejected_count:
            flag = "rejected_negative"
        else:
            flag = "raw_ok"
        return MeasurementCreate(
            station_id=1,
            zeitstempel="2026-01-01T00:00:00Z",
            rohwert=0.1,
            roheinheit="µSv/h",
            wert_usvh=0.1,
            qualitaetsflag=flag,
            source_id=self.source_id,
        )


# ---------------------------------------------------------------------------
# Hilfsfunktion: injizierbare Uhr
# ---------------------------------------------------------------------------

class FakeClock:
    """Injizierbare Uhr fuer Tests — keine echte Zeit noetig."""

    def __init__(self, start: datetime | None = None) -> None:
        self._current = start or datetime(2026, 6, 1, 12, 0, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self._current

    def advance(self, seconds: float) -> None:
        self._current += timedelta(seconds=seconds)


# ---------------------------------------------------------------------------
# Tests: Retry
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_retry_fail_then_success():
    """
    fail 2x dann success, retry=3 (4 Versuche moeglich) -> Lauf erfolgreich,
    fetch wurde 3x gerufen (Erfolg beim 3. Versuch), status=ok.
    """
    recorder = InMemoryRecorder()
    clock = FakeClock()
    scheduler = IngestScheduler(recorder=recorder, now=clock)

    adapter = FakeAdapter(source_id="bfs_test", fail_n_times=2, retry=3, measurements=5)
    scheduler.register(adapter)

    run = await scheduler.run_once(adapter)

    assert adapter.fetch_count == 3, f"Erwartet 3 fetch-Aufrufe, erhielt {adapter.fetch_count}"
    assert run.status == "erfolgreich"
    assert run.anzahl_neu == 5
    assert run.fehler is None
    assert run.timeout is False
    assert run.source_id == "bfs_test"
    assert run.gestartet_am is not None
    assert run.beendet_am is not None

    # Recorder hat genau einen Record
    assert len(recorder.runs) == 1
    assert recorder.runs[0].status == "erfolgreich"


@pytest.mark.asyncio
async def test_retry_always_fail():
    """
    Immer fail, retry=3 (total_attempts=4) -> nach 4 Versuchen status=fehlgeschlagen,
    fehler-Text gesetzt, http_status=500.
    """
    recorder = InMemoryRecorder()
    clock = FakeClock()
    scheduler = IngestScheduler(recorder=recorder, now=clock)

    adapter = FakeAdapter(source_id="bfs_fail", always_fail=True, retry=3)
    scheduler.register(adapter)

    run = await scheduler.run_once(adapter)

    assert adapter.fetch_count == 4, f"Erwartet 4 fetch-Aufrufe, erhielt {adapter.fetch_count}"
    assert run.status == "fehlgeschlagen"
    assert run.fehler is not None
    assert "HTTP 500" in run.fehler
    assert run.http_status == 500
    assert run.timeout is False

    assert len(recorder.runs) == 1
    assert recorder.runs[0].status == "fehlgeschlagen"


@pytest.mark.asyncio
async def test_retry_timeout():
    """
    Immer Timeout, retry=2 (total_attempts=3) -> status=timeout, timeout=True.
    """
    recorder = InMemoryRecorder()
    clock = FakeClock()
    scheduler = IngestScheduler(recorder=recorder, now=clock)

    adapter = FakeAdapter(source_id="timeout_test", always_timeout=True, retry=2)
    scheduler.register(adapter)

    run = await scheduler.run_once(adapter)

    assert adapter.fetch_count == 3
    assert run.status == "timeout"
    assert run.timeout is True
    assert "Timeout" in run.fehler


@pytest.mark.asyncio
async def test_retry_zero_one_attempt():
    """
    retry=0 → genau 1 Versuch (der Initialversuch). Mindestens ein Versuch
    laeuft immer, auch ohne Wiederholungen.
    """
    recorder = InMemoryRecorder()
    clock = FakeClock()
    scheduler = IngestScheduler(recorder=recorder, now=clock)

    adapter = FakeAdapter(source_id="retry0_test", always_fail=True, retry=0)
    scheduler.register(adapter)

    run = await scheduler.run_once(adapter)

    assert adapter.fetch_count == 1, f"Erwartet 1 fetch-Aufruf, erhielt {adapter.fetch_count}"
    assert run.status == "fehlgeschlagen"
    assert run.fehler is not None


@pytest.mark.asyncio
async def test_retry_zero_success():
    """
    retry=0 mit Erfolg → genau 1 Versuch, status=ok.
    """
    recorder = InMemoryRecorder()
    clock = FakeClock()
    scheduler = IngestScheduler(recorder=recorder, now=clock)

    adapter = FakeAdapter(source_id="retry0_ok", retry=0, measurements=2)
    scheduler.register(adapter)

    run = await scheduler.run_once(adapter)

    assert adapter.fetch_count == 1
    assert run.status == "erfolgreich"
    assert run.anzahl_neu == 2


# ---------------------------------------------------------------------------
# Tests: Circuit Breaker
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_circuit_breaker_opens_after_threshold():
    """
    threshold=2, immer fail -> nach 2 fehlgeschlagenen Laeufen wird Adapter
    paused; weiterer Lauf versucht fetch nicht (fetch-Zaehler steigt nicht).
    """
    recorder = InMemoryRecorder()
    clock = FakeClock()
    scheduler = IngestScheduler(recorder=recorder, now=clock, circuit_breaker_threshold=2)

    # retry=0 → total_attempts=1 pro Lauf, damit fetch_count pro Lauf == 1
    adapter = FakeAdapter(source_id="breaker_test", always_fail=True, retry=0)
    adapter.circuit_breaker_threshold = 2
    scheduler.register(adapter)

    # Erster Lauf: 1 Versuch, fehlschlagen
    run1 = await scheduler.run_once(adapter)
    assert run1.status == "fehlgeschlagen"
    assert adapter.fetch_count == 1

    # Zweiter Lauf: 1 Versuch, fehlschlagen -> threshold erreicht -> open
    run2 = await scheduler.run_once(adapter)
    assert run2.status == "fehlgeschlagen"
    assert adapter.fetch_count == 2

    # Dritter Lauf: Circuit Breaker ist open -> paused, kein fetch
    run3 = await scheduler.run_once(adapter)
    assert run3.status == "paused"
    assert adapter.fetch_count == 2, "fetch-Zaehler darf nicht weiter steigen"
    assert "Circuit breaker open" in run3.fehler


@pytest.mark.asyncio
async def test_circuit_breaker_half_open_after_cooldown():
    """
    Nach dem Cooldown wird der Circuit Breaker half-open.
    Ein erfolgreicher Probelauf schliesst ihn wieder (closed).
    """
    recorder = InMemoryRecorder()
    clock = FakeClock()
    scheduler = IngestScheduler(recorder=recorder, now=clock, circuit_breaker_threshold=1)

    # retry=0 → total_attempts=1. fail_n_times=1: erster fetch failt,
    # zweiter gelingt.
    adapter = FakeAdapter(source_id="halfopen_test", fail_n_times=1, retry=0)
    adapter.circuit_breaker_threshold = 1
    scheduler.register(adapter)

    # Erster Lauf: 1 Versuch, fehlschlagen -> open
    run1 = await scheduler.run_once(adapter)
    assert run1.status == "fehlgeschlagen"
    assert adapter.fetch_count == 1

    # Zweiter Lauf sofort: paused (open, kein Cooldown abgelaufen)
    run2 = await scheduler.run_once(adapter)
    assert run2.status == "paused"
    assert adapter.fetch_count == 1

    # Cooldown abwarten (60 Sekunden)
    clock.advance(61)

    # Dritter Lauf: half-open, Erfolg -> closed
    run3 = await scheduler.run_once(adapter)
    assert run3.status == "erfolgreich"
    assert adapter.fetch_count == 2

    # Vierter Lauf: wieder normal (closed)
    run4 = await scheduler.run_once(adapter)
    assert run4.status == "erfolgreich"
    assert adapter.fetch_count == 3


@pytest.mark.asyncio
async def test_threshold_zero_breaker_disabled():
    """
    threshold=0 → Breaker deaktiviert. Adapter wird nie paused,
    unabhaengig der Anzahl aufeinanderfolgender Fehler.
    """
    recorder = InMemoryRecorder()
    clock = FakeClock()
    scheduler = IngestScheduler(
        recorder=recorder, now=clock, circuit_breaker_threshold=0
    )

    adapter = FakeAdapter(source_id="no_breaker", always_fail=True, retry=0)
    adapter.circuit_breaker_threshold = 0
    scheduler.register(adapter)

    # 5 Laufe — keiner darf pausiert werden
    for i in range(5):
        run = await scheduler.run_once(adapter)
        assert run.status == "fehlgeschlagen", f"Lauf {i+1} sollte fehlgeschlagen sein, nicht paused"
        assert run.fehler is not None

    assert adapter.fetch_count == 5
    # Kein einziger Lauf hat status=paused
    assert all(r.status == "fehlgeschlagen" for r in recorder.runs)


# ---------------------------------------------------------------------------
# Tests: anzahl_neu (MINOR G)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_anzahl_neu_excludes_rejected():
    """
    anzahl_neu zaehlt nur Messungen deren qualitaetsflag NICHT mit 'rejected_'
    beginnt und nicht 'stale' ist. Verworfene Messungen gelten nicht als neu.
    """
    recorder = InMemoryRecorder()
    clock = FakeClock()
    scheduler = IngestScheduler(recorder=recorder, now=clock)

    # 5 Messungen, davon 2 rejected (die ersten beiden)
    adapter = FakeAdapter(
        source_id="rejected_test", measurements=5, rejected_count=2, retry=0
    )
    scheduler.register(adapter)

    run = await scheduler.run_once(adapter)

    assert run.status == "erfolgreich"
    assert run.anzahl_neu == 3, (
        f"Erwartet 3 gueltige (5 total - 2 rejected), erhielt {run.anzahl_neu}"
    )


@pytest.mark.asyncio
async def test_anzahl_neu_all_rejected():
    """
    Wenn alle Messungen rejected sind → anzahl_neu = 0, status = ok.
    """
    recorder = InMemoryRecorder()
    clock = FakeClock()
    scheduler = IngestScheduler(recorder=recorder, now=clock)

    adapter = FakeAdapter(
        source_id="all_rejected", measurements=3, rejected_count=3, retry=0
    )
    scheduler.register(adapter)

    run = await scheduler.run_once(adapter)

    assert run.status == "erfolgreich"
    assert run.anzahl_neu == 0


def test_ist_verworfen():
    """
    _ist_verworfen erkennt rejected_* und stale korrekt.
    """
    assert _ist_verworfen("rejected_negative") is True
    assert _ist_verworfen("rejected_zero_coord") is True
    assert _ist_verworfen("rejected_future_ts") is True
    assert _ist_verworfen("rejected_outlier") is True
    assert _ist_verworfen("stale") is True
    assert _ist_verworfen("raw_ok") is False
    assert _ist_verworfen("converted_from_nSvh") is False
    assert _ist_verworfen("converted_from_nGyh") is False
    assert _ist_verworfen("cpm_relative") is False
    assert _ist_verworfen(None) is False


# ---------------------------------------------------------------------------
# Tests: Recorder / IngestRunRecord
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_ingest_run_recorded_in_memory():
    """
    IngestRun-Records werden an einen InMemoryRecorder geliefert.
    Felder plausibel.
    """
    recorder = InMemoryRecorder()
    clock = FakeClock()
    scheduler = IngestScheduler(recorder=recorder, now=clock)

    adapter = FakeAdapter(source_id="recorder_test", measurements=7, retry=1)
    scheduler.register(adapter)

    await scheduler.run_once(adapter)

    assert len(recorder.runs) == 1
    record = recorder.runs[0]

    assert record.source_id == "recorder_test"
    assert record.status == "erfolgreich"
    assert record.anzahl_neu == 7
    assert record.anzahl_aktualisiert == 0
    assert record.fehler is None
    assert record.timeout is False
    assert record.http_status is None
    assert record.gestartet_am is not None
    assert record.beendet_am is not None
    assert record.beendet_am >= record.gestartet_am


@pytest.mark.asyncio
async def test_multiple_runs_recorded():
    """
    Mehrere Laeufe erzeugen mehrere Records im Recorder.
    """
    recorder = InMemoryRecorder()
    clock = FakeClock()
    scheduler = IngestScheduler(recorder=recorder, now=clock)

    adapter = FakeAdapter(source_id="multi_test", retry=1)
    scheduler.register(adapter)

    await scheduler.run_once(adapter)
    await scheduler.run_once(adapter)
    await scheduler.run_once(adapter)

    assert len(recorder.runs) == 3
    for r in recorder.runs:
        assert r.source_id == "multi_test"
        assert r.status == "erfolgreich"


# ---------------------------------------------------------------------------
# Tests: tick()
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_tick_runs_due_adapters():
    """
    tick() fuehrt nur Adapter aus, deren Intervall abgelaufen ist.
    """
    recorder = InMemoryRecorder()
    clock = FakeClock()
    scheduler = IngestScheduler(recorder=recorder, now=clock)

    adapter_a = FakeAdapter(source_id="tick_a", retry=1)
    adapter_a.intervall_sec = 60
    scheduler.register(adapter_a)

    adapter_b = FakeAdapter(source_id="tick_b", retry=1)
    adapter_b.intervall_sec = 3600
    scheduler.register(adapter_b)

    # Erster tick: beide faellig (last_run ist minimal)
    results = await scheduler.tick()
    assert len(results) == 2

    # 30 Sekunden vergehen: keiner faellig
    clock.advance(30)
    results2 = await scheduler.tick()
    assert len(results2) == 0

    # 60 weitere Sekunden (insgesamt 90): adapter_a faellig, adapter_b nicht
    clock.advance(60)
    results3 = await scheduler.tick()
    assert len(results3) == 1
    assert results3[0].source_id == "tick_a"


# ---------------------------------------------------------------------------
# Tests: IngestRunRecord Pydantic-Modell
# ---------------------------------------------------------------------------

def test_ingest_run_record_model():
    """
    IngestRunRecord ist ein gueltiges Pydantic-Modell mit den erwarteten Feldern.
    """
    now = datetime.now(timezone.utc)
    record = IngestRunRecord(
        source_id="test",
        gestartet_am=now,
        beendet_am=now,
        status="erfolgreich",
        anzahl_neu=10,
        anzahl_aktualisiert=2,
        fehler=None,
        timeout=False,
        http_status=None,
    )

    assert record.source_id == "test"
    assert record.status == "erfolgreich"
    assert record.anzahl_neu == 10
    assert record.timeout is False


def test_ingest_run_record_defaults():
    """
    IngestRunRecord hat sinnvolle Defaults.
    """
    now = datetime.now(timezone.utc)
    record = IngestRunRecord(source_id="test", gestartet_am=now)

    assert record.status == "laufend"
    assert record.anzahl_neu == 0
    assert record.anzahl_aktualisiert == 0
    assert record.fehler is None
    assert record.timeout is False
    assert record.http_status is None
    assert record.beendet_am is None
