import { StrictMode } from "react";
import { createRoot, hydrateRoot } from "react-dom/client";
import "@fontsource/manrope/400.css";
import "@fontsource/manrope/500.css";
import "@fontsource/manrope/600.css";
import "@fontsource/inter/400.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "@fontsource/ibm-plex-mono/400.css";
import "@fontsource/ibm-plex-mono/500.css";
import { appVorbereiten } from "./App";
import "./index.css";

const wurzel = document.getElementById("root")!;

appVorbereiten(location.pathname).then((App) => {
  const app = (
    <StrictMode>
      <App />
    </StrictMode>
  );
  // data-vorab nennt die Adresse, für die das HTML gebaut wurde.
  if (wurzel.dataset.vorab === location.pathname) hydrateRoot(wurzel, app);
  else createRoot(wurzel).render(app);
});
