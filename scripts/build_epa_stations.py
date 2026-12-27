"""Generates sources/epa_stations.csv (EPA RadNet station register).

Sources:
- Station list: https://www.epa.gov/radnet/radnet-csv-file-downloads
- Coordinates: US Census Gazetteer 2024 (Places, County Subdivisions) and USGS GNIS. Both are works of the US federal government.

EPA does not publish sensor locations ("Exact sampling location within a
city is historically unknown", https://www.epa.gov/enviro/radnet-search-user-guide).
The coordinates are the center points of the places, NOT the location of the instrument.

Usage: python3 scripts/build_epa_stations.py   (network required)
"""

import csv
import html
import io
import re
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

INDEX = "https://www.epa.gov/radnet/radnet-csv-file-downloads"
API = "https://radnet.epa.gov/cdx-radnet-rest/api/rest/csv"
GAZ = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_{}_national.zip"
GNIS = "https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/DomesticNames/DomesticNames_NM_Text.zip"
OUT = Path(__file__).resolve().parent.parent / "sources" / "epa_stations.csv"

# Names that do not match automatically: (state, EPA place) -> (file, Census/GNIS name)
SONDERFAELLE = {
    ("CA", "san bernardino county"): ("place", "San Bernardino city"),
    ("GA", "augusta"): ("place", "Augusta-Richmond County consolidated government (balance)"),
    ("HI", "honolulu"): ("place", "Urban Honolulu CDP"),
    ("ID", "boise"): ("place", "Boise City city"),
    ("KY", "lexington"): ("place", "Lexington-Fayette urban county"),
    ("NJ", "edison"): ("cousubs", "Edison township"),
    ("NM", "navajo lake"): ("gnis", "Navajo Lake"),
    ("NY", "nyc (eml)"): ("place", "New York city"),
    ("PR", "san juan"): ("place", "San Juan zona urbana"),
    ("TN", "nashville"): ("place", "Nashville-Davidson metropolitan government (balance)"),
}
SUFFIX = re.compile(
    r" (city and borough|city|town|village|CDP|borough|municipality|"
    r"urban county|unified government.*)( \(balance\))?$"
)


def lade(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return r.read()


def zeilen(url: str, delimiter: str) -> list[dict]:
    with zipfile.ZipFile(io.BytesIO(lade(url))) as z:
        name = next(n for n in z.namelist() if n.endswith(".txt"))
        text = z.read(name).decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    return [{k.strip(): (v or "").strip() for k, v in r.items()} for r in reader]


def norm(name: str) -> str:
    return name.lower().replace(".", "").replace("saint ", "st ").replace("fort ", "ft ").strip()


def location_name(pfad: str) -> str:
    """LOCATION_NAME exactly as in the EPA CSV (skip years without data)."""
    for jahr in (2026, 2025, 2024):
        text = lade(f"{API}/{jahr}/fixed/{pfad}").decode("utf-8-sig")
        row = next(csv.DictReader(io.StringIO(text)), None)
        if row:
            return row["LOCATION_NAME"].strip()
    raise RuntimeError(f"keine Daten fuer {pfad}")


def main() -> None:
    seite = lade(INDEX).decode("utf-8")
    pfade = sorted({
        html.unescape(p).strip()
        for p in re.findall(r'radnet\.epa\.gov/cdx-radnet-rest/api/rest/csv/\d{4}/fixed/([^"<]+)', seite)
    })
    daten = {k: zeilen(GAZ.format(k), "\t") for k in ("place", "cousubs")}
    daten["gnis"] = zeilen(GNIS, "|")
    orte: dict = {}
    for r in daten["place"]:
        orte.setdefault((r["USPS"], norm(SUFFIX.sub("", r["NAME"]))), []).append(r)

    out = []
    for pfad in pfade:
        pfad = pfad.replace(" ", "%20")
        staat, ort = urllib.parse.unquote(pfad).split("/", 1)
        staat = staat.upper()
        key = (staat, ort.lower())
        if key in SONDERFAELLE:
            datei, name = SONDERFAELLE[key]
            if datei == "gnis":
                treffer = [r for r in daten["gnis"] if r["feature_name"] == name and r["feature_class"] == "Reservoir"]
            else:
                treffer = [r for r in daten[datei] if r["USPS"] == staat and r["NAME"] == name]
        else:
            datei, treffer = "place", orte.get((staat, norm(ort)), [])
        if len(treffer) != 1:
            raise RuntimeError(f"{staat}/{ort}: {len(treffer)} Treffer")
        t = treffer[0]
        if datei == "gnis":
            lat, lon, quelle = t["prim_lat_dec"], t["prim_long_dec"], f"USGS GNIS: {name}"
        else:
            lat, lon = t["INTPTLAT"], t["INTPTLONG"]
            quelle = f"US Census Gazetteer 2024 ({datei}): {t['NAME']}"
        out.append({
            "location_name": location_name(pfad),
            "pfad": pfad,
            "lat": float(lat),
            "lon": float(lon),
            "genauigkeit": {"gnis": "gewaesser"}.get(datei, "ort"),
            "koordinaten_quelle": quelle,
        })

    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    print(f"{len(out)} Stationen -> {OUT}")


if __name__ == "__main__":
    main()
