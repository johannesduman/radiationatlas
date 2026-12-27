/**
 * Classification logic.
 *
 * Pure functions, no React dependency → easy to test with Vitest.
 * Hatching rule: Safecast CPM (qualitaetsflag=cpm_relative) OR
 * unconfirmed citizen values (bestaetigt=false) are shown hatched,
 * because they are not directly comparable with official µSv/h values.
 */

import type { Einstufung, Measurement, Station } from "./api/types";
import type { Locale } from "./i18n";
import { de } from "./i18n/locales/de";
import { en } from "./i18n/locales/en";

export type FarbModus = "hell" | "dunkel";

// Color scale.
const FARBEN: Record<Einstufung, Record<FarbModus, string>> = {
  normal: { hell: "#23713f", dunkel: "#3cb868" },
  leicht_erhoeht: { hell: "#c8a820", dunkel: "#e6c235" },
  deutlich_erhoeht: { hell: "#d47219", dunkel: "#e88a3a" },
  stark_erhoeht: { hell: "#c0392b", dunkel: "#e74c3c" },
  keine_aussage: { hell: "#888888", dunkel: "#aaaaaa" },
};

// Dictionary keys for plain-text labels + contextualizing sentences.
// The translations are in src/i18n/locales/{de,en}.ts so that they are
// maintained together with the rest of the site. einstufung.ts is a pure
// function without React access — therefore the locale is set via a
// module setter that the I18nProvider synchronizes (see
// setEinstufungLocale below). The default remains "de" so that the pure
// function tests without a provider still see DE strings.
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

/** Called by the I18nProvider so that labels/sentences follow the locale. */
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
 * Hatching rule: CPM (Safecast) OR unconfirmed citizen values.
 * These values are shown with a pattern, not only with color — WCAG:
 * never convey information by color alone.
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
 * Formatting of a reading for display.
 * CPM: rounded, unit cpm.
 * µSv/h: 3 decimal places.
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
