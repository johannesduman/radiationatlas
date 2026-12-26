import { lazy, type ComponentType } from "react";
import { createBrowserRouter, RouterProvider } from "react-router-dom";
import { routen, type Ansicht } from "./routen";
import { seiteZu } from "./seiten";

// Code-Splitting je Route: jede Seite wird ein eigener Chunk.
// MapLibre (~1,4 MB) landet so nur im KartenSeite-Chunk und wird nur geladen,
// wenn die Karte wirklich aufgerufen wird — alle anderen Seiten bleiben klein.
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
 * Die erste Seite wird vorab geladen: Beim Übernehmen des Vorab-HTML darf sie
 * nicht erst nachladen, sonst wirft React das fertige HTML weg.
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
  // Cloud-Vorschau: SPA läuft unter <basePath>/, Vite --base setzt BASE_URL.
  // Lokaler dev: BASE_URL = "/" → kein basename.
  const router = createBrowserRouter(routen(ansichten), { basename: import.meta.env.BASE_URL });
  return function App() {
    return <RouterProvider router={router} />;
  };
}
