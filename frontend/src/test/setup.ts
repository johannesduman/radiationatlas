import "@testing-library/jest-dom/vitest";

/**
 * matchMedia in jsdom nicht vorhanden — für useTheme (prefers-color-scheme)
 * und andere MediaQuery-Nutzungen minimal mocken.
 */
if (typeof window !== "undefined" && !window.matchMedia) {
  window.matchMedia = (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  });
}
