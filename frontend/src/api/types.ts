/**
 * TypeScript-Typen für die RadiationAtlas-API.
 *
 * Gespiegelt aus den Pydantic-Schemas im Backend
 * (backend/app/schemas/*.py). Streng gehalten, damit Abweichungen
 * zwischen Frontend und Backend beim Kompilieren auffallen.
 *
 * Hinweis: Baseline, Classification und DuplicateLink sind eigene Schemas.
 * Für sie gibt es noch KEINE öffentlichen API-Endpunkte (nur /stations,
 * /measurements, /sources, /summary, /health). Die Types liegen schon an,
 * damit das Stationsdetail und die API-Erweiterung daran andocken.
 */

// --- qualitaetsflag (9 Werte, siehe MeasurementRead.qualitaetsflag) ---
export type Qualitaetsflag =
  | "raw_ok"
  | "converted_from_nSvh"
  | "converted_from_nGyh"
  | "cpm_relative"
  | "rejected_negative"
  | "rejected_zero_coord"
  | "rejected_future_ts"
  | "rejected_outlier"
  | "stale";

// --- Einstufung (5 Werte) ---
export type Einstufung =
  | "normal"
  | "leicht_erhoeht"
  | "deutlich_erhoeht"
  | "stark_erhoeht"
  | "keine_aussage";

// --- station_typ / quellentyp ---
export type StationTyp = "fest" | "mobile" | "unbekannt";
export type QuellenTyp = "amtlich" | "Buergernetz" | "Forschung" | "Aggregator";

// --- duplicate_links.typ ---
export type DuplicateTyp = "gleicher_ort" | "werte_ueberlappend" | "koordinaten_nah";

// --- Schemas ---

export interface Source {
  id: string;
  name: string;
  land: string;
  betreiber: string | null;
  typ: string;
  endpoint: string;
  endpoint_timeseries: string | null;
  format: string;
  einheit: string | null;
  messgroesse: string | null;
  intervall: string | null;
  stationen_ca: number | null;
  lizenz: string | null;
  lizenz_url: string | null;
  attribution: string | null;
  status: string;
  letzter_prueftermin: string | null;
  kategorie: string | null;
  quellentyp: QuellenTyp;
}

export interface Station {
  id: number;
  source_id: string;
  name: string;
  lat: number;
  lon: number;
  hoehe: number | null;
  aktiv: boolean;
  erste_messung: string | null;
  letzte_messung: string | null;
  station_typ: StationTyp | null;
  bestaetigt: boolean | null;
}

export interface Measurement {
  id: number;
  station_id: number;
  zeitstempel: string;
  rohwert: number;
  roheinheit: string;
  wert_usvh: number | null;
  einheit_usvh: string | null;
  qualitaetsflag: Qualitaetsflag | null;
  messgroesse: string | null;
  source_id: string;
  ingest_run_id: number | null;
  devicetype_id: string | null;
}



export interface Baseline {
  station_id: number;
  median_30d: number | null;
  mad_30d: number | null;
  berechnet_am: string;
  n_werte: number;
}

export interface Classification {
  station_id: number;
  messung_id: number | null;
  einstufung: Einstufung;
  median_30d: number | null;
  mad_30d: number | null;
  n_werte: number;
}

