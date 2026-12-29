/**
 * API client for RadiationAtlas.
 *
 * In dev mode (import.meta.env.DEV) it returns schema-compliant fixtures
 * (src/api/dev-fixtures.ts), because the backend provides no data
 * without a live DB. In production (vite build → DEV=false) it calls the real
 * FastAPI under /api/v1.
 *
 * Endpoints:
 *   GET /api/v1/health, /sources, /stations, /stations/:id, /measurements
 *   GET /api/v1/map/stations   Map dataset: all stations in one fetch
 *   GET /api/v1/map/history    Daily medians of the last 30 days (?station_id=)
 *
 * Per station:
 *   GET /api/v1/stations/:id/baseline      → Baseline
 *   GET /api/v1/stations/:id/classification → Classification
 *
 * In dev mode the client methods return the matching fixtures.
 */

import {
  fixtureBaselines,
  fixtureClassifications,
  fixtureMeasurements,
  fixtureMessreihe,
  fixtureSources,
  fixtureStations,
} from "./dev-fixtures";
import type {
  Baseline,
  Classification,
  Measurement,
  Source,
  Station,
} from "./types";
import { entpacken, type KarteAntwort, type KartenStation, type KarteVerlauf } from "../karte/daten";

const API_BASE = "/api/v1";
const DEV = import.meta.env.DEV;

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`);
  if (!res.ok) {
    throw new ApiError(res.status, `API ${res.status}: ${path}`);
  }
  return (await res.json()) as T;
}

// Delayed fixture response (simulates latency realistically enough for UI loading).
function fixture<T>(data: T): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(data), 80));
}

// ── TTL cache ─────────────────────────────────────────
//
// In-memory cache for stable read calls: when the map is loaded repeatedly
// (navigating back to the map, changing filters without a data change), the
// data is served from memory instead of calling the API every time. Composes
// cleanly with the HTTP cache (Cache-Control header of the API): client cache
// miss → browser cache → origin. TTLs are chosen so that data (hourly ingest)
// does not become noticeably outdated.
//
// In DEV (fixtures) we do NOT cache — fixture latency is constant, and tests
// should stay deterministic.

interface CacheEntry<T> {
  data: T;
  expires: number;
}

const _cache = new Map<string, CacheEntry<unknown>>();

/** Remembers the `fetcher()` result for `ttlMs` ms under `key`. On a miss/expired TTL
 *  it is called again. If the same key is running in parallel → dedup via a pending promise. */
const _pending = new Map<string, Promise<unknown>>();

function withCache<T>(key: string, ttlMs: number, fetcher: () => Promise<T>): Promise<T> {
  const now = Date.now();
  const hit = _cache.get(key);
  if (hit && hit.expires > now) {
    return Promise.resolve(hit.data as T);
  }
  // Dedup: parallel calls for the same key share one request.
  const pending = _pending.get(key);
  if (pending) return pending as Promise<T>;
  const p = fetcher().then((data) => {
    _cache.set(key, { data, expires: Date.now() + ttlMs });
    _pending.delete(key);
    return data;
  });
  _pending.set(key, p);
  // On error: clean up the pending entry, cache untouched (errors are not cached).
  p.catch(() => _pending.delete(key));
  return p as Promise<T>;
}

/** Clears the in-memory cache (e.g. irrelevant after a language/filter change,
 *  but useful for tests or "refresh data"). */
export function clearApiCache(): void {
  _cache.clear();
}

const TTL_LONG = 5 * 60 * 1000; // 5 min: stable lists/aggregations

// --- Endpoints ---

export function getHealth(): Promise<{ status: string; version: string }> {
  if (DEV) return fixture({ status: "ok", version: "0.2.0-dev" });
  return getJson("/health");
}

export function getSources(): Promise<Source[]> {
  if (DEV) return fixture(fixtureSources);
  return withCache("sources", TTL_LONG, () => getJson<Source[]>("/sources"));
}

export function getStations(params?: {
  source_id?: string;
  aktiv?: boolean;
  limit?: number;
  offset?: number;
}): Promise<Station[]> {
  if (DEV) {
    let result = fixtureStations;
    if (params?.source_id) result = result.filter((s) => s.source_id === params.source_id);
    if (params?.aktiv !== undefined) result = result.filter((s) => s.aktiv === params.aktiv);
    const off = params?.offset ?? 0;
    const lim = params?.limit ?? 100;
    return fixture(result.slice(off, off + lim));
  }
  const qs = new URLSearchParams();
  if (params?.source_id) qs.set("source_id", params.source_id);
  if (params?.aktiv !== undefined) qs.set("aktiv", String(params.aktiv));
  if (params?.limit !== undefined) qs.set("limit", String(params.limit));
  if (params?.offset !== undefined) qs.set("offset", String(params.offset));
  const q = qs.toString();
  return getJson(`/stations${q ? `?${q}` : ""}`);
}

export function getStation(id: number): Promise<Station> {
  if (DEV) {
    const s = fixtureStations.find((x) => x.id === id);
    if (s) return fixture(s);
    return devKarteStation(id).then((k) => ({
      id: k.id, source_id: k.source_id, name: k.name, lat: k.lat, lon: k.lon, hoehe: null, aktiv: true,
      erste_messung: null, letzte_messung: null, station_typ: null, bestaetigt: k.bestaetigt,
    }));
  }
  return getJson(`/stations/${id}`);
}

export function getMeasurements(params?: {
  station_id?: number;
  source_id?: string;
  limit?: number;
  offset?: number;
}): Promise<Measurement[]> {
  if (DEV) {
    // For one station_id: 30-day measurement series (for the chart).
    if (params?.station_id !== undefined) {
      const id = params.station_id;
      if (fixtureStations.some((x) => x.id === id)) return fixture(fixtureMessreihe(id));
      return devMessreihe(id);
    }
    return fixture(fixtureMeasurements);
  }
  const qs = new URLSearchParams();
  if (params?.station_id !== undefined) qs.set("station_id", String(params.station_id));
  if (params?.source_id) qs.set("source_id", params.source_id);
  if (params?.limit !== undefined) qs.set("limit", String(params.limit));
  if (params?.offset !== undefined) qs.set("offset", String(params.offset));
  const q = qs.toString();
  return getJson(`/measurements${q ? `?${q}` : ""}`);
}

export function getStationBaseline(stationId: number): Promise<Baseline> {
  if (DEV) {
    const b = fixtureBaselines.find((x) => x.station_id === stationId);
    if (b) return fixture(b);
    return devKarteStation(stationId).then((k) => ({
      station_id: k.id, median_30d: k.median, mad_30d: null, berechnet_am: new Date(k.zeit * 1000).toISOString(), n_werte: k.nWerte,
    }));
  }
  return getJson(`/stations/${stationId}/baseline`);
}

export function getStationClassification(stationId: number): Promise<Classification> {
  if (DEV) {
    const c = fixtureClassifications.find((x) => x.station_id === stationId);
    if (c) return fixture(c);
    return devKarteStation(stationId).then((k) => ({
      station_id: k.id, messung_id: null, einstufung: k.einstufung, median_30d: k.median, mad_30d: null, n_werte: k.nWerte,
    }));
  }
  return getJson(`/stations/${stationId}/classification`);
}

/**
 * Paginates over a list endpoint until all records are loaded.
 * Uses limit=1000 (API maximum for stations/measurements) and stops
 * as soon as a page returns fewer than limit.
 * `fetch` is the parameterized API function (limit/offset).
 */
async function fetchAll<T>(
  fetch: (params: { limit: number; offset: number }) => Promise<T[]>,
): Promise<T[]> {
  const PAGE = 1000;
  let offset = 0;
  const acc: T[] = [];
  // Safety limit (10 pages of 1000 = 10,000 — educational project).
  for (let i = 0; i < 10; i++) {
    const page = await fetch({ limit: PAGE, offset });
    acc.push(...page);
    if (page.length < PAGE) break;
    offset += PAGE;
  }
  return acc;
}

/** Loads ALL stations (paginated) — needed so that every region shows markers.
 *  Cached (5 min): repeated map loading is served from memory. */
export function getStationsAll(): Promise<Station[]> {
  if (DEV) return fixture(fixtureStations);
  return withCache("stations:all", TTL_LONG, () => fetchAll((p) => getStations(p)));
}

/** Loads ALL measurements (paginated) — legacy: only needed for the detail page
 *  now. The map uses its own endpoints (1 request instead of N pages).
 *  Cached (5 min). */
export function getMeasurementsAll(): Promise<Measurement[]> {
  if (DEV) return fixture(fixtureMeasurements);
  return withCache("measurements:all", TTL_LONG, () => fetchAll((p) => getMeasurements(p)));
}

// --- Map ---

/** Map dataset in one fetch (cached for 5 min). */
export function getKarteStationen(): Promise<KartenStation[]> {
  if (DEV) return devKarte().then((k) => entpacken(k.stationen));
  return withCache("karte:stationen", TTL_LONG, () => getJson<KarteAntwort>("/map/stations").then(entpacken));
}

/** Map row of a station; null if it has no value in 30 days. */
export async function getKarteStation(id: number): Promise<KartenStation | null> {
  if (DEV) return (await getKarteStationen()).find((s) => s.id === id) ?? null;
  return withCache(`karte:station:${id}`, TTL_LONG, async () =>
    entpacken(await getJson<KarteAntwort>(`/map/stations?station_id=${id}`)).find((s) => s.id === id) ?? null,
  );
}

/** Daily medians of the last 30 days: all stations or just one. */
export function getKarteVerlauf(stationId?: number): Promise<KarteVerlauf> {
  if (DEV) return devKarte().then((k) => k.verlauf);
  if (stationId === undefined) {
    return withCache("karte:verlauf", TTL_LONG, () => getJson<KarteVerlauf>("/map/history"));
  }
  return withCache(`karte:verlauf:${stationId}`, TTL_LONG, () =>
    getJson<KarteVerlauf>(`/map/history?station_id=${stationId}`),
  );
}

/** Reference time for the time filter. In DEV, the date of the sample data. */
export function karteJetzt(stationen: KartenStation[]): number {
  if (!DEV) return Date.now();
  return 1000 * stationen.reduce((m, s) => Math.max(m, s.zeit), 0);
}

// DEV: made-up sample data, not real readings.
async function devKarte(): Promise<{ stationen: KarteAntwort; verlauf: KarteVerlauf }> {
  const [stationen, verlauf] = await Promise.all([
    import("./fixtures/karte_stationen_beispiel.json"),
    import("./fixtures/karte_verlauf_beispiel.json"),
  ]);
  return {
    stationen: stationen.default as unknown as KarteAntwort,
    verlauf: verlauf.default as unknown as KarteVerlauf,
  };
}

async function devKarteStation(id: number): Promise<KartenStation> {
  const s = await getKarteStation(id);
  if (!s) throw new ApiError(404, `Station ${id} nicht gefunden`);
  return s;
}

/** Daily medians as a measurement series, sorted descending like the real API. */
async function devMessreihe(id: number): Promise<Measurement[]> {
  const [s, { verlauf }] = await Promise.all([devKarteStation(id), devKarte()]);
  const zeile = (zeit: number, wert: number, n: number): Measurement => ({
    id: n, station_id: id, zeitstempel: new Date(zeit).toISOString(), rohwert: wert,
    roheinheit: s.cpm ? "cpm" : "µSv/h", wert_usvh: s.cpm ? null : wert, einheit_usvh: s.cpm ? null : "µSv/h",
    qualitaetsflag: s.cpm ? "cpm_relative" : "raw_ok", messgroesse: null, source_id: s.source_id,
    ingest_run_id: null, devicetype_id: null,
  });
  const start = Date.parse(`${verlauf.start}T00:00:00Z`);
  const tage = (verlauf.werte[id] ?? []).flatMap((w, i) => (w === null ? [] : [zeile(start + i * 864e5, w, i)]));
  return [...tage, ...(s.wert === null ? [] : [zeile(s.zeit * 1000, s.wert, 99)])].reverse();
}
