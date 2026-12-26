import { useEffect } from "react";
import { useLocation } from "react-router-dom";

/**
 * Die Seite lädt nach dem Seitenwechsel nach; der Browser springt dann nicht
 * von selbst zum Abschnitt.
 */
export function useAnker(): void {
  const { hash } = useLocation();
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView?.();
  }, [hash]);
}
