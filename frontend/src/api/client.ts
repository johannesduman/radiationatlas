/**
 * API-Client für RadiationAtlas.
 *
 * Im Dev-Modus (import.meta.env.DEV) liefert er Schema-konforme Fixtures
 * (src/api/dev-fixtures.ts), weil das Backend ohne Live-DB keine
 * Daten liefert. In Produktion (vite build → DEV=false) ruft er die echte
 * FastAPI unter /api/v1 auf.
 *
 * Endpunkte:
 *   GET /api/v1/health, /sources, /stations, /stations/:id, /measurements
 *   GET /api/v1/map/stations   Kartendatensatz: alle Stationen in einem Abruf
 *   GET /api/v1/map/history    Tagesmediane der letzten 30 Tage (?station_id=)
 *
 * Je Station:
 *   GET /api/v1/stations/:id/baseline      → Baseline
 *   GET /api/v1/stations/:id/classification → Classification
 *
 * Die Client-Methoden liefern im Dev-Modus die passenden Fixtures.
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

// Verzögerte Fixture-Antwort (simuliert Latenz realistisch genug für UI-Loading).
function fixture<T>(data: T): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(data), 80));
}

// ── TTL-Cache ─────────────────────────────────────────
//
// In-Memory-Cache für stabile Lese-Abrufe: beim wiederholten Karten-Laden
// (Navigation zurück zur Karte, Filterwechsel ohne Datenwechsel) schlagen die
// Daten im Speicher an statt jedes Mal die API zu rufen. Componiert sauber
// mit dem HTTP-Cache (Cache-Control-Header der API): Client-Cache-Miss →
// Browser-Cache → Origin. TTLs sind so gewählt, dass Daten (stündlicher Ingest)
// nicht merklich veralten.
//
// In DEV (Fixtures) cachen wir NICHT — Fixture-Latenz ist konstant, und Tests
// sollen deterministisch bleiben.

interface CacheEntry<T> {
  data: T;
  expires: number;
}

const _cache = new Map<string, CacheEntry<unknown>>();

/** Merkt `fetcher()`-Ergebnis für `ttlMs` ms unter `key`. Bei Miss/TTL-abgelaufen
 *  wird neu gerufen. Läuft parallel derselbe Key → dedup über ein Pending-Promise. */
const _pending = new Map<string, Promise<unknown>>();

function withCache<T>(key: string, ttlMs: number, fetcher: () => Promise<T>): Promise<T> {
  const now = Date.now();
  const hit = _cache.get(key);
  if (hit && hit.expires > now) {
    return Promise.resolve(hit.data as T);
  }
  // Dedup: parallele Anrufe desselben Keys teilen sich einen Request.
  const pending = _pending.get(key);
  if (pending) return pending as Promise<T>;
  const p = fetcher().then((data) => {
    _cache.set(key, { data, expires: Date.now() + ttlMs });
    _pending.delete(key);
    return data;
  });
  _pending.set(key, p);
  // Bei Fehler: Pending-Eintrag aufräumen, Cache unangetastet (kein Fehl-Cache).
  p.catch(() => _pending.delete(key));
  return p as Promise<T>;
}

/** Leert den In-Memory-Cache (z. B. nach Sprache-/Filterwechsel irrelevant,
 *  aber nützlich für Tests oder „Daten aktualisieren"). */
export function clearApiCache(): void {
  _cache.clear();
}

const TTL_LONG = 5 * 60 * 1000; // 5 min: stabile Listen/Aggregationen

// --- Endpunkte ---

export function getHealth(): Promise<{ status: string; version: string }> {
  if (DEV) return fixture({ status: "ok", version: "0.1.0-dev" });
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
    // Für eine station_id: 30-Tage-Messreihe (für Diagramm).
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
 * Paginiert über einen Listen-Endpunkt, bis alle Datensätze geladen sind.
 * Nutzt limit=1000 (API-Maximum für stations/measurements) und hört auf,
 * sobald eine Seite weniger als limit zurückliefert.
 * `fetch` ist die parametrisierte API-Funktion (limit/offset).
 */
async function fetchAll<T>(
  fetch: (params: { limit: number; offset: number }) => Promise<T[]>,
): Promise<T[]> {
  const PAGE = 1000;
  let offset = 0;
  const acc: T[] = [];
  // Sicherheits-Begrenzung (10 Seiten à 1000 = 10 000 — Bildungsprojekt).
  for (let i = 0; i < 10; i++) {
    const page = await fetch({ limit: PAGE, offset });
    acc.push(...page);
    if (page.length < PAGE) break;
    offset += PAGE;
  }
  return acc;
}

/** Lädt ALLE Stationen (paginiert) — nötig, damit jede Region Marker zeigt.
 *  Gecacht (5 min): wiederholtes Karten-Laden schlägt im Speicher an. */
export function getStationsAll(): Promise<Station[]> {
  if (DEV) return fixture(fixtureStations);
  return withCache("stations:all", TTL_LONG, () => fetchAll((p) => getStations(p)));
}

/** Lädt ALLE Messungen (paginiert) — Legacy: nur noch für die Detailseite
 *  gebraucht. Die Karte nutzt getLatestMeasurements (1 Request statt N Seiten).
 *  Gecacht (5 min). */
export function getMeasurementsAll(): Promise<Measurement[]> {
  if (DEV) return fixture(fixtureMeasurements);
  return withCache("measurements:all", TTL_LONG, () => fetchAll((p) => getMeasurements(p)));
}

// --- Karte ---

/** Kartendatensatz in einem Abruf (5 min gecacht). */
export function getKarteStationen(): Promise<KartenStation[]> {
  if (DEV) return devKarte().then((k) => entpacken(k.stationen));
  return withCache("karte:stationen", TTL_LONG, () => getJson<KarteAntwort>("/map/stations").then(entpacken));
}

/** Kartenzeile einer Station; null, wenn sie in 30 Tagen keinen Wert hat. */
export async function getKarteStation(id: number): Promise<KartenStation | null> {
  if (DEV) return (await getKarteStationen()).find((s) => s.id === id) ?? null;
  return withCache(`karte:station:${id}`, TTL_LONG, async () =>
    entpacken(await getJson<KarteAntwort>(`/map/stations?station_id=${id}`)).find((s) => s.id === id) ?? null,
  );
}

/** Tagesmediane der letzten 30 Tage: alle Stationen oder nur eine. */
export function getKarteVerlauf(stationId?: number): Promise<KarteVerlauf> {
  if (DEV) return devKarte().then((k) => k.verlauf);
  if (stationId === undefined) {
    return withCache("karte:verlauf", TTL_LONG, () => getJson<KarteVerlauf>("/map/history"));
  }
  return withCache(`karte:verlauf:${stationId}`, TTL_LONG, () =>
    getJson<KarteVerlauf>(`/map/history?station_id=${stationId}`),
  );
}

/** Bezugszeit für den Zeitfilter. In DEV der Stand der Beispieldaten. */
export function karteJetzt(stationen: KartenStation[]): number {
  if (!DEV) return Date.now();
  return 1000 * stationen.reduce((m, s) => Math.max(m, s.zeit), 0);
}

// DEV: erfundene Beispieldaten, keine echten Messwerte.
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

/** Tagesmediane als Messreihe, absteigend sortiert wie die echte API. */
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
