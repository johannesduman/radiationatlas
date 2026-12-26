/**
 * Kartenstil: ruhige graue Grundkarte, darüber Sechsecke, Punkte und Zahlen.
 *
 * Reine Funktion → Hell/Dunkel, Sprache und Ansicht wechseln über setStyle mit
 * Diff, ohne dass die Karte neu lädt. Kacheln und Schriften liegen auf dem
 * eigenen Server (CSP: keine fremden Adressen).
 */
import { layers as protomapsLayers, namedFlavor } from "@protomaps/basemaps";
import type { FeatureCollection, Point, Polygon } from "geojson";
import type {
  ExpressionSpecification,
  FilterSpecification,
  LayerSpecification,
  StyleSpecification,
} from "maplibre-gl";
import type { FarbModus } from "../einstufung";
import type { Locale } from "../i18n";
import {
  abweichung,
  farbwert,
  formatProzent,
  istAuffaellig,
  type KartenStation,
} from "./daten";
import { PUNKTE_AB_ZOOM, type SechseckEigenschaften } from "./sechsecke";
import { skalaAusdruck, type Ansicht } from "./skala";

export const QUELLE_PUNKTE = "stationen";
export const QUELLE_SECHSECKE = "sechsecke";
export const QUELLE_STANDORT = "standort";
export const LAYER_KREIS = "stationen-kreis";
export const LAYER_RAUTE = "stationen-raute";
export const LAYER_AUSWAHL = "stationen-auswahl";
export const ZAHLEN_AB_ZOOM = 9;
export const RAUTE_BILD = "raute";
export const SECHSECK_BILD = "sechseck";
export type PunktForm = "punkt" | "sechseck";
/** Standardform für Einzelstationen ab Zoom 6 (Rückweg auf Kreise: "punkt" oder ?form=punkt). */
export const DEFAULT_PUNKT_FORM: PunktForm = "sechseck";
export const sechseckLayer = (stufe: number) => `sechsecke-${stufe}`;
export const SECHSECK_LAYER = Array.from({ length: PUNKTE_AB_ZOOM }, (_, i) => sechseckLayer(i));

const FARBEN = {
  hell: {
    wasser: "#dfe4e8", land: "#f6f6f4", strasse: "#e8e8e5", grenze: "#a9adb2", region: "#d3d6d9",
    text: "#5d646c", textRand: "#f6f6f4", meer: "#8a949e", tinte: "#15191e", papier: "#ffffff",
    leer: "#8b929a", leerFuellung: "#cfd4d9",
  },
  dunkel: {
    wasser: "#12161b", land: "#1f242a", strasse: "#2b3138", grenze: "#566069", region: "#333a42",
    text: "#a5aeb7", textRand: "#1f242a", meer: "#5f6b77", tinte: "#f3f5f7", papier: "#0f1215",
    leer: "#8b949d", leerFuellung: "#3d454e",
  },
} as const;

/** Nur diese Protomaps-Ebenen bleiben: weniger Zeichenarbeit, ruhigeres Bild. */
const GRUND_LAYER = new Set([
  "background", "earth", "water", "roads_major", "roads_highway", "boundaries", "boundaries_country",
  "water_label_ocean", "places_region", "places_locality", "places_country",
]);

function grundkarte(modus: FarbModus, locale: Locale): LayerSpecification[] {
  const f = FARBEN[modus];
  const flavor = {
    ...namedFlavor(modus === "dunkel" ? "dark" : "light"),
    background: f.wasser, earth: f.land, water: f.wasser, major: f.strasse, highway: f.strasse,
    boundaries: f.region, ocean_label: f.meer, city_label: f.text, city_label_halo: f.textRand,
    state_label: f.meer, state_label_halo: f.textRand, country_label: f.text,
  };
  // Nur der Name in der gewählten Sprache. So reichen die mitgelieferten
  // lateinischen Schriftbereiche (public/schriften).
  const name = ["coalesce", ["get", `name:${locale}`], ["get", "name:en"], ""] as unknown as ExpressionSpecification;
  return protomapsLayers("protomaps", flavor, { lang: locale })
    .filter((l) => GRUND_LAYER.has(l.id))
    .map((l) => {
      if (l.type === "symbol") {
        const layout = { ...l.layout, "text-field": name };
        delete layout["icon-image"];
        const paint = l.id === "places_country" ? { ...l.paint, "text-halo-color": f.textRand } : l.paint;
        return { ...l, layout, paint, ...(l.id === "places_region" ? { minzoom: 6 } : {}) } as LayerSpecification;
      }
      if (l.id === "boundaries_country" && l.type === "line") {
        return {
          ...l,
          paint: { "line-color": f.grenze, "line-width": ["interpolate", ["linear"], ["zoom"], 0, 0.6, 6, 1.4] },
        } as LayerSpecification;
      }
      return l as LayerSpecification;
    });
}

