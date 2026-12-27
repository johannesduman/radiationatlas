/**
 * Playwright configuration for RadiationAtlas E2E.
 *
 * Smoke test against the production build (own folder, own port, so that it
 * disturbs neither dist/ nor a running dev server). No backend needed:
 * e2e/smoke.spec.ts replaces the API with made-up sample data.
 *
 * Chromium only (no Firefox/WebKit): educational site, limited resources.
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
    // CSP/security headers should not block the smoke test — we test the
    // app, not the headers (they have their own unit tests).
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
