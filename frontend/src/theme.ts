import { useSyncExternalStore } from "react";
import type { FarbModus } from "./einstufung";

export type { FarbModus };

/**
 * Farbmodus als gemeinsamer Zustand: Schalter (Layout) und Karte sehen immer
 * denselben Wert.
 *
 * Default „hell"; folgt bewusst nicht dem System-Dunkelmodus. Eine manuelle Wahl
 * bleibt in localStorage (lokale Präferenz, kein Tracking).
 */
const KEY = "ra-theme";
const hoerer = new Set<() => void>();

function gespeichert(): FarbModus {
  if (typeof document === "undefined") return "hell";
  try {
    return localStorage.getItem(KEY) === "dunkel" ? "dunkel" : "hell";
  } catch {
    return "hell";
  }
}

let modus: FarbModus = gespeichert();
if (typeof document !== "undefined") document.documentElement.setAttribute("data-theme", modus);

function toggle(): void {
  modus = modus === "hell" ? "dunkel" : "hell";
  document.documentElement.setAttribute("data-theme", modus);
  try {
    localStorage.setItem(KEY, modus);
  } catch {
    // Speicher gesperrt (Privat-Modus): Wahl gilt nur bis zum Neuladen.
  }
  hoerer.forEach((f) => f());
}

function abonnieren(f: () => void): () => void {
  hoerer.add(f);
  return () => hoerer.delete(f);
}

export function useTheme(): { modus: FarbModus; toggle: () => void } {
  return { modus: useSyncExternalStore(abonnieren, () => modus, () => "hell" as FarbModus), toggle };
}