export interface PunktEigenschaften {
  id: number;
  v?: number;
  raute: boolean;
  auffaellig: boolean;
  text: string;
}

export function punkte(
  stationen: KartenStation[],
  ansicht: Ansicht,
  locale: Locale,
): FeatureCollection<Point, PunktEigenschaften> {
  const zahl = new Intl.NumberFormat(locale, { minimumFractionDigits: 3, maximumFractionDigits: 3 });
  const relevant = ansicht === "messwert" ? stationen.filter((s) => !s.cpm) : stationen;
  return {
    type: "FeatureCollection",
    features: relevant.map((s) => {
      const v = farbwert(s, ansicht);
      return {
        type: "Feature",
        geometry: { type: "Point", coordinates: [s.lon, s.lat] },
        properties: {
          id: s.id,
          ...(v === null ? {} : { v }),
          raute: s.cpm || !s.bestaetigt,
          auffaellig: istAuffaellig(s),
          text:
            ansicht === "veraenderung"
              ? formatProzent(abweichung(s), locale)
              : s.wert === null
                ? "–"
                : s.cpm
                  ? `${Math.round(s.wert)} CPM`
                  : zahl.format(s.wert),
        },
      };
    }),
  };
}

const LEER = { type: "FeatureCollection" as const, features: [] };

export interface StilOptionen {
  modus: FarbModus;
  locale: Locale;
  ansicht: Ansicht;
  auswahl: number | null;
  basis: string;
  punktForm?: PunktForm;
  punkte?: FeatureCollection<Point, PunktEigenschaften>;
  sechsecke?: FeatureCollection<Polygon, SechseckEigenschaften>;
  standort?: FeatureCollection<Point>;
}

export const auswahlFilter = (id: number | null): FilterSpecification => ["==", ["get", "id"], id ?? -1];

