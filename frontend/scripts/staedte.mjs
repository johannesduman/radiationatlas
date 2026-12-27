/**
 * Builds public/staedte.json from public/orte/*.json (GeoNames, CC BY 4.0) for
 * readable station names with technical identifiers (Health Canada, STUK, Safecast).
 *
 * Contains all places in CA and FI with at least 1,000 inhabitants and all cities
 * worldwide with at least 50,000 inhabitants as a compact array [en, de|0, lat, lon].
 */
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const ORTE_DIR = join(import.meta.dirname, "../public/orte");
const ZIEL = join(import.meta.dirname, "../public/staedte.json");

const gesehen = new Set();
const zeilen = [];

for (const datei of readdirSync(ORTE_DIR).sort()) {
  if (!datei.endsWith(".json") || datei === "regionen.json") continue;
  const eintraege = JSON.parse(readFileSync(join(ORTE_DIR, datei), "utf8"));
  for (const [en, de, , cc, , lat, lon, pop] of eintraege) {
    if (!((cc === "CA" || cc === "FI") && pop >= 1000) && pop < 50_000) continue;
    const rLat = Math.round(lat * 100) / 100;
    const rLon = Math.round(lon * 100) / 100;
    const key = `${en}|${rLat}|${rLon}`;
    if (gesehen.has(key)) continue;
    gesehen.add(key);
    zeilen.push([en, de && de !== en ? de : 0, rLat, rLon]);
  }
}

writeFileSync(ZIEL, JSON.stringify(zeilen));
console.log(`staedte.json: ${zeilen.length} Orte geschrieben (${ZIEL})`);
