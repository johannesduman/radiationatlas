/**
 * Groups stations into hexagons for the overview.
 *
 * The grid is in Web Mercator so that the hexagons have the same size on the
 * map. Each zoom level below PUNKTE_AB_ZOOM gets its own grid; MapLibre shows
 * only the matching one. Panning and zooming therefore recalculates and loads
 * nothing.
 */
import type { Feature, FeatureCollection, Polygon } from "geojson";
import { farbwert, istAuffaellig, type KartenStation } from "./daten";
import type { Ansicht } from "./skala";

export const PUNKTE_AB_ZOOM = 6;
/** Radius of a hexagon in pixels at integer zoom (grows to up to twice that). */
export const RADIUS_PX = 11;

export interface SechseckEigenschaften {
  stufe: number;
  /** Median of the color values; missing if no station is comparable. */
  v?: number;
  n: number;
  auffaellig: boolean;
  /** Only set for exactly one station. */
  id?: number;
  /** Extent of the contained stations, for zooming in. */
  w: number;
  s: number;
  o: number;
  nord: number;
}

const zuX = (lon: number) => (lon + 180) / 360;
const zuY = (lat: number) => {
  const b = (Math.max(-85, Math.min(85, lat)) * Math.PI) / 180;
  return (1 - Math.log(Math.tan(b) + 1 / Math.cos(b)) / Math.PI) / 2;
};
const zuLon = (x: number) => x * 360 - 180;
const zuLat = (y: number) => (Math.atan(Math.sinh(Math.PI * (1 - 2 * y))) * 180) / Math.PI;

/** Axial coordinates (q, r) of the pointy-top hexagon that contains (x, y). */
function zelle(x: number, y: number, radius: number): [number, number] {
  const q = ((Math.sqrt(3) / 3) * x - y / 3) / radius;
  const r = ((2 / 3) * y) / radius;
  let [rq, rr] = [Math.round(q), Math.round(r)];
  const rs = Math.round(-q - r);
  const [dq, dr, ds] = [Math.abs(rq - q), Math.abs(rr - r), Math.abs(rs + q + r)];
  if (dq > dr && dq > ds) rq = -rr - rs;
  else if (dr > ds) rr = -rq - rs;
  return [rq, rr];
}

function median(werte: number[]): number {
  const s = werte.sort((a, b) => a - b);
  const m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

export function sechsecke(
  stationen: KartenStation[],
  ansicht: Ansicht,
): FeatureCollection<Polygon, SechseckEigenschaften> {
  const features: Feature<Polygon, SechseckEigenschaften>[] = [];
  // In the µSv/h view, CPM-only stations (e.g. Safecast) are hidden.
  const relevant = ansicht === "messwert" ? stationen.filter((s) => !s.cpm) : stationen;
  const punkte = relevant.map((s) => ({ s, x: zuX(s.lon), y: zuY(s.lat), v: farbwert(s, ansicht) }));

  for (let stufe = 0; stufe < PUNKTE_AB_ZOOM; stufe++) {
    const radius = RADIUS_PX / (512 * 2 ** stufe);
    const zellen = new Map<string, { q: number; r: number; p: typeof punkte }>();
    for (const p of punkte) {
      const [q, r] = zelle(p.x, p.y, radius);
      const key = `${q},${r}`;
      const z = zellen.get(key);
      if (z) z.p.push(p);
      else zellen.set(key, { q, r, p: [p] });
    }
    for (const { q, r, p } of zellen.values()) {
      const cx = radius * Math.sqrt(3) * (q + r / 2);
      const cy = radius * 1.5 * r;
      const ring = Array.from({ length: 7 }, (_, i) => {
        const w = (Math.PI / 180) * (60 * (i % 6) - 30);
        return [zuLon(cx + radius * Math.cos(w)), zuLat(cy + radius * Math.sin(w))];
      });
      const werte = p.flatMap((x) => (x.v === null ? [] : [x.v]));
      const lons = p.map((x) => x.s.lon);
      const lats = p.map((x) => x.s.lat);
      features.push({
        type: "Feature",
        geometry: { type: "Polygon", coordinates: [ring] },
        properties: {
          stufe,
          ...(werte.length ? { v: median(werte) } : {}),
          n: p.length,
          auffaellig: p.some((x) => istAuffaellig(x.s)),
          ...(p.length === 1 ? { id: p[0].s.id } : {}),
          w: Math.min(...lons),
          s: Math.min(...lats),
          o: Math.max(...lons),
          nord: Math.max(...lats),
        },
      });
    }
  }
  return { type: "FeatureCollection", features };
}
