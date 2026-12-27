/**
 * MapLibre map: draws stations, reports selection and viewport.
 * All data comes in as props; nothing is loaded when panning.
 */
import { useEffect, useImperativeHandle, useMemo, useRef, type Ref } from "react";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
// Vite only puts the worker into dist via ?url; without setWorkerUrl MapLibre looks
// for it under a path that does not exist in the build (empty map).
import maplibreWorkerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import { Protocol } from "pmtiles";
import type { FarbModus } from "../einstufung";
import { useI18n } from "../i18n";
import { abweichung, formatMesswert, formatProzent, stationsName, type Ausschnitt, type KartenStation } from "./daten";
import type { Projektion } from "./welle";
import { PUNKTE_AB_ZOOM, sechsecke, type SechseckEigenschaften } from "./sechsecke";
import {
  auswahlFilter,
  DEFAULT_PUNKT_FORM,
  kartenStil,
  LAYER_AUSWAHL,
  LAYER_KREIS,
  LAYER_RAUTE,
  punkte,
  QUELLE_PUNKTE,
  QUELLE_SECHSECKE,
  QUELLE_STANDORT,
  RAUTE_BILD,
  rauteBild,
  SECHSECK_BILD,
  sechseckBild,
  SECHSECK_LAYER,
  type PunktForm,
} from "./stil";
import type { Ansicht } from "./skala";

export interface KarteSteuerung {
  zoomen: (richtung: 1 | -1) => void;
  zeige: (lon: number, lat: number, minZoom: number) => void;
  standort: (lon: number, lat: number, zoom: number) => void;
  /** For the wave in the start image; null as long as there is no map. */
  projektion: () => Projektion | null;
}

interface Props {
  stationen: KartenStation[];
  ansicht: Ansicht;
  modus: FarbModus;
  punktForm?: PunktForm;
  auswahl: number | null;
  onAuswahl: (id: number | null) => void;
  onAusschnitt: (a: Ausschnitt) => void;
  onFehler: () => void;
  ref?: Ref<KarteSteuerung>;
}

let vorbereitet = false;
function vorbereiten(): void {
  if (vorbereitet) return;
  maplibregl.setWorkerUrl(maplibreWorkerUrl);
  maplibregl.addProtocol("pmtiles", new Protocol().tile);
  vorbereitet = true;
}

/** Last viewport: "Zurück zur Karte" returns to where you were. */
let letzteKamera: { center: [number, number]; zoom: number } | null = null;

const istSchmal = () => window.matchMedia("(max-width: 599px)").matches;
/** The station card covers the lower part on phones and the right part on tablets: move the target into the free part. */
const versatz = (): [number, number] =>
  istSchmal() ? [0, -window.innerHeight * 0.2] : window.innerWidth < 1200 ? [-190, 0] : [0, 0];

