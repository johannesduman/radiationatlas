/**
 * Schreibt nach `vite build` je Seite eine HTML-Datei mit eigenen Kopfdaten,
 * dazu app.html (leere Hülle), 404.html und sitemap.xml.
 * Aufruf: node scripts/vorab.mjs [dist] [dist-ssr]
 */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const DIST = resolve(process.argv[2] ?? "dist");
const SSR = resolve(process.argv[3] ?? "dist-ssr");
const URSPRUNG = "https://radiationatlas.org";
const { rendern, SEITEN, SEITEN_IDS } = await import(pathToFileURL(resolve(SSR, "entry-server.js")).href);

const huelle = readFileSync(resolve(DIST, "index.html"), "utf8");
const sicher = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");

function ersetzen(html, muster, neu) {
  if (!muster.test(html)) throw new Error(`Vorlage passt nicht: ${muster}`);
  return html.replace(muster, () => neu);
}

function dokument({ lang, titel, beschreibung, kopf = [], adresse, inhalt }) {
  let html = ersetzen(huelle, /<html lang="[^"]*">/, `<html lang="${lang}">`);
  html = ersetzen(html, /<title>[^<]*<\/title>/, `<title>${sicher(titel)}</title>`);
  html = ersetzen(html, /<meta\s+name="description"\s+content="[^"]*"\s*\/>/, `<meta name="description" content="${sicher(beschreibung)}" />`);
  html = ersetzen(html, /<\/head>/, `${kopf.join("\n    ")}\n  </head>`);
  const marke = adresse ? ` data-vorab="${adresse}"` : "";
  return ersetzen(html, /<div id="root"><\/div>/, `<div id="root"${marke}>${inhalt}</div>`);
}

function schreiben(datei, text) {
  const ziel = resolve(DIST, datei);
  mkdirSync(dirname(ziel), { recursive: true });
  writeFileSync(ziel, text);
}

const datei = (adresse) => (adresse.endsWith("/") ? `${adresse}index.html` : `${adresse}.html`).slice(1);

const adressen = [];
for (const id of SEITEN_IDS) {
  const seite = SEITEN[id];
  for (const lang of ["en", "de"]) {
    const { pfad, titel, beschreibung, h1, intro } = seite[lang];
    // Ohne Index: keine Adressangaben, nur die Sperre.
    const kopf = seite.index
      ? [
          `<link rel="canonical" href="${URSPRUNG}${pfad}" />`,
          `<link rel="alternate" hreflang="en" href="${URSPRUNG}${seite.en.pfad}" />`,
          `<link rel="alternate" hreflang="de" href="${URSPRUNG}${seite.de.pfad}" />`,
          `<link rel="alternate" hreflang="x-default" href="${URSPRUNG}${seite.en.pfad}" />`,
          `<meta property="og:title" content="${sicher(titel)}" />`,
          `<meta property="og:description" content="${sicher(beschreibung)}" />`,
          `<meta property="og:url" content="${URSPRUNG}${pfad}" />`,
        ]
      : [`<meta name="robots" content="noindex" />`];
    if (id === "karte" && lang === "en") {
      const ld = { "@context": "https://schema.org", "@type": "WebSite", name: "RadiationAtlas", alternateName: "radiationatlas.org", url: `${URSPRUNG}/` };
      kopf.push(`<script type="application/ld+json">${JSON.stringify(ld)}</script>`);
    }
    let inhalt;
    if (seite.vorab === "voll") inhalt = await rendern(pfad);
    else {
      // Karte: nur Überschrift, Text und Links; React ersetzt das beim Start.
      const links = SEITEN_IDS.filter((x) => x !== id && SEITEN[x].index)
        .map((x) => `<li><a href="${SEITEN[x][lang].pfad}">${sicher(SEITEN[x][lang].titel)}</a></li>`)
        .join("");
      inhalt = `<main class="seite"><h1>${sicher(h1 ?? titel)}</h1><p>${sicher(intro ?? beschreibung)}</p><ul>${links}</ul></main>`;
    }
    schreiben(datei(pfad), dokument({ lang, titel, beschreibung, kopf, inhalt, adresse: seite.vorab === "voll" ? pfad : null }));
    if (seite.index) adressen.push(pfad);
  }
}

schreiben("app.html", huelle);
schreiben(
  "404.html",
  dokument({
    lang: "en",
    titel: "Page not found | RadiationAtlas",
    beschreibung: "This page does not exist.",
    kopf: [`<meta name="robots" content="noindex" />`],
    inhalt: await rendern("/404"),
    adresse: null,
  }),
);
schreiben(
  "sitemap.xml",
  `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n` +
    adressen.map((a) => `  <url><loc>${URSPRUNG}${a}</loc></url>\n`).join("") +
    `</urlset>\n`,
);
console.log(`Vorab-HTML: ${adressen.length} Seiten im Index, dazu app.html, 404.html, sitemap.xml`);
