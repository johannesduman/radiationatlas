/**
 * Color scales of the map.
 *
 * "veraenderung": deviation from the 30-day median in percent (two color
 * directions, neutral gray at 0). "messwert": µSv/h, each mark doubles the
 * previous one.
 *
 * Between the marks the color runs linearly. Map, legend and list use the same
 * control points so that the colors match everywhere.
 */
import type { ExpressionSpecification } from "maplibre-gl";
import type { FarbModus } from "../einstufung";

export type Ansicht = "veraenderung" | "messwert";

interface Skala {
  marken: number[];
  farben: Record<FarbModus, string[]>;
}

export const SKALEN: Record<Ansicht, Skala> = {
  veraenderung: {
    // Live data 2026-12-24 (657,143 values): 98 % lie between −8 and +21 %.
    // The marks are therefore closer together around 0 than further out.
    marken: [-30, -10, 0, 10, 30, 100],
    farben: {
      hell: ["#1b5aa6", "#6fa8dc", "#c9cdd1", "#f2ab66", "#d4650f", "#6e2c02"],
      dunkel: ["#8cc8ff", "#4a8fd0", "#59606a", "#b8783a", "#f59a45", "#ffe0b8"],
    },
  },
  messwert: {
    marken: [0.05, 0.1, 0.2, 0.4, 0.8],
    farben: {
      // Brand petrol as anchor color (light #0f5c5c, dark #4fc3bd), strictly
      // monotonic lightness for color vision deficiencies and good contrast with the
      // base map.
      hell: ["#a7dad7", "#5fb0ad", "#278483", "#0f5c5c", "#052c2e"],
      dunkel: ["#1a4d50", "#277274", "#379c99", "#4fc3bd", "#c8f7f3"],
    },
  },
};

const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

/** Position of a value on the legend, 0 to 1 (marks equally spaced). */
export function skalaPosition(ansicht: Ansicht, wert: number): number {
  const m = SKALEN[ansicht].marken;
  if (wert <= m[0]) return 0;
  for (let i = 1; i < m.length; i++) {
    if (wert <= m[i]) return (i - 1 + (wert - m[i - 1]) / (m[i] - m[i - 1])) / (m.length - 1);
  }
  return 1;
}

/** Color of a value; null = no comparable value. */
export function skalaFarbe(ansicht: Ansicht, wert: number | null, modus: FarbModus): string | null {
  if (wert === null) return null;
  const f = SKALEN[ansicht].farben[modus];
  const p = skalaPosition(ansicht, wert) * (f.length - 1);
  const i = Math.min(Math.floor(p), f.length - 2);
  const [a, b] = [rgb(f[i]), rgb(f[i + 1])];
  return `rgb(${a.map((x, k) => Math.round(x + (b[k] - x) * (p - i))).join(", ")})`;
}

export function skalaVerlauf(ansicht: Ansicht, modus: FarbModus): string {
  return `linear-gradient(to right, ${SKALEN[ansicht].farben[modus].join(", ")})`;
}

/** Same scale as a MapLibre expression on the property `v`; if it is missing, `leer` applies. */
export function skalaAusdruck(ansicht: Ansicht, modus: FarbModus, leer: string): ExpressionSpecification {
  const { marken, farben } = SKALEN[ansicht];
  return [
    "case",
    ["==", ["typeof", ["get", "v"]], "number"],
    ["interpolate", ["linear"], ["to-number", ["get", "v"]], ...marken.flatMap((m, i) => [m, farben[modus][i]])],
    leer,
  ] as unknown as ExpressionSpecification;
}
