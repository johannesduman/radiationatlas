import { defineConfig } from "vitest/config";
import type { PluginOption } from "vite";
import react from "@vitejs/plugin-react";

// Vite-Konfiguration für RadiationAtlas Frontend.
// /api → Proxy zum FastAPI-Backend (lokal uvicorn :8000).

/**
 * CSP via <meta>-Tag, nur im Produktions-Build injiziert (transformIndexHtml).
 * Im Dev-Modus bewusst weggelassen: Vite-HMR braucht inline-Scripts/Eval,
 * eine strikte CSP würde den Dev-Server blockieren.
 *
 * In Produktion (dist/) lädt die SPA nur:
 *  - Scripte/Styles von 'self' (gehashte Vite-Assets)
 *  - API-Antworten von 'self' (/api → Caddy-Reverse-Proxy)
 *  - keine externen CDNs, keine externen Tiles (leerer background-Style)
 *  - MapLibre-Webworker (blob:/self)
 * style-src 'unsafe-inline': React inline-style-Attribute (style="...") und
 * MapLibre-Laufzeit-Styles brauchen das; script-src bleibt strikt 'self'.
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
        // frame-ancestors wird in <meta> ignoriert — übernimmt der
        // X-Frame-Options: DENY-Header des Backends (bzw. Caddy).
        // Seit HTTPS (2026-12-24) aktiv.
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
    // Keine data:-URIs für kleine Schrift-Subsets (.woff2), damit die strenge CSP
    // (font-src 'self') ohne Ausnahme greift.
    assetsInlineLimit: 0,
    // MapLibre (~1,4 MB) in einen eigenen Vendor-Chunk legen: paralleles Laden
    // mit dem KartenSeite-Chunk, unabhängiger Browser-Cache. Die route-basierten
    // Chunks entstehen durch React.lazy in App.tsx. Vite 8/Rolldown nutzt
    // codeSplitting.groups statt des alten manualChunks-Objekts.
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
    // MapLibre ist inherent ~1 MB; route-splitting + vendor-chunk ist das
    // Optimum für diese SPA. Warnschwelle entsprechend angehoben.
    chunkSizeWarningLimit: 1200,
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    // Playwright-E2E-Specs (e2e/**) laufen unter `playwright`, nicht vitest —
    // sonst bricht vitest beim Laden von test.describe() aus @playwright/test.
    exclude: ["e2e/**", "node_modules/**", "dist/**"],
  },
});
