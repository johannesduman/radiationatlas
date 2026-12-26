/** Baut das HTML der Textseiten (scripts/vorab.mjs). */
import { StrictMode, type ComponentType } from "react";
import { renderToString } from "react-dom/server";
import { createStaticHandler, createStaticRouter, StaticRouterProvider } from "react-router-dom";
import { EinfachErklaert } from "./pages/EinfachErklaert";
import { Methodik } from "./pages/Methodik";
import { NichtGefunden } from "./pages/NichtGefunden";
import { Quellen } from "./pages/Quellen";
import { Stationsdetail } from "./pages/Stationsdetail";
import { AmtlicheStellen } from "./pages/AmtlicheStellen";
import { Barrierefreiheit } from "./pages/Barrierefreiheit";
import { Datenschutz } from "./pages/Datenschutz";
import { Impressum } from "./pages/Impressum";
import { UeberDasProjekt } from "./pages/UeberDasProjekt";
import { routen, type Ansicht } from "./routen";

export { pfad, SEITEN, SEITEN_IDS } from "./seiten";

// Die Karte wird nicht vorab gebaut: MapLibre braucht den Browser.
const ansichten: Record<Ansicht, ComponentType> = {
  karte: () => null,
  station: Stationsdetail,
  einfach: EinfachErklaert,
  quellen: Quellen,
  methodik: Methodik,
  ueber: UeberDasProjekt,
  amtlich: AmtlicheStellen,
  impressum: Impressum,
  datenschutz: Datenschutz,
  barrierefreiheit: Barrierefreiheit,
  nichtGefunden: NichtGefunden,
};

export async function rendern(adresse: string): Promise<string> {
  const handler = createStaticHandler(routen(ansichten));
  const kontext = await handler.query(new Request(new URL(adresse, "https://radiationatlas.org")));
  if (kontext instanceof Response) throw new Error(`Umleitung bei ${adresse}`);
  // hydrate={false}: sonst ein Inline-Skript, das die CSP blockiert.
  return renderToString(
    <StrictMode>
      <StaticRouterProvider router={createStaticRouter(handler.dataRoutes, kontext)} context={kontext} hydrate={false} />
    </StrictMode>,
  );
}
