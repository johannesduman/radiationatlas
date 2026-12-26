"""
Rohdaten-Archiv — speichert jede empfangene Quellen-Antwort.

Jeder Adapter-Ruf von ``BaseAdapter.fetch()`` liefert die Original-Antwort
(JSON/XML/CSV/Bytes). ``RawArchiver.archive()`` schreibt sie gzip-komprimiert
und datumsstrukturiert auf die Platte:

    <root>/<source_id>/<YYYY-MM-DD>/<HHMMSS>Z_<source_id>.<ext>.gz

Append-only, keine Aufbewahrungsbegrenzung — so bleiben
die empfangenen Daten nachvollziehbar. Bei mehreren Abrufen derselben
Sekunde wird ein Zähler angehängt (Kollisionsschutz).

Schreibfehler (volle Platte, Berechtigungen) werden geloggt und NICHT
weitergereicht: ein Archivierungsproblem darf den Ingest nicht blockieren
(die normalisierten Messungen sind das Primärziel; das Archiv ist Bonus).
"""

import gzip
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Union

logger = logging.getLogger(__name__)

# Rohdaten-Typ: httpx liefert str (Text) oder bytes (z. B. EPA Zip-Binär).
RawData = Union[str, bytes]


class RawArchiver:
    """Schreibt Quell-Rohantworten datumsstrukturiert + gzip-komprimiert weg."""

    def __init__(self, root: Union[str, Path]) -> None:
        self.root = Path(root)

    @staticmethod
    def _detect_ext(raw: RawData, content_type: Optional[str]) -> str:
        """Erkennt das Format am ersten Zeichen / am Content-Type."""
        if content_type:
            ct = content_type.lower()
            if "json" in ct:
                return "json"
            if "xml" in ct:
                return "xml"
            if "csv" in ct:
                return "csv"
            if "html" in ct:
                return "html"
        # Am ersten Nicht-Whitespace-Zeichen erkennen.
        peek = b""
        if isinstance(raw, str):
            peek = raw.lstrip()[:1].encode("utf-8", "ignore")
        elif isinstance(raw, (bytes, bytearray)):
            stripped = raw.lstrip()[:1]
            peek = bytes(stripped)
        if peek in (b"{", b"["):
            return "json"
        if peek == b"<":
            return "xml"
        return "bin"

    def archive(
        self,
        source_id: str,
        raw: RawData,
        content_type: Optional[str] = None,
    ) -> Optional[Path]:
        """
        Archiviert ``raw`` und gibt den Pfad zurück (oder None bei Fehler).

        ``source_id`` wird als Verzeichnisname verwendet — nur sichere
        Zeichen (Bindestrich/Unterstrich/Alphanumerik) erlaubt, um Path
        Traversal zu verhindern.
        """
        if not source_id or not raw:
            return None
        # Path-Traversal-Schutz: source_id ist FK aus sources.id, aber
        # defensiv prüfen (keine ../ oder Slashes).
        safe = "".join(c for c in source_id if c.isalnum() or c in "-_")
        if not safe:
            safe = "unknown"

        data: bytes
        if isinstance(raw, str):
            data = raw.encode("utf-8")
        elif isinstance(raw, (bytes, bytearray)):
            data = bytes(raw)
        else:
            logger.warning("RawArchiver: unbekannter Datentyp %s für %s",
                           type(raw).__name__, source_id)
            return None

        ext = self._detect_ext(raw, content_type)
        now = datetime.now(timezone.utc)
        date_dir = self.root / safe / now.strftime("%Y-%m-%d")
        fname_base = f"{now.strftime('%H%M%S')}Z_{safe}.{ext}.gz"

        try:
            date_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            logger.warning("RawArchiver: Verzeichnis %s nicht anlegbar: %s",
                           date_dir, exc)
            return None

        # Kollisionsschutz: mehrere Abrufe in derselben Sekunde → Zähler.
        path = date_dir / fname_base
        counter = 1
        while path.exists():
            path = date_dir / f"{now.strftime('%H%M%S')}Z_{safe}_{counter}.{ext}.gz"
            counter += 1

        try:
            with gzip.open(path, "wb", compresslevel=6) as fh:
                fh.write(data)
        except OSError as exc:
            logger.warning("RawArchiver: Schreiben nach %s fehlgeschlagen: %s",
                           path, exc)
            return None

        logger.info("RawArchiver: %s archiviert (%d Bytes → %s)",
                    source_id, len(data), path.name)
        return path
