/** Legal notice (/legal-notice, /de/impressum). Needs no backend. */
import { BETREIBER } from "../betreiber";
import { CHAT_OPEN_EVENT } from "../components/CreatorCorner";
import { useI18n } from "../i18n";

export function Impressum() {
  const { t } = useI18n();
  return (
    <div className="seite">
      <h1>{t("methodik.impressum.titel")}</h1>
      <p>{t("methodik.impressum.tmg")}</p>
      <p style={{ fontWeight: 600 }}>{t("methodik.impressum.name")}</p>
      <p style={{ whiteSpace: "pre-line" }}>{t("methodik.impressum.anschrift")}</p>
      <p>{t("methodik.impressum.kontakt")}</p>
      {/* Second contact channel according to § 5 DDG */}
      <p>
        {t("impressum.chat.text")}{" "}
        <button type="button" className="knopf" onClick={() => window.dispatchEvent(new Event(CHAT_OPEN_EVENT))}>
          {t("impressum.chat.knopf")}
        </button>
      </p>
      {BETREIBER.formular && (
        <p>
          <a href={BETREIBER.formular} target="_blank" rel="noopener noreferrer">
            {t("methodik.impressum.formular")}
          </a>
        </p>
      )}
      <p>{t("methodik.impressum.verantwortlich")}</p>
      <p>{t("methodik.impressum.projekt")}</p>
      <p>
        {t("impressum.warnungen")}{" "}
        <a href="https://warnung.bund.de/" target="_blank" rel="noopener noreferrer">warnung.bund.de</a>
      </p>
      <p>{t("impressum.fehler")}</p>
    </div>
  );
}
