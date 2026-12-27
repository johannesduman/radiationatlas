/**
 * Map data: types, unpacking, filters and key figures (without React and map).
 */
import type { Einstufung, Source } from "../api/types";
import type { Ansicht } from "./skala";

/** Response of GET /map/stations (backend/app/schemas/karte.py). */
export interface KarteAntwort {
  felder: string[];
  stationen: unknown[][];
}

/** Response of GET /map/history: daily medians, null = no value on this day. */
export interface KarteVerlauf {
  start: string;
  tage: number;
  werte: Record<string, (number | null)[]>;
}

export interface KartenStation {
  id: number;
  lon: number;
  lat: number;
  name: string;
  source_id: string;
  /** Measurement time in Unix seconds. */
  zeit: number;
  /** µSv/h, for cpm the count rate; also set when status="pruefung" (> 50 µSv/h). */
  wert: number | null;
  cpm: boolean;
  bestaetigt: boolean;
  median: number | null;
  nWerte: number;
  einstufung: Einstufung;
  status: StationsStatus;
}

/**
 * aktuell: color and classification apply. veraltet: last value older than the
 * source's deadline. pruefung: latest value above 50 µSv/h, not yet reviewed.
 */
export type StationsStatus = "aktuell" | "veraltet" | "pruefung";
const STATUS: StationsStatus[] = ["aktuell", "veraltet", "pruefung"];

/** From this many values on, the median counts as a reference (classification.py). */
export const MIN_WERTE = 7;

/** Unpacks the rows using the field names supplied with them. */
export function entpacken(antwort: KarteAntwort): KartenStation[] {
  const i = Object.fromEntries(antwort.felder.map((f, n) => [f, n]));
  return antwort.stationen.map((z) => ({
    id: z[i.id] as number,
    lon: z[i.lon] as number,
    lat: z[i.lat] as number,
    name: z[i.name] as string,
    source_id: z[i.source_id] as string,
    zeit: z[i.zeit] as number,
    wert: z[i.wert] as number | null,
    cpm: z[i.cpm] === 1,
    bestaetigt: z[i.bestaetigt] === 1,
    median: z[i.median_30d] as number | null,
    nWerte: z[i.n_werte] as number,
    einstufung: z[i.einstufung] as Einstufung,
    status: STATUS[(z[i.status] as number | undefined) ?? 0],
  }));
}

/** Deviation from the 30-day median in percent; null without a current value or a reliable reference. */
export function abweichung(s: Pick<KartenStation, "wert" | "median" | "nWerte" | "status">): number | null {
  if (s.status !== "aktuell" || s.wert === null) return null;
  if (s.median === null || s.median <= 0 || s.nWerte < MIN_WERTE) return null;
  return 100 * (s.wert / s.median - 1);
}

/** Value that determines the color. No current value, no color; CPM cannot be expressed in µSv/h. */
export function farbwert(s: KartenStation, ansicht: Ansicht): number | null {
  if (ansicht === "veraenderung") return abweichung(s);
  return s.cpm || s.status !== "aktuell" ? null : s.wert;
}

/** Anomalous = classified as clearly or strongly above the station's own median. */
export function istAuffaellig(s: Pick<KartenStation, "einstufung">): boolean {
  return s.einstufung === "deutlich_erhoeht" || s.einstufung === "stark_erhoeht";
}

/** Health Canada gives stations technical names only ("1000_10_43.8173_-79.0614"). */
export function stationsName(name: string): string {
  const m = /^\d+_\d+_(-?\d+\.\d+)_(-?\d+\.\d+)$/.exec(name);
  if (!m) return name;
  const grad = (w: string, plus: string, minus: string) =>
    `${Math.abs(Number(w)).toFixed(3)}° ${Number(w) < 0 ? minus : plus}`;
  return `${grad(m[1], "N", "S")}, ${grad(m[2], "E", "W")}`;
}

// --- Filters ---

export type EinheitFilter = "alle" | "usvh" | "cpm";
export type Zeitbereich = "24h" | "7t" | "30t";

export interface KartenFilter {
  quelle: string; // "alle" | source_id
  einheit: EinheitFilter;
  land: string; // "alle" | country code of the source
  zeit: Zeitbereich;
}

export const FILTER_LEER: KartenFilter = { quelle: "alle", einheit: "alle", land: "alle", zeit: "30t" };

const TAGE: Record<Zeitbereich, number> = { "24h": 1, "7t": 7, "30t": 30 };

