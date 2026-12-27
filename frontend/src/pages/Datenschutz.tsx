/**
 * Privacy policy (/privacy, /de/datenschutz). Template: check and adapt before
 * operating your own instance. betreiber.ts inserts the operator details.
 */
import de from "../content/datenschutz.de.html?raw";
import en from "../content/datenschutz.en.html?raw";
import { betreiberEinsetzen } from "../betreiber";
import { useI18n } from "../i18n";

export function Datenschutz() {
  const { t, locale } = useI18n();
  return (
    <div className="seite">
      <h1>{t("methodik.datenschutz.titel")}</h1>
      {/* Our own, fixed text — no user input. */}
      <div className="rechtstext" dangerouslySetInnerHTML={{ __html: betreiberEinsetzen({ de, en }[locale]) }} />
    </div>
  );
}