export function kartenStil(o: StilOptionen): StyleSpecification {
  const f = FARBEN[o.modus];
  const farbe = skalaAusdruck(o.ansicht, o.modus, f.leerFuellung);
  const hatWert: ExpressionSpecification = ["has", "v"];
  const radius = (plus: number): ExpressionSpecification => [
    "interpolate", ["linear"], ["zoom"], PUNKTE_AB_ZOOM, 5 + plus, 9, 8 + plus, 12, 11 + plus,
  ];

  const hexLayer: LayerSpecification[] = SECHSECK_LAYER.flatMap((id, stufe): LayerSpecification[] => {
    const bereich = {
      source: QUELLE_SECHSECKE,
      ...(stufe > 0 ? { minzoom: stufe } : {}),
      maxzoom: stufe + 1,
    };
    const dieseStufe: ExpressionSpecification = ["==", ["get", "stufe"], stufe];
    return [
      {
        // Keine Ränder zwischen Sechsecken; fehlender Vergleichswert wird neutral grau gefüllt.
        id, type: "fill", ...bereich, filter: dieseStufe,
        paint: { "fill-color": farbe, "fill-opacity": 0.92, "fill-antialias": false },
      },
      {
        id: `${id}-auffaellig`, type: "line", ...bereich,
        filter: ["all", dieseStufe, ["get", "auffaellig"]],
        paint: { "line-color": f.tinte, "line-width": 2.5 },
      },
    ];
  });

  const einzelLayer: LayerSpecification =
    (o.punktForm ?? DEFAULT_PUNKT_FORM) === "sechseck"
      ? {
          id: LAYER_KREIS, type: "symbol", source: QUELLE_PUNKTE, minzoom: PUNKTE_AB_ZOOM,
          filter: ["!", ["get", "raute"]],
          layout: {
            "icon-image": SECHSECK_BILD, "icon-allow-overlap": true, "icon-ignore-placement": true,
            "icon-size": ["interpolate", ["linear"], ["zoom"], PUNKTE_AB_ZOOM, 0.75, 9, 1.15, 12, 1.55],
          },
          paint: {
            "icon-color": farbe,
            "icon-halo-color": f.papier, "icon-halo-width": 0.6,
          },
        }
      : {
          id: LAYER_KREIS, type: "circle", source: QUELLE_PUNKTE, minzoom: PUNKTE_AB_ZOOM,
          filter: ["!", ["get", "raute"]],
          paint: {
            "circle-radius": radius(0), "circle-color": farbe,
            "circle-stroke-color": f.leer, "circle-stroke-width": 1,
          },
        };

  const stationLayer: LayerSpecification[] = [
    {
      id: "stationen-ring", type: "circle", source: QUELLE_PUNKTE, minzoom: PUNKTE_AB_ZOOM,
      filter: ["get", "auffaellig"],
      paint: {
        "circle-radius": radius(4), "circle-color": "rgba(0,0,0,0)",
        "circle-stroke-color": f.tinte, "circle-stroke-width": 2.5,
      },
    },
    einzelLayer,
    {
      id: LAYER_RAUTE, type: "symbol", source: QUELLE_PUNKTE, minzoom: PUNKTE_AB_ZOOM,
      filter: ["get", "raute"],
      layout: {
        "icon-image": RAUTE_BILD, "icon-allow-overlap": true, "icon-ignore-placement": true,
        "icon-size": ["interpolate", ["linear"], ["zoom"], PUNKTE_AB_ZOOM, 0.45, 9, 0.7, 12, 0.95],
      },
      paint: {
        "icon-color": ["case", hatWert, farbe, f.leerFuellung],
        "icon-halo-color": f.leer, "icon-halo-width": 1,
      },
    },
    {
      id: LAYER_AUSWAHL, type: "circle", source: QUELLE_PUNKTE, filter: auswahlFilter(o.auswahl),
      paint: {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 0, 9, PUNKTE_AB_ZOOM, 11, 9, 14, 12, 18],
        "circle-color": "rgba(0,0,0,0)",
        "circle-stroke-color": f.tinte, "circle-stroke-width": 3,
      },
    },
    {
      id: "standort", type: "circle", source: QUELLE_STANDORT,
      paint: {
        "circle-radius": 7, "circle-color": f.tinte,
        "circle-stroke-color": f.papier, "circle-stroke-width": 3,
      },
    },
  ];

  const zahlen: LayerSpecification = {
    id: "stationen-zahlen", type: "symbol", source: QUELLE_PUNKTE, minzoom: ZAHLEN_AB_ZOOM,
    layout: {
      "text-field": ["get", "text"], "text-font": ["Noto Sans Medium"], "text-size": 13,
      "text-anchor": "top", "text-offset": [0, 1.25], "text-padding": 3,
    },
    paint: { "text-color": f.tinte, "text-halo-color": f.land, "text-halo-width": 1.8 },
  };

  const grund = grundkarte(o.modus, o.locale);
  const beschriftung = grund.filter((l) => l.type === "symbol");
  return {
    version: 8,
    glyphs: `${o.basis}schriften/{fontstack}/{range}.pbf`,
    sources: {
      protomaps: {
        type: "vector",
        url: "pmtiles:///tiles/protomaps.pmtiles",
        attribution:
          '<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap</a> · <a href="https://protomaps.com" target="_blank" rel="noopener">Protomaps</a>',
      },
      [QUELLE_SECHSECKE]: { type: "geojson", data: o.sechsecke ?? LEER, tolerance: 0 },
      [QUELLE_PUNKTE]: { type: "geojson", data: o.punkte ?? LEER },
      [QUELLE_STANDORT]: { type: "geojson", data: o.standort ?? LEER },
    },
    layers: [
      ...grund.filter((l) => l.type !== "symbol"),
      ...hexLayer,
      ...beschriftung,
      ...stationLayer,
      zahlen,
    ],
  };
}

/**
 * Raute als Abstandsfeld (SDF): MapLibre kann sie dadurch einfärben und mit
 * einem Rand versehen. Kantenwert 191 und 8 px Reichweite gibt MapLibre vor.
 */
export function rauteBild(): { width: number; height: number; data: Uint8ClampedArray } {
  const g = 44;
  const data = new Uint8ClampedArray(g * g * 4);
  for (let y = 0; y < g; y++) {
    for (let x = 0; x < g; x++) {
      const d = (Math.abs(x - g / 2 + 0.5) + Math.abs(y - g / 2 + 0.5) - 15) / Math.SQRT2;
      const i = (y * g + x) * 4;
      data[i] = data[i + 1] = data[i + 2] = 255;
      data[i + 3] = 191 - d * (255 / 8);
    }
  }
  return { width: g, height: g, data };
}

/** Sechseck mit Spitze oben als SDF (für den Vergleich Einzelstationen als Sechseck). */
export function sechseckBild(): { width: number; height: number; data: Uint8ClampedArray } {
  const g = 44;
  const r = 13.5;
  const w = Math.sqrt(3) / 2;
  const data = new Uint8ClampedArray(g * g * 4);
  for (let y = 0; y < g; y++) {
    for (let x = 0; x < g; x++) {
      const px = Math.abs(x - g / 2 + 0.5);
      const py = Math.abs(y - g / 2 + 0.5);
      // Vorzeichenbehafteter Abstand zum regelmäßigen Sechseck mit Spitze oben.
      const d = Math.max(px, px * 0.5 + py * w) - r * w;
      const i = (y * g + x) * 4;
      data[i] = data[i + 1] = data[i + 2] = 255;
      data[i + 3] = 191 - d * (255 / 8);
    }
  }
  return { width: g, height: g, data };
}
