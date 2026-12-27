import type { KartenStation } from "../karte/daten";

/** Test station with unremarkable defaults. */
export function station(teil: Partial<KartenStation> = {}): KartenStation {
  return {
    id: 1, lon: 10, lat: 50, name: "Teststation", source_id: "bfs_odl", zeit: 1_798_000_000, wert: 0.1,
    cpm: false, bestaetigt: true, median: 0.1, nWerte: 100, einstufung: "normal", status: "aktuell", ...teil,
  };
}
