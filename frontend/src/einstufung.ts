/**
 * Einstufungs-Logik.
 *
 * Reine Funktionen, keine React-Abhängigkeit → gut testbar mit Vitest.
 * Schraffur-Regel: Safecast-CPM (qualitaetsflag=cpm_relative) ODER
 * unbestätigte Bürgerwerte (bestaetigt=false) werden schraffiert dargestellt,
 * weil sie nicht direkt mit amtlichen µSv/h-Werten vergleichbar sind.
 */

import type { Einstufung, Measurement, Station } from "./api/types";
import type { Locale } from "./i18n";
import { de } from "./i18n/locales/de";
import { en } from "./i18n/locales/en";

export type FarbModus = "hell" | "dunkel";

// Farbskala.
const FARBEN: Record<Einstufung, Record<FarbModus, string>> = {
  normal: { hell: "#23713f", dunkel: "#3cb868" },
  leicht_erhoeht: { hell: "#c8a820", dunkel: "#e6c235" },
  deutlich_erhoeht: { hell: "#d47219", dunkel: "#e88a3a" },
  stark_erhoeht: { hell: "#c0392b", dunkel: "#e74c3c" },
  keine_aussage: { hell: "#888888", dunkel: "#aaaaaa" },
};

// Dictionary-Keys für Klartext-Labels + einordnende Sätze.
// Die Übersetzungen liegen in src/i18n/locales/{de,en}.ts, damit sie zusammen
// mit dem Rest der Seite gepflegt werden. einstufung.ts ist eine reine
// Funktion ohne React-Zugang — deshalb wird die Locale über einen
// Modul-Setter gesetzt, den der I18nProvider synchronisiert (siehe
// setEinstufungLocale unten). Default bleibt „de", damit die reinen
// Funktions-Tests ohne Provider weiterhin DE-Strings sehen.
const LABEL_KEYS: Record<Einstufung, string> = {
  normal: "einstufung.normal",
  leicht_erhoeht: "einstufung.leicht_erhoeht",
  deutlich_erhoeht: "einstufung.deutlich_erhoeht",
  stark_erhoeht: "einstufung.stark_erhoeht",
  keine_aussage: "einstufung.keine_aussage",
};

const SATZ_KEYS: Record<Einstufung, string> = {
  normal: "einstufung.satz.normal",
  leicht_erhoeht: "einstufung.satz.leicht_erhoeht",
  deutlich_erhoeht: "einstufung.satz.deutlich_erhoeht",
  stark_erhoeht: "einstufung.satz.stark_erhoeht",
  keine_aussage: "einstufung.satz.keine_aussage",
};

const DICTS: Record<Locale, Record<string, string>> = { de, en };
let _locale: Locale = "de";

/** Wird vom I18nProvider aufgerufen, damit Labels/Sätze der Locale folgen. */
export function setEinstufungLocale(l: Locale): void {
  _locale = l;
}

function uebersetze(key: string): string {
  return DICTS[_locale][key] ?? (de as Record<string, string>)[key] ?? key;
}

export function einstufungToFarbe(e: Einstufung, modus: FarbModus = "hell"): string {
  return FARBEN[e][modus];
}

export function einstufungToLabel(e: Einstufung): string {
  return uebersetze(LABEL_KEYS[e]);
}

export function einstufungToSatz(e: Einstufung): string {
  return uebersetze(SATZ_KEYS[e]);
}

/**
 * Schraffur-Regel: CPM (Safecast) ODER unbestätigte Bürgerwerte.
 * Diese Werte werden mit Muster dargestellt, nicht nur Farbe — WCAG:
 * Informationen nie nur durch Farbe.
 */
export function istSchraffiert(
  measurement: Pick<Measurement, "qualitaetsflag"> | null,
  station: Pick<Station, "bestaetigt"> | null,
): boolean {
  const cpm = measurement?.qualitaetsflag === "cpm_relative";
  const unbestaetigt = station?.bestaetigt === false;
  return cpm || unbestaetigt;
}

/**
 * Formatierung eines Messwerts zur Anzeige.
 * CPM: gerundet, Einheit cpm.
 * µSv/h: 3 Nachkommastellen.
 */
export function formatWert(
  rohwert: number,
  roheinheit: string,
  wertUsvh: number | null,
): string {
  if (wertUsvh !== null) {
    return `${wertUsvh.toFixed(3)} µSv/h`;
  }
  if (roheinheit.toLowerCase() === "cpm") {
    return `${Math.round(rohwert)} CPM`;
  }
  return `${rohwert.toFixed(2)} ${roheinheit}`;
}
