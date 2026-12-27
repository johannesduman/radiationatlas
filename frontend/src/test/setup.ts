import "@testing-library/jest-dom/vitest";

/**
 * matchMedia does not exist in jsdom — minimal mock for useTheme
 * (prefers-color-scheme) and other MediaQuery uses.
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
