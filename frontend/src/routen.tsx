import type { ComponentType } from "react";
import { Navigate, useLocation, type RouteObject } from "react-router-dom";
import { Layout } from "./components/Layout";
import { FehlerGrenze } from "./components/FehlerGrenze";
import { I18nProvider } from "./i18n";
import { pfad, SEITEN_IDS, spracheVon, type SeitenId } from "./seiten";

export type Ansicht = SeitenId | "station" | "nichtGefunden";

function Wurzel() {
  const { pathname } = useLocation();
  return (
    <I18nProvider locale={spracheVon(pathname)}>
      <Layout />
    </I18nProvider>
  );
}

/** The same routes in the browser (lazy-loaded) and at build time (direct). */
export function routen(ansichten: Record<Ansicht, ComponentType>): RouteObject[] {
  const element = (a: Ansicht) => {
    const Seite = ansichten[a];
    return <Seite />;
  };
  return [
    {
      path: "/",
      element: <Wurzel />,
      errorElement: <FehlerGrenze />,
      children: [
        ...SEITEN_IDS.flatMap((id) => (["en", "de"] as const).map((l) => ({ path: pfad(id, l), element: element(id) }))),
        // Redirects after moving the methodology page into the learning section.
        { path: "/methodology", element: <Navigate to={pfad("methodik", "en")} replace /> },
        { path: "/de/methodik", element: <Navigate to={pfad("methodik", "de")} replace /> },
        { path: "station/:id", element: element("station") },
        { path: "de/station/:id", element: element("station") },
        { path: "*", element: element("nichtGefunden") },
      ],
    },
  ];
}
