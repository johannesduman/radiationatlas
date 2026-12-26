/**
 * Datenschutzerklärung (/privacy, /de/datenschutz). Muster: Vor eigenem Betrieb
 * prüfen und anpassen. Angaben zum Betreiber setzt betreiber.ts ein.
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
      {/* Eigener, fester Text — keine Nutzereingaben. */}
      <div className="rechtstext" dangerouslySetInnerHTML={{ __html: betreiberEinsetzen({ de, en }[locale]) }} />
    </div>
  );
}
