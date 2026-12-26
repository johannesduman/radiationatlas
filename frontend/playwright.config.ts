/**
 * Playwright-Konfiguration für RadiationAtlas E2E.
 *
 * Smoke-Test gegen den Produktions-Build (eigener Ordner, eigener Port, damit
 * er weder dist/ noch einen laufenden Dev-Server stört). Kein Backend nötig:
 * e2e/smoke.spec.ts ersetzt die API durch erfundene Beispieldaten.
 *
 * Nur Chromium (kein Firefox/WebKit): Bildungsseite, Ressourcen knapp.
 */
import { defineConfig, devices } from "@playwright/test";

const PORT = 5312;
const DIST = "node_modules/.e2e-dist";
const SSR = "node_modules/.e2e-ssr";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    trace: "on-first-retry",
    // CSP/Security-Header sollen den Smoke nicht blockieren — wir testen die
    // App, nicht die Header (die haben eigene Unit-Tests).
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
  webServer: {
    command: `npx vite build --outDir ${DIST} --emptyOutDir && npx vite build --ssr src/entry-server.tsx --outDir ${SSR} --emptyOutDir && node scripts/vorab.mjs ${DIST} ${SSR} && npx vite preview --outDir ${DIST} --host 127.0.0.1 --port ${PORT} --strictPort`,
    url: `http://127.0.0.1:${PORT}`,
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
  },
});
