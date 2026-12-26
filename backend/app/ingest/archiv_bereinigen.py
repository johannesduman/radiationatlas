"""
Einmalig: entfernt ``user_id`` aus den archivierten Safecast-Antworten.

    python -m app.ingest.archiv_bereinigen               # nur zaehlen
    python -m app.ingest.archiv_bereinigen --schreiben   # Dateien ersetzen

Vor ``--schreiben`` das Archiv sichern. Jede Datei wird erst vollstaendig neu
geschrieben und dann ersetzt; ein Abbruch hinterlaesst keine halbe Datei.
"""

import argparse
import gzip
import json
import os
from pathlib import Path

from app.adapters.safecast import ohne_nutzernummer
from app.config import settings


def bereinigen(root: Path, schreiben: bool) -> dict[str, int]:
    zahl = {"dateien": 0, "betroffen": 0, "ersetzt": 0, "nicht_lesbar": 0}
    for pfad in sorted((root / "safecast").rglob("*.gz")):
        zahl["dateien"] += 1
        try:
            alt = json.loads(gzip.decompress(pfad.read_bytes()))
        except (OSError, EOFError, ValueError):
            zahl["nicht_lesbar"] += 1
            print(f"nicht lesbar: {pfad}")
            continue
        neu = ohne_nutzernummer(alt)
        if neu == alt:
            continue
        zahl["betroffen"] += 1
        if schreiben:
            tmp = pfad.with_suffix(".tmp")
            tmp.write_bytes(gzip.compress(json.dumps(neu, ensure_ascii=False).encode("utf-8")))
            os.replace(tmp, pfad)
            zahl["ersetzt"] += 1
    return zahl


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--schreiben", action="store_true", help="Dateien wirklich ersetzen")
    print(bereinigen(Path(settings.raw_archive_dir), p.parse_args().schreiben))
