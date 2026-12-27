import { lazy, type ComponentType } from "react";
import { createBrowserRouter, RouterProvider } from "react-router-dom";
import { routen, type Ansicht } from "./routen";
import { seiteZu } from "./seiten";

// Code splitting per route: each page becomes its own chunk.
// This way MapLibre (~1.4 MB) ends up only in the KartenSeite chunk and is only
// loaded when the map is actually opened — all other pages stay small.
const LADER: Record<Ansicht, () => Promise<ComponentType>> = {
  karte: () => import("./pages/KartenSeite").then((m) => m.KartenSeite),
  station: () => import("./pages/Stationsdetail").then((m) => m.Stationsdetail),
  einfach: () => import("./pages/EinfachErklaert").then((m) => m.EinfachErklaert),
  quellen: () => import("./pages/Quellen").then((m) => m.Quellen),
  methodik: () => import("./pages/Methodik").then((m) => m.Methodik),
  ueber: () => import("./pages/UeberDasProjekt").then((m) => m.UeberDasProjekt),
  amtlich: () => import("./pages/AmtlicheStellen").then((m) => m.AmtlicheStellen),
  impressum: () => import("./pages/Impressum").then((m) => m.Impressum),
  datenschutz: () => import("./pages/Datenschutz").then((m) => m.Datenschutz),
  barrierefreiheit: () => import("./pages/Barrierefreiheit").then((m) => m.Barrierefreiheit),
  nichtGefunden: () => import("./pages/NichtGefunden").then((m) => m.NichtGefunden),
};

/**
 * The first page is loaded in advance: when taking over the prerendered HTML it
 * must not still have to load, otherwise React throws the finished HTML away.
 */
export async function appVorbereiten(pathname: string): Promise<ComponentType> {
  const erste = seiteZu(pathname);
  const fertig = erste ? await LADER[erste]() : null;
  const ansichten = Object.fromEntries(
    (Object.keys(LADER) as Ansicht[]).map((a) => [
      a,
      a === erste && fertig ? fertig : lazy(() => LADER[a]().then((C) => ({ default: C }))),
    ]),
  ) as Record<Ansicht, ComponentType>;
  // Cloud preview: the SPA runs under <basePath>/, Vite --base sets BASE_URL.
  // Local dev: BASE_URL = "/" → no basename.
  const router = createBrowserRouter(routen(ansichten), { basename: import.meta.env.BASE_URL });
  return function App() {
    return <RouterProvider router={router} />;
  };
}
