import { useSyncExternalStore } from "react";
import type { FarbModus } from "./einstufung";

export type { FarbModus };

/**
 * Color mode as shared state: the toggle (layout) and the map always see the
 * same value.
 *
 * Default "hell"; deliberately does not follow the system dark mode. A manual
 * choice stays in localStorage (local preference, no tracking).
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
    // Storage blocked (private mode): the choice only lasts until reload.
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
