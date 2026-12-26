"""
Tests für das Rohdaten-Archiv.

RawArchiver schreibt jede Quell-Antwort gzip-komprimiert + datumsstrukturiert.
BaseAdapter.run() archiviert automatisch, wenn ein Archiver gesetzt ist.

Diese Tests sind reine Unit-Tests (tmp_path, keine DB, kein Netzwerk).
"""

import gzip
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.adapters.base import BaseAdapter
from app.ingest.raw_archive import RawArchiver


# ── RawArchiver direkt ────────────────────────────────────────────────────────

def test_archive_json_str(tmp_path: Path):
    arch = RawArchiver(tmp_path)
    path = arch.archive("bfs_odl", '{"features": []}')
    assert path is not None
    assert path.exists()
    assert path.suffix == ".gz"
    assert path.name.endswith(".json.gz")
    body = gzip.decompress(path.read_bytes()).decode("utf-8")
    assert json.loads(body) == {"features": []}


def test_archive_bytes(tmp_path: Path):
    arch = RawArchiver(tmp_path)
    data = b"<xml>raw</xml>"
    path = arch.archive("stuk_fmi", data)
    assert path is not None and path.exists()
    assert path.name.endswith(".xml.gz")
    assert gzip.decompress(path.read_bytes()) == data


def test_archive_extension_detection(tmp_path: Path):
    arch = RawArchiver(tmp_path)
    assert arch.archive("a", '{"x":1}').name.endswith(".json.gz")
    assert arch.archive("a", "<root/>").name.endswith(".xml.gz")
    assert arch.archive("a", b"\x1f\x8bbin").name.endswith(".bin.gz")
    assert arch.archive("a", "id,val\n1,2").name.endswith(".bin.gz")


def test_archive_content_type_overrides_heuristic(tmp_path: Path):
    arch = RawArchiver(tmp_path)
    # bytes, die nicht mit { beginnen, aber content_type=json
    path = arch.archive("a", b"  {binary-ish}", content_type="application/json")
    assert path.name.endswith(".json.gz")


def test_archive_dated_subdir(tmp_path: Path):
    arch = RawArchiver(tmp_path)
    path = arch.archive("bfs_odl", "{}")
    # <root>/<source>/<YYYY-MM-DD>/<HHMMSS>Z_<source>.json.gz
    assert path.parent.parent.name == "bfs_odl"
    # Datum im Format YYYY-MM-DD (heute)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    assert path.parent.name == today


def test_archive_same_second_no_collision(tmp_path: Path):
    """Zwei Archive in derselben Sekunde → zweiter Dateiname bekommt Zähler."""
    arch = RawArchiver(tmp_path)
    p1 = arch.archive("a", "{}")
    p2 = arch.archive("a", "{}")
    assert p1 != p2
    assert p1.exists() and p2.exists()


def test_archive_path_traversal_safe(tmp_path: Path):
    """Bösartige source_id mit ../ darf nicht aus root ausbrechen."""
    arch = RawArchiver(tmp_path)
    path = arch.archive("../etc/passwd", "{}")
    assert path is not None
    # Nur alphanum/-/_ bleibt → "../etc/passwd" → "etcpasswd"
    assert ".." not in path.parts
    assert path.parent.parent == tmp_path / "etcpasswd"


def test_archive_empty_returns_none(tmp_path: Path):
    arch = RawArchiver(tmp_path)
    assert arch.archive("a", "") is None
    assert arch.archive("", "{}") is None


def test_archive_write_error_returns_none(tmp_path):
    """Schreibfehler (z. B. root nicht beschreibbar) → None, keine Exception."""
    arch = RawArchiver("/nonexistent_root_xyz/missing")
    assert arch.archive("a", "{}") is None


# ── Verdrahtung: BaseAdapter.run() archiviert ─────────────────────────────────

class _DummyAdapter(BaseAdapter):
    """Minimal-Adapter: fetch liefert festes JSON, parse/normalize trivial."""

    source_id = "dummy_src"

    async def fetch(self) -> str:
        return '{"values": [0.1, 0.2]}'

    def parse(self, raw):
        return [json.loads(raw)]

    def normalize(self, raw_measurement):
        from app.schemas.measurement import MeasurementCreate
        return MeasurementCreate(
            station_id=1,
            zeitstempel="2026-12-08T00:00:00Z",
            rohwert=0.1, roheinheit="µSv/h", wert_usvh=0.1,
            qualitaetsflag="raw_ok", source_id="dummy_src",
        )


@pytest.mark.asyncio
async def test_base_adapter_run_archives_raw(tmp_path: Path):
    """run() archiviert die Rohantwort, wenn ein archiver gesetzt ist."""
    adapter = _DummyAdapter()
    adapter.archiver = RawArchiver(tmp_path)
    results = await adapter.run()
    assert len(results) == 1
    # Genau eine Archivdatei entstanden, Inhalt = die fetch-Rohantwort.
    files = list(tmp_path.rglob("*.gz"))
    assert len(files) == 1
    body = gzip.decompress(files[0].read_bytes()).decode("utf-8")
    assert json.loads(body) == {"values": [0.1, 0.2]}


@pytest.mark.asyncio
async def test_base_adapter_run_without_archiver_noop(tmp_path: Path):
    """Ohne archiver schreibt run() nichts (Tests/DEV-Default)."""
    adapter = _DummyAdapter()
    adapter.archiver = None
    await adapter.run()
    assert list(tmp_path.rglob("*.gz")) == []


@pytest.mark.asyncio
async def test_base_adapter_archiver_failure_does_not_break_run(tmp_path: Path):
    """Schlägt das Archiv fehl, läuft der Ingest trotzdem weiter."""
    adapter = _DummyAdapter()
    adapter.archiver = RawArchiver("/nonexistent_root_xyz/missing")
    results = await adapter.run()
    assert len(results) == 1  # Ingest-Ergebnis unbeeinträchtigt


# ── Safecast ohne Nutzernummer ───────────────────────────────────────────────

SAFECAST = json.dumps([{"id": 1, "user_id": 77, "value": 30, "unit": "cpm"}])


def test_safecast_archiviert_ohne_nutzernummer(tmp_path: Path):
    import asyncio

    from app.adapters.safecast import SafecastAdapter

    class OhneNetz(SafecastAdapter):
        async def fetch(self):
            return SAFECAST

    adapter = OhneNetz()
    adapter.archiver = RawArchiver(tmp_path)
    assert len(asyncio.run(adapter.run())) == 1
    datei, = tmp_path.rglob("*.gz")
    assert json.loads(gzip.decompress(datei.read_bytes())) == [{"id": 1, "value": 30, "unit": "cpm"}]
    # Nicht lesbar: lieber gar nicht archivieren.
    assert adapter.fuer_archiv("user_id 77 <html>") is None


def test_archiv_bereinigen(tmp_path: Path):
    from app.ingest.archiv_bereinigen import bereinigen

    pfad = RawArchiver(tmp_path).archive("safecast", SAFECAST)
    fremd = RawArchiver(tmp_path).archive("bfs_odl", SAFECAST)
    assert bereinigen(tmp_path, schreiben=False)["betroffen"] == 1
    assert b"user_id" in gzip.decompress(pfad.read_bytes())
    assert bereinigen(tmp_path, schreiben=True)["ersetzt"] == 1
    assert b"user_id" not in gzip.decompress(pfad.read_bytes())
    assert b"user_id" in gzip.decompress(fremd.read_bytes())
    assert bereinigen(tmp_path, schreiben=True)["betroffen"] == 0
