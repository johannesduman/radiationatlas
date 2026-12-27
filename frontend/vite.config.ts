import { defineConfig } from "vitest/config";
import type { PluginOption } from "vite";
import react from "@vitejs/plugin-react";

// Vite configuration for the RadiationAtlas frontend.
// /api → proxy to the FastAPI backend (locally uvicorn :8000).

/**
 * CSP via <meta> tag, injected only in the production build (transformIndexHtml).
 * Deliberately omitted in dev mode: Vite HMR needs inline scripts/eval,
 * a strict CSP would block the dev server.
 *
 * In production (dist/) the SPA only loads:
 *  - scripts/styles from 'self' (hashed Vite assets)
 *  - API responses from 'self' (/api → Caddy reverse proxy)
 *  - no external CDNs, no external tiles (empty background style)
 *  - MapLibre web workers (blob:/self)
 * style-src 'unsafe-inline': React inline style attributes (style="...") and
 * MapLibre runtime styles need this; script-src remains strictly 'self'.
 */
function cspMetaPlugin(): PluginOption {
  return {
    name: "radiationatlas-csp-meta",
    apply: "build",
    transformIndexHtml(html) {
      const csp = [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob:",
        "font-src 'self'",
        "connect-src 'self'",
        "worker-src 'self' blob:",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        // frame-ancestors is ignored in <meta> — handled by the
        // X-Frame-Options: DENY header of the backend (or Caddy).
        // Active since HTTPS (2026-12-24).
        "upgrade-insecure-requests",
      ].join("; ");
      const meta = `<meta http-equiv="Content-Security-Policy" content="${csp}" />`;
      return html.replace("</title>", `</title>\n    ${meta}`);
    },
  };
}

export default defineConfig({
  plugins: [react(), cspMetaPlugin()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: false,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
    sourcemap: false,
    // No data: URIs for small font subsets (.woff2), so that the strict CSP
    // (font-src 'self') applies without an exception.
    assetsInlineLimit: 0,
    // Put MapLibre (~1.4 MB) into its own vendor chunk: parallel loading
    // with the KartenSeite chunk, independent browser cache. The route-based
    // chunks are created by React.lazy in App.tsx. Vite 8/Rolldown uses
    // codeSplitting.groups instead of the old manualChunks object.
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            {
              name: "maplibre",
              test: /node_modules\/maplibre-gl/,
            },
          ],
        },
      },
    },
    // MapLibre is inherently ~1 MB; route splitting + vendor chunk is the
    // optimum for this SPA. Warning threshold raised accordingly.
    chunkSizeWarningLimit: 1200,
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    // Playwright E2E specs (e2e/**) run under `playwright`, not vitest —
    // otherwise vitest breaks when loading test.describe() from @playwright/test.
    exclude: ["e2e/**", "node_modules/**", "dist/**"],
  },
});
