import { describe, expect, it } from "vitest";
import type { KartenStation } from "./daten";
import { sechseckAbstand, wellenziele } from "./welle";

const station = (id: number, lon: number, lat: number): KartenStation => ({
  id, lon, lat, name: "S", source_id: "q", zeit: 0, wert: 0.1, cpm: false,
  bestaetigt: true, median: 0.1, nWerte: 10, einstufung: "normal" as KartenStation["einstufung"], status: "aktuell",
});
const stationen = [station(1, 10, 50), station(2, 140, 36)];

describe("wellenziele", () => {
  it("liefert je Sechseck der Zoomstufe ein Ziel mit Farbe", () => {
    const ziele = wellenziele(stationen, "veraenderung", "hell", { zoom: 1.5, punkt: (lon, lat) => [lon, lat] });
    expect(ziele).toHaveLength(2);
    expect(ziele[0].farbe).toMatch(/^rgb/);
    expect(ziele[0].r).toBeCloseTo(11 * Math.SQRT2);
  });

  it("lässt nicht sichtbare Stellen weg", () => {
    const p = { zoom: 1, punkt: (lon: number) => (lon > 100 ? null : ([0, 0] as [number, number])) };
    expect(wellenziele(stationen, "veraenderung", "hell", p)).toHaveLength(1);
  });

  it("ab den Einzelpunkten gibt es keine Welle", () => {
    expect(wellenziele(stationen, "veraenderung", "hell", { zoom: 6, punkt: () => [0, 0] })).toEqual([]);
  });
});

describe("sechseckAbstand", () => {
  it("misst bis zum Rand: Spitze oben ist der Radius, die Seite liegt näher", () => {
    expect(sechseckAbstand(0, -100)).toBeCloseTo(100);
    expect(sechseckAbstand(100 * Math.sqrt(3) / 2, 0)).toBeCloseTo(100);
  });
});
