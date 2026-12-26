/**
 * Kartendaten: Typen, Entpacken, Filter und Kennzahlen (ohne React und Karte).
 */
import type { Einstufung, Source } from "../api/types";
import type { Ansicht } from "./skala";

/** Antwort von GET /map/stations (backend/app/schemas/karte.py). */
export interface KarteAntwort {
  felder: string[];
  stationen: unknown[][];
}

/** Antwort von GET /map/history: Tagesmediane, null = kein Wert an diesem Tag. */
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
  /** Messzeit in Unix-Sekunden. */
  zeit: number;
  /** µSv/h, bei cpm die Zählrate; auch bei status="pruefung" (> 50 µSv/h) gesetzt. */
  wert: number | null;
  cpm: boolean;
  bestaetigt: boolean;
  median: number | null;
  nWerte: number;
  einstufung: Einstufung;
  status: StationsStatus;
}

/**
 * aktuell: Farbe und Einstufung gelten. veraltet: letzter Wert älter als die
 * Frist der Quelle. pruefung: neuester Wert über 50 µSv/h, noch nicht geprüft.
 */
export type StationsStatus = "aktuell" | "veraltet" | "pruefung";
const STATUS: StationsStatus[] = ["aktuell", "veraltet", "pruefung"];

/** Ab so vielen Werten gilt der Median als Vergleich (classification.py). */
export const MIN_WERTE = 7;

/** Entpackt die Zeilen anhand der mitgelieferten Feldnamen. */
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

/** Abweichung vom 30-Tage-Median in Prozent; null ohne aktuellen Wert oder belastbaren Vergleich. */
export function abweichung(s: Pick<KartenStation, "wert" | "median" | "nWerte" | "status">): number | null {
  if (s.status !== "aktuell" || s.wert === null) return null;
  if (s.median === null || s.median <= 0 || s.nWerte < MIN_WERTE) return null;
  return 100 * (s.wert / s.median - 1);
}

/** Wert, der die Farbe bestimmt. Ohne aktuellen Wert keine Farbe; CPM ist nicht in µSv/h darstellbar. */
export function farbwert(s: KartenStation, ansicht: Ansicht): number | null {
  if (ansicht === "veraenderung") return abweichung(s);
  return s.cpm || s.status !== "aktuell" ? null : s.wert;
}

/** Auffällig = deutlich oder stark über dem eigenen Median eingestuft. */
export function istAuffaellig(s: Pick<KartenStation, "einstufung">): boolean {
  return s.einstufung === "deutlich_erhoeht" || s.einstufung === "stark_erhoeht";
}

/** Health Canada benennt Stationen nur technisch („1000_10_43.8173_-79.0614"). */
export function stationsName(name: string): string {
  const m = /^\d+_\d+_(-?\d+\.\d+)_(-?\d+\.\d+)$/.exec(name);
  if (!m) return name;
  const grad = (w: string, plus: string, minus: string) =>
    `${Math.abs(Number(w)).toFixed(3)}° ${Number(w) < 0 ? minus : plus}`;
  return `${grad(m[1], "N", "S")}, ${grad(m[2], "E", "W")}`;
}

// --- Filter ---

export type EinheitFilter = "alle" | "usvh" | "cpm";
export type Zeitbereich = "24h" | "7t" | "30t";

export interface KartenFilter {
  quelle: string; // "alle" | source_id
  einheit: EinheitFilter;
  land: string; // "alle" | Ländercode der Quelle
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
 * Stand der Stationen an einem Tag des Verlaufs. Stationen ohne Wert an diesem
 * Tag fehlen. Die Einstufung gilt nur für den aktuellen Wert und entfällt.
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

/** Erster Tag, an dem mindestens ein Zehntel der Stationen Werte hat. */
export function ersterTagMitDaten(verlauf: KarteVerlauf): number {
  const reihen = Object.values(verlauf.werte);
  for (let t = 0; t < verlauf.tage; t++) {
    if (reihen.filter((r) => r[t] !== null).length * 10 >= reihen.length) return t;
  }
  return 0;
}

// --- Liste ---

export type Sortierung = "abweichung" | "wert" | "name";
export type Ausschnitt = [west: number, sued: number, ost: number, nord: number];

/** Liegt die Station im Ausschnitt? Der Ausschnitt darf über 180° hinausgehen. */
export function imAusschnitt(s: Pick<KartenStation, "lon" | "lat">, [w, u, o, n]: Ausschnitt): boolean {
  if (s.lat < u || s.lat > n) return false;
  return [-360, 0, 360].some((d) => s.lon + d >= w && s.lon + d <= o);
}

export function sortieren(stationen: KartenStation[], nach: Sortierung): KartenStation[] {
  if (nach === "name") {
    const c = new Intl.Collator();
    // Stationen ohne Namen heißen wie ihre Koordinaten: ans Ende.
    const nurZahl = (s: KartenStation) => Number(/^-?\d/.test(s.name));
    return [...stationen].sort((a, b) => nurZahl(a) - nurZahl(b) || c.compare(a.name, b.name));
  }
  // Fehlende und ungeprüfte Extremwerte (> 50 µSv/h) ans Ende. CPM steht nach den µSv/h-Werten (andere Einheit).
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

// --- Anzeige ---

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

/** Alter eines Messwerts: „vor 3 Stunden", „vor 2 Tagen". */
export function formatAlter(zeit: number, jetztMs: number, locale: string): string {
  const stunden = Math.max(0, Math.floor((jetztMs / 1000 - zeit) / 3600));
  const f = new Intl.RelativeTimeFormat(locale, { numeric: "always" });
  if (stunden < 1) return f.format(-Math.max(0, Math.floor((jetztMs / 1000 - zeit) / 60)), "minute");
  return stunden < 48 ? f.format(-stunden, "hour") : f.format(-Math.floor(stunden / 24), "day");
}
