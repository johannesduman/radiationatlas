/**
 * Tests für den TTL-Cache im PROD-Pfad.
 *
 * Im normalen client.test.ts ist import.meta.env.DEV true → Fixture-Stub,
 * Caching greift nicht. Hier stellen wir DEV auf false, mocken global fetch
 * und prüfen direkt: Dedup (parallele Calls teilen sich einen Request) und
 * Hit (wiederholter Call nach TTL-Frist schlägt im Speicher an, kein zweiter
 * fetch).
 *
 * Der API-Client liest `const DEV = import.meta.env.DEV` bei Modul-Eval;
 * daher laden wir das Modul hier erst NACH vi.stubEnv via dynamischem Import
 * und resetten es zwischen den Tests.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const URL_BASE = "/api/v1";

/** Stellt DEV=false, lädt das Modul frisch und liefert alle Exports. */
async function loadProdClient() {
  vi.resetModules();
  vi.stubEnv("DEV", false);
  // import.meta.env.DEV wird beim Modul-Eval gelesen — nach stubEnv importieren.
  return (await import("./client")) as typeof import("./client");
}

function mockFetchOnce(body: unknown, status = 200): ReturnType<typeof vi.fn> {
  const fn = vi.fn(async () => ({
    ok: status < 400,
    status,
    json: async () => body,
  })) as unknown as ReturnType<typeof vi.fn>;
  vi.stubGlobal("fetch", fn);
  return fn;
}

describe("API-Client TTL-Cache (PROD-Pfad)", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
    vi.resetModules();
  });

  it("ruft stabile Listen nur einmal ab und bedient Folge-Abrufe aus dem Cache", async () => {
    const mod = await loadProdClient();
    // clearApiCache für einen sauberen Start (vorherige Suite könnte Reste haben).
    mod.clearApiCache();
    const fetchMock = mockFetchOnce([{ id: "bfs_odl" }]);

    // Erster Abruf → 1 fetch.
    const p1 = mod.getSources();
    await vi.runAllTimersAsync();
    const r1 = await p1;
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(r1).toEqual([{ id: "bfs_odl" }]);

    // Zweiter Abruf innerhalb der TTL (5 min) → kein weiterer fetch.
    const r2 = await mod.getSources();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(r2).toEqual([{ id: "bfs_odl" }]);

    // Nach Ablauf der TTL → ein neuer fetch.
    vi.advanceTimersByTime(6 * 60 * 1000);
    fetchMock.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => [{ id: "stuk_fi" }],
    });
    const r3 = await mod.getSources();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(r3).toEqual([{ id: "stuk_fi" }]);
  });

  it("dedup: parallele Aufrufe desselben Keys teilen sich genau einen Request", async () => {
    const mod = await loadProdClient();
    mod.clearApiCache();
    const fetchMock = mockFetchOnce([{ id: "bfs_odl" }]);

    // Drei gleichzeitige Abrufe OHNE dazwischen zu await-en → sollen sich einen
    // Request teilen (Pending-Promise), nicht drei feuern.
    const p1 = mod.getSources();
    const p2 = mod.getSources();
    const p3 = mod.getSources();
    await vi.runAllTimersAsync();
    const [r1, r2, r3] = await Promise.all([p1, p2, p3]);

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(r1).toEqual(r2);
    expect(r2).toEqual(r3);
  });

  it("fehlerhafter Abruf cacht nicht und räumt das Pending auf", async () => {
    const mod = await loadProdClient();
    mod.clearApiCache();
    const fetchMock = vi.fn(async () => ({
      ok: false,
      status: 500,
      json: async () => ({ detail: "boom" }),
    })) as unknown as ReturnType<typeof vi.fn>;
    vi.stubGlobal("fetch", fetchMock);

    // Erster Abruf schlägt fehl.
    await expect(mod.getSources()).rejects.toBeTruthy();
    expect(fetchMock).toHaveBeenCalledTimes(1);

    // Sofortiger zweiter Versuch → kein gecachter Fehler, sondern neuer fetch.
    fetchMock.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => [{ id: "bfs_odl" }],
    });
    const r = await mod.getSources();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(r).toEqual([{ id: "bfs_odl" }]);
  });

  const KARTE = {
    felder: ["id", "lon", "lat", "name", "source_id", "zeit", "wert", "cpm", "bestaetigt", "median_30d", "n_werte", "einstufung"],
    stationen: [[7, 13.4, 52.5, "Berlin", "bfs_odl", 1798116300, 0.1, 0, 1, 0.09, 200, "normal"]],
  };

  it("Kartendatensatz: ein Abruf, entpackt und gecacht", async () => {
    const mod = await loadProdClient();
    mod.clearApiCache();
    const fetchMock = mockFetchOnce(KARTE);

    // Zwei gleichzeitige Aufrufe teilen sich eine Anfrage.
    const [a, b] = await Promise.all([mod.getKarteStationen(), mod.getKarteStationen()]);
    await mod.getKarteStationen();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(String(fetchMock.mock.calls[0][0])).toBe(`${URL_BASE}/map/stations`);
    expect(a).toEqual(b);
    expect(a[0]).toMatchObject({ id: 7, name: "Berlin", cpm: false, bestaetigt: true, median: 0.09, nWerte: 200 });

    vi.advanceTimersByTime(5 * 60 * 1000 + 1000);
    await mod.getKarteStationen();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("Verlauf: alle Stationen und einzelne Station haben eigene Pfade und Cache-Einträge", async () => {
    const mod = await loadProdClient();
    mod.clearApiCache();
    const fetchMock = mockFetchOnce({ start: "2026-11-25", tage: 30, werte: {} });

    await mod.getKarteVerlauf();
    await mod.getKarteVerlauf(7);
    await mod.getKarteVerlauf(8);
    await mod.getKarteVerlauf(7);
    await mod.getKarteVerlauf();
    expect(fetchMock.mock.calls.map((c) => String(c[0]))).toEqual([
      `${URL_BASE}/map/history`,
      `${URL_BASE}/map/history?station_id=7`,
      `${URL_BASE}/map/history?station_id=8`,
    ]);
  });
});
