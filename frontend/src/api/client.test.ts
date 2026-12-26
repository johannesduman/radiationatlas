/**
 * Tests für den API-Client (DEV-Modus = Fixture-Stub).
 *
 * Im Vitest-Umfeld ist import.meta.env.DEV true (Vite setzt es), daher
 * liefern alle Methoden die Fixture-Daten aus src/api/dev-fixtures.ts
 * mit einer kurzen Latenz (80 ms). Wir nutzen Fake-Timer, um deterministisch
 * zu testen, ohne echtes setTimeout abzuwarten.
 */
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import {
  ApiError,
  getHealth,
  getMeasurements,
  getSources,
  getStation,
  getStationBaseline,
  getStationClassification,
  getKarteStationen,
  getKarteVerlauf,
  getStations,
} from "./client";

describe("API-Client DEV-Stub", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("liefert 6 Quellen", async () => {
    const p = getSources();
    await vi.advanceTimersByTimeAsync(200);
    const sources = await p;
    expect(sources).toHaveLength(6);
    expect(sources.map((s) => s.id)).toContain("bfs_odl");
    expect(sources.map((s) => s.id)).toContain("safecast");
  });

  it("liefert 12 Stationen ungefiltert", async () => {
    const p = getStations();
    await vi.advanceTimersByTimeAsync(200);
    const stations = await p;
    expect(stations).toHaveLength(12);
  });

  it("filtert Stationen nach source_id", async () => {
    const p = getStations({ source_id: "bfs_odl" });
    await vi.advanceTimersByTimeAsync(200);
    const stations = await p;
    expect(stations).toHaveLength(3);
    expect(stations.every((s) => s.source_id === "bfs_odl")).toBe(true);
  });

  it("filtert Stationen nach aktiv-Flag", async () => {
    const p = getStations({ aktiv: true });
    await vi.advanceTimersByTimeAsync(200);
    const stations = await p;
    // Alle Fixture-Stationen sind aktiv.
    expect(stations).toHaveLength(12);
  });

  it("getStation liefert existierende Station (id 1 = Berlin-Mitte)", async () => {
    const p = getStation(1);
    await vi.advanceTimersByTimeAsync(200);
    const s = await p;
    expect(s.id).toBe(1);
    expect(s.name).toBe("Berlin-Mitte");
  });

  it("getStation wirft ApiError 404 bei unbekannter id", async () => {
    // getStation rejected synchron (kein setTimeout im 404-Zweig) — try/catch
    // vermeidet eine unhandled rejection aus doppeltem expect().rejects.
    let err: unknown = undefined;
    try {
      await getStation(999_999_999);
    } catch (e) {
      err = e;
    }
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).status).toBe(404);
  });

  it("getMeasurements(station_id) liefert 30-Tage-Messreihe", async () => {
    const p = getMeasurements({ station_id: 1 });
    await vi.advanceTimersByTimeAsync(200);
    const reihe = await p;
    expect(reihe).toHaveLength(30);
    // Letzter Punkt = echter aktueller Wert (Berlin 0,115 µSv/h).
    const last = reihe[reihe.length - 1];
    expect(last.station_id).toBe(1);
    expect(last.wert_usvh).toBe(0.115);
  });

  it("getMeasurements ohne station_id liefert die 12 aktuellen Messungen", async () => {
    const p = getMeasurements();
    await vi.advanceTimersByTimeAsync(200);
    const list = await p;
    expect(list).toHaveLength(12);
  });

  it("getStationClassification liefert Einstufung für Berlin (normal)", async () => {
    const p = getStationClassification(1);
    await vi.advanceTimersByTimeAsync(200);
    const c = await p;
    expect(c.station_id).toBe(1);
    expect(c.einstufung).toBe("normal");
  });

  it("getStationClassification: unbekannte Station ergibt 404 wie die echte API", async () => {
    await expect(getStationClassification(999_999_999)).rejects.toMatchObject({ status: 404 });
  });

  it("getStationBaseline liefert Median/MAD für Berlin", async () => {
    const p = getStationBaseline(1);
    await vi.advanceTimersByTimeAsync(200);
    const b = await p;
    expect(b.station_id).toBe(1);
    expect(b.median_30d).toBe(0.108);
    expect(b.mad_30d).toBe(0.012);
  });

  it("getHealth liefert ok-Status", async () => {
    const p = getHealth();
    await vi.advanceTimersByTimeAsync(200);
    const h = await p;
    expect(h.status).toBe("ok");
  });

  it("Kartendaten sind vollständig und passen zum Verlauf", async () => {
    vi.useRealTimers();
    const [stationen, verlauf] = await Promise.all([getKarteStationen(), getKarteVerlauf()]);
    expect(stationen.length).toBeGreaterThan(1000);
    expect(new Set(stationen.map((s) => s.id)).size).toBe(stationen.length);
    expect(stationen.every((s) => Number.isFinite(s.wert) && Number.isFinite(s.lon) && Number.isFinite(s.lat))).toBe(true);
    expect(Object.values(verlauf.werte).every((r) => r.length === verlauf.tage)).toBe(true);
  });
});
