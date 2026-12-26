import { describe, expect, it } from "vitest";
import daten from "../api/fixtures/karte_stationen_beispiel.json";
import { station } from "../test/station";
import { entpacken, type KarteAntwort } from "./daten";
import { PUNKTE_AB_ZOOM, sechsecke } from "./sechsecke";

const stufe = (fc: ReturnType<typeof sechsecke>, n: number) => fc.features.filter((f) => f.properties.stufe === n);

describe("sechsecke", () => {
  const beispiel = entpacken(daten as unknown as KarteAntwort);
  const fc = sechsecke(beispiel, "veraenderung");

  it("zählt jede Station in jeder Stufe genau einmal", () => {
    for (let s = 0; s < PUNKTE_AB_ZOOM; s++) {
      expect(stufe(fc, s).reduce((n, f) => n + f.properties.n, 0)).toBe(beispiel.length);
    }
  });

  it("jede Station liegt im Umkreis ihres Sechsecks (Einzelstationen)", () => {
    const nachId = new Map(beispiel.map((s) => [s.id, s]));
    for (const f of fc.features) {
      if (f.properties.id === undefined) continue;
      const s = nachId.get(f.properties.id)!;
      const lons = f.geometry.coordinates[0].map((p) => p[0]);
      const lats = f.geometry.coordinates[0].map((p) => p[1]);
      expect(s.lon).toBeGreaterThanOrEqual(Math.min(...lons) - 1e-6);
      expect(s.lon).toBeLessThanOrEqual(Math.max(...lons) + 1e-6);
      expect(s.lat).toBeGreaterThanOrEqual(Math.min(...lats) - 1e-6);
      expect(s.lat).toBeLessThanOrEqual(Math.max(...lats) + 1e-6);
    }
  });

  it("id nur bei genau einer Station; Ringe geschlossen mit sechs Ecken", () => {
    for (const f of fc.features) {
      expect(f.properties.id !== undefined).toBe(f.properties.n === 1);
      const ring = f.geometry.coordinates[0];
      expect(ring).toHaveLength(7);
      expect(ring[6]).toEqual(ring[0]);
    }
  });

  it("Farbe ist der Median, eine auffällige Station markiert das Sechseck", () => {
    const [f] = stufe(
      sechsecke(
        [station({ id: 1, wert: 0.1 }), station({ id: 2, wert: 0.11 }), station({ id: 3, wert: 0.3, einstufung: "stark_erhoeht" })],
        "veraenderung",
      ),
      0,
    );
    expect(f.properties.n).toBe(3);
    expect(f.properties.v).toBeCloseTo(10);
    expect(f.properties.auffaellig).toBe(true);
  });

  it("blendet CPM-Stationen in der Ansicht µSv/h aus", () => {
    const cpm = station({ id: 1, cpm: true, wert: 30 });
    expect(sechsecke([cpm], "messwert").features).toEqual([]);
    const gemischt = stufe(sechsecke([cpm, station({ id: 2, wert: 0.2 })], "messwert"), 0)[0].properties;
    expect(gemischt).toMatchObject({ n: 1, v: 0.2 });
  });

  it("leere Eingabe ergibt keine Sechsecke", () => {
    expect(sechsecke([], "messwert").features).toEqual([]);
  });
});
