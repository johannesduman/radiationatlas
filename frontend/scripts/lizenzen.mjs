/**
 * Schreibt public/third-party-notices.txt aus den installierten Paketen.
 * Nach Paketwechseln neu ausführen: node scripts/lizenzen.mjs
 */
import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";

const PAKETE = [
  "react", "react-dom", "scheduler", "react-router", "react-router-dom", "cookie", "set-cookie-parser",
  "maplibre-gl", "pmtiles", "@protomaps/basemaps", "fflate",
  // in maplibre-gl gebündelt
  "@mapbox/point-geometry", "@maplibre/geojson-vt", "@maplibre/maplibre-gl-style-spec", "earcut", "kdbush", "potpack",
  "quickselect", "tinyqueue", "@mapbox/tiny-sdf", "@mapbox/unitbezier", "@mapbox/vector-tile", "pbf",
  "@maplibre/vt-pbf", "bidi-js", "gl-matrix", "murmurhash-js", "zustand", "@maplibre/mlt",
];

const BSD3 = (c) => `${c}

Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:
1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.
2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution.
3. Neither the name of the copyright holder nor the names of its contributors may be used to endorse or promote products derived from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.`;

const MIT = (c) => `${c}

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:
The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.
THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.`;

// Diese Pakete liefern keine Lizenzdatei mit.
const OHNE_DATEI = {
  "pmtiles": BSD3("Copyright (c) 2021, Protomaps LLC"),
  "@protomaps/basemaps": BSD3("Copyright (c) 2019-2023, Protomaps LLC, Kelso Cartography\nTile schema adapted from Tilezen (MIT)."),
  "murmurhash-js": MIT("Copyright (c) Gary Court"),
};

const teile = PAKETE.map((name) => {
  const ordner = `node_modules/${name}`;
  if (!existsSync(ordner)) throw new Error(`Paket fehlt: ${name}`);
  const { version, license } = JSON.parse(readFileSync(`${ordner}/package.json`, "utf8"));
  const datei = readdirSync(ordner).find((f) => /^(licen[cs]e|copying)/i.test(f));
  const text = datei ? readFileSync(`${ordner}/${datei}`, "utf8").trim() : OHNE_DATEI[name];
  if (!text) throw new Error(`Kein Lizenztext: ${name}`);
  return `${"=".repeat(72)}\n${name} ${version} — ${license}\n${"=".repeat(72)}\n\n${text}\n`;
});

writeFileSync(
  "public/third-party-notices.txt",
  `Third-party notices

This website includes third-party software, data and fonts.

Fonts
Noto Sans, Copyright 2022 The Noto Project Authors (https://github.com/notofonts),
SIL Open Font License 1.1. Converted to map glyph files. Full text: /schriften/OFL.txt

Map data
(c) OpenStreetMap contributors, Open Database License 1.0
https://www.openstreetmap.org/copyright
Tiles: extract (zoom 0-9) of the Protomaps basemap, also containing Natural Earth data (public domain).

Place names
GeoNames (https://www.geonames.org/), CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/),
shortened and converted.

Software delivered to your browser

${teile.join("\n")}`,
);
