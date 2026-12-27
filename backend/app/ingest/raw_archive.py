"""
Raw data archive — stores every source response received.

Every adapter call of ``BaseAdapter.fetch()`` returns the original response
(JSON/XML/CSV/bytes). ``RawArchiver.archive()`` writes it to disk
gzip-compressed and structured by date:

    <root>/<source_id>/<YYYY-MM-DD>/<HHMMSS>Z_<source_id>.<ext>.gz

Append-only, no retention limit — this keeps
the received data traceable. If there are several fetches in the same
second, a counter is appended (collision protection).

Write errors (full disk, permissions) are logged and NOT
propagated: an archiving problem must not block the ingest
(the normalized measurements are the primary goal; the archive is a bonus).
"""

import gzip
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Union

logger = logging.getLogger(__name__)

# Raw data type: httpx returns str (text) or bytes (e.g. EPA zip binary).
RawData = Union[str, bytes]


class RawArchiver:
    """Writes raw source responses to disk, structured by date + gzip-compressed."""

    def __init__(self, root: Union[str, Path]) -> None:
        self.root = Path(root)

    @staticmethod
    def _detect_ext(raw: RawData, content_type: Optional[str]) -> str:
        """Detects the format from the first character / the content type."""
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
        # Detect from the first non-whitespace character.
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
        Archives ``raw`` and returns the path (or None on error).

        ``source_id`` is used as a directory name — only safe
        characters (hyphen/underscore/alphanumeric) are allowed, to prevent path
        traversal.
        """
        if not source_id or not raw:
            return None
        # Path traversal protection: source_id is an FK from sources.id, but
        # check defensively (no ../ or slashes).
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

        # Collision protection: several fetches in the same second → counter.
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