export function Karte(props: Props) {
  const { stationen, ansicht, modus, punktForm = DEFAULT_PUNKT_FORM, auswahl, ref } = props;
  const { t, locale } = useI18n();
  const container = useRef<HTMLDivElement>(null);
  const karte = useRef<maplibregl.Map | null>(null);
  const bereit = useRef(false);
  const standort = useRef<GeoJSON.FeatureCollection<GeoJSON.Point>>({ type: "FeatureCollection", features: [] });

  const punktDaten = useMemo(() => punkte(stationen, ansicht, locale), [stationen, ansicht, locale]);
  const hexDaten = useMemo(() => sechsecke(stationen, ansicht), [stationen, ansicht]);
  const nachId = useMemo(() => new Map(stationen.map((s) => [s.id, s])), [stationen]);

  // Map events are registered once and read the latest state here.
  const aktuell = useRef({ ...props, t, locale, punktDaten, hexDaten, nachId });
  aktuell.current = { ...props, t, locale, punktDaten, hexDaten, nachId };

  const stil = () => {
    const a = aktuell.current;
    return kartenStil({
      modus: a.modus, locale: a.locale, ansicht: a.ansicht, auswahl: a.auswahl,
      punktForm: a.punktForm,
      basis: new URL(import.meta.env.BASE_URL, window.location.href).href,
      punkte: a.punktDaten, sechsecke: a.hexDaten, standort: standort.current,
    });
  };

  const datenSetzen = () => {
    const map = karte.current;
    if (!map || !bereit.current) return;
    const quelle = (id: string) => map.getSource(id) as maplibregl.GeoJSONSource | undefined;
    quelle(QUELLE_SECHSECKE)?.setData(aktuell.current.hexDaten);
    quelle(QUELLE_PUNKTE)?.setData(aktuell.current.punktDaten);
    quelle(QUELLE_STANDORT)?.setData(standort.current);
  };

  useEffect(() => {
    if (!container.current) return;
    vorbereiten();
    let map: maplibregl.Map;
    try {
      map = new maplibregl.Map({
        container: container.current,
        style: stil(),
        center: letzteKamera?.center ?? [15, 30],
        zoom: letzteKamera?.zoom ?? (istSchmal() ? 0.8 : 1.5),
        maxZoom: 14,
        // Readable without tapping (ODbL): never collapsed.
        attributionControl: { compact: false },
        dragRotate: false,
        pitchWithRotate: false,
        touchPitch: false,
        fadeDuration: 100,
        locale: { "Map.Title": aktuell.current.t("karte.aria") },
      });
    } catch {
      aktuell.current.onFehler(); // no WebGL
      return;
    }
    map.touchZoomRotate.disableRotation();
    map.keyboard.disableRotation();
    karte.current = map;

    const ausschnittMelden = () => {
      const b = map.getBounds();
      const c = map.getCenter();
      letzteKamera = { center: [c.lng, c.lat], zoom: map.getZoom() };
      aktuell.current.onAusschnitt([b.getWest(), b.getSouth(), b.getEast(), b.getNorth()]);
    };
    map.on("style.load", () => {
      if (!map.hasImage(RAUTE_BILD)) map.addImage(RAUTE_BILD, rauteBild(), { sdf: true, pixelRatio: 2 });
      if (!map.hasImage(SECHSECK_BILD)) map.addImage(SECHSECK_BILD, sechseckBild(), { sdf: true, pixelRatio: 2 });
      bereit.current = true;
      datenSetzen();
      map.setFilter(LAYER_AUSWAHL, auswahlFilter(aktuell.current.auswahl));
    });
    map.once("load", ausschnittMelden);
    map.on("moveend", ausschnittMelden);
    // Individual tile or font errors are not fatal: only log them.
    map.on("error", (e) => console.error("[MapLibre]", e.error ?? e));

    // Hit area larger than the symbol: finger 44 px, mouse tight.
    const treffer = (p: maplibregl.Point, rand: number) => {
      const punkt = map
        .queryRenderedFeatures([[p.x - rand, p.y - rand], [p.x + rand, p.y + rand]], { layers: [LAYER_KREIS, LAYER_RAUTE] })
        .map((f) => {
          const q = map.project((f.geometry as GeoJSON.Point).coordinates as [number, number]);
          return { id: f.properties.id as number, d: Math.hypot(q.x - p.x, q.y - p.y) };
        })
        .sort((a, b) => a.d - b.d)[0];
      if (punkt) return { id: punkt.id };
      const hex = map.queryRenderedFeatures(p, { layers: SECHSECK_LAYER })[0];
      return hex ? { hex: hex.properties as SechseckEigenschaften } : null;
    };

    map.on("click", (e) => {
      const grob = window.matchMedia("(pointer: coarse)").matches;
      const x = treffer(e.point, grob ? 22 : 8);
      hinweis.remove();
      if (!x) return aktuell.current.onAuswahl(null);
      const id = x.id ?? x.hex?.id;
      if (id !== undefined) return aktuell.current.onAuswahl(id);
      if (!x.hex) return;
      // Into the hexagon, at least one level further; for coincident
      // coordinates (e.g. rounded Safecast locations) directly to the individual stations.
      const { w, s, o, nord } = x.hex;
      const gleich = Math.abs(o - w) < 1e-6 && Math.abs(nord - s) < 1e-6;
      if (gleich) {
        map.easeTo({ center: [w, s], zoom: Math.max(PUNKTE_AB_ZOOM + 1, map.getZoom() + 2) });
        return;
      }
      const ziel = map.cameraForBounds([[w, s], [o, nord]], { padding: 60, maxZoom: 9 });
      map.easeTo({
        center: ziel?.center ?? e.lngLat,
        zoom: Math.max(Math.min(ziel?.zoom ?? 0, map.getZoom() + 4), map.getZoom() + 1.5),
      });
    });

    const hinweis = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 12, className: "karte-hinweis" });
    if (window.matchMedia("(hover: hover)").matches) {
      let frame = 0;
      map.on("mousemove", (e) => {
        cancelAnimationFrame(frame);
        frame = requestAnimationFrame(() => {
          if (!karte.current || map.isMoving()) return;
          const x = treffer(e.point, 4);
          map.getCanvas().style.cursor = x ? "pointer" : "";
          if (!x) return void hinweis.remove();
          const a = aktuell.current;
          const s = a.nachId.get((x.id ?? x.hex?.id)!);
          const text = s
            ? `${stationsName(s.name)}: ${
                s.status === "pruefung"
                  ? `${formatMesswert(s, a.locale)} (${a.t("station.pruefung")})`
                  : `${formatMesswert(s, a.locale)} (${s.status === "veraltet" ? a.t("liste.veraltet") : formatProzent(abweichung(s), a.locale)})`
              }`
            : a.t("karte.sechseck", {
                n: x.hex!.n,
                wert:
                  x.hex!.v === undefined
                    ? "–"
                    : a.ansicht === "veraenderung"
                      ? formatProzent(x.hex!.v, a.locale)
                      : formatMesswert({ wert: x.hex!.v, cpm: false }, a.locale),
              });
          hinweis.setLngLat(e.lngLat).setText(text).addTo(map);
        });
      });
      map.on("mouseout", () => hinweis.remove());
      map.on("movestart", () => hinweis.remove());
    }

    return () => {
      bereit.current = false;
      karte.current = null;
      map.remove();
    };
    // The map is created once; changes go through the effects below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(datenSetzen, [punktDaten, hexDaten]);

  // Colors, language or light/dark: swap the style as a diff, then set the data.
  const ersterStil = useRef(true);
  useEffect(() => {
    if (ersterStil.current) {
      ersterStil.current = false;
      return;
    }
    if (!karte.current) return;
    const anwenden = () => {
      karte.current?.setStyle(stil(), { diff: true });
      datenSetzen();
    };
    if (bereit.current) anwenden();
    else karte.current.once("style.load", anwenden);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [modus, locale, ansicht, punktForm]);

  useEffect(() => {
    if (bereit.current) karte.current?.setFilter(LAYER_AUSWAHL, auswahlFilter(auswahl));
  }, [auswahl]);

  useImperativeHandle(ref, () => ({
    projektion: () => {
      const map = karte.current;
      if (!map) return null;
      const rand = map.getContainer().getBoundingClientRect();
      return {
        zoom: map.getZoom(),
        punkt: (lon, lat) => {
          const p = map.project([lon, lat]);
          const [x, y] = [rand.x + p.x, rand.y + p.y];
          // Do not let anything land on the list, sheet or controls.
          return map.getContainer().contains(document.elementFromPoint(x, y)) ? [x, y] : null;
        },
      };
    },
    zoomen: (r) => void (r > 0 ? karte.current?.zoomIn() : karte.current?.zoomOut()),
    zeige: (lon, lat, minZoom) => {
      const map = karte.current;
      if (!map) return;
      map.flyTo({ center: [lon, lat], zoom: Math.max(map.getZoom(), minZoom), offset: versatz(), speed: 2 });
    },
    standort: (lon, lat, zoom) => {
      standort.current = {
        type: "FeatureCollection",
        features: [{ type: "Feature", properties: {}, geometry: { type: "Point", coordinates: [lon, lat] } }],
      };
      datenSetzen();
      karte.current?.flyTo({ center: [lon, lat], zoom, speed: 2 });
    },
  }));

  return <div ref={container} className="karte-map" />;
}
