import { useEffect } from "react";
import { useLocation } from "react-router-dom";

/**
 * The page keeps loading after the page change; the browser then does not jump
 * to the section by itself.
 */
export function useAnker(): void {
  const { hash } = useLocation();
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView?.();
  }, [hash]);
}