export function filtern(
  stationen: KartenStation[],
  quellen: Source[],
  f: KartenFilter,
  jetztMs: number,
): KartenStation[] {
  const land = new Map(quellen.map((q) => [q.id, q.land]));
  const ab = jetztMs / 1000 - TAGE[f.zeit] * 86400;
  return stationen.filter(
    (s) =>
      s.zeit >= ab &&
      (f.quelle === "alle" || s.source_id === f.quelle) &&
      (f.land === "alle" || land.get(s.source_id) === f.land) &&
      (f.einheit === "alle" || s.cpm === (f.einheit === "cpm")),
  );
}

export function anzahlFilter(f: KartenFilter): number {
  return (Object.keys(FILTER_LEER) as (keyof KartenFilter)[]).filter((k) => f[k] !== FILTER_LEER[k]).length;
}

/**
 * State of the stations on one day of the history. Stations without a value on
 * that day are missing. The classification only applies to the current value and
 * is dropped.
 */
export function standAmTag(stationen: KartenStation[], verlauf: KarteVerlauf, tag: number): KartenStation[] {
  const mittag = Date.parse(`${verlauf.start}T12:00:00Z`) / 1000 + tag * 86400;
  return stationen.flatMap((s) => {
    const wert = verlauf.werte[s.id]?.[tag];
    return wert === null || wert === undefined
      ? []
      : [{ ...s, wert, zeit: mittag, einstufung: "keine_aussage" as const, status: "aktuell" as const }];
  });
}

/** First day on which at least one tenth of the stations have values. */
export function ersterTagMitDaten(verlauf: KarteVerlauf): number {
  const reihen = Object.values(verlauf.werte);
  for (let t = 0; t < verlauf.tage; t++) {
    if (reihen.filter((r) => r[t] !== null).length * 10 >= reihen.length) return t;
  }
  return 0;
}

// --- List ---

export type Sortierung = "abweichung" | "wert" | "name";
export type Ausschnitt = [west: number, sued: number, ost: number, nord: number];

/** Is the station inside the viewport? The viewport may extend beyond 180°. */
export function imAusschnitt(s: Pick<KartenStation, "lon" | "lat">, [w, u, o, n]: Ausschnitt): boolean {
  if (s.lat < u || s.lat > n) return false;
  return [-360, 0, 360].some((d) => s.lon + d >= w && s.lon + d <= o);
}

export function sortieren(stationen: KartenStation[], nach: Sortierung): KartenStation[] {
  if (nach === "name") {
    const c = new Intl.Collator();
    // Stations without a name are named after their coordinates: put them last.
    const nurZahl = (s: KartenStation) => Number(/^-?\d/.test(s.name));
    return [...stationen].sort((a, b) => nurZahl(a) - nurZahl(b) || c.compare(a.name, b.name));
  }
  // Missing and unverified extreme values (> 50 µSv/h) go last. CPM comes after the µSv/h values (different unit).
  const schluessel = (s: KartenStation) =>
    nach === "abweichung"
      ? (abweichung(s) ?? -Infinity)
      : s.wert === null || s.status === "pruefung"
        ? -Infinity
        : s.cpm
          ? s.wert - 1e9
          : s.wert;
  return stationen
    .map((s) => [schluessel(s), s] as const)
    .sort((a, b) => (a[0] === b[0] ? a[1].id - b[1].id : b[0] > a[0] ? 1 : -1))
    .map((x) => x[1]);
}

// --- Display ---

export function formatProzent(p: number | null, locale: string): string {
  if (p === null) return "–";
  return new Intl.NumberFormat(locale, {
    style: "percent",
    maximumFractionDigits: 0,
    signDisplay: "exceptZero",
  }).format(p / 100);
}

export function formatMesswert(s: Pick<KartenStation, "wert" | "cpm">, locale: string): string {
  if (s.wert === null) return "–";
  const stellen = s.cpm ? 0 : 3;
  return `${new Intl.NumberFormat(locale, { minimumFractionDigits: stellen, maximumFractionDigits: stellen }).format(s.wert)} ${s.cpm ? "CPM" : "µSv/h"}`;
}

/** Age of a reading: „vor 3 Stunden", „vor 2 Tagen". */
export function formatAlter(zeit: number, jetztMs: number, locale: string): string {
  const stunden = Math.max(0, Math.floor((jetztMs / 1000 - zeit) / 3600));
  const f = new Intl.RelativeTimeFormat(locale, { numeric: "always" });
  if (stunden < 1) return f.format(-Math.max(0, Math.floor((jetztMs / 1000 - zeit) / 60)), "minute");
  return stunden < 48 ? f.format(-stunden, "hour") : f.format(-Math.floor(stunden / 24), "day");
}
