/** About the project (/about, /de/ueber). */
import { Link } from "react-router-dom";
import { useAnker } from "../anker";
import { BETREIBER } from "../betreiber";
import { useI18n } from "../i18n";
import { pfad } from "../seiten";

export function UeberDasProjekt() {
  const { t, locale } = useI18n();
  useAnker();
  const kontakt = (
    <>
      <a href={`mailto:${BETREIBER.email}`}>{BETREIBER.email}</a>{" "}
      {BETREIBER.formular && (
        <a href={BETREIBER.formular} target="_blank" rel="noopener noreferrer">
          {t("ueber.formular")}
        </a>
      )}
    </>
  );
  return (
    <div className="seite">
      <h1>{t("ueber.titel")}</h1>
      <p>{t("ueber.intro")}</p>
      <h2>{t("ueber.warum.titel")}</h2>
      <p>{t("ueber.warum")}</p>
      <h2>{t("ueber.wer.titel")}</h2>
      <p>{t("ueber.wer")}</p>
      <h2>{t("ueber.wie.titel")}</h2>
      <p>{t("ueber.wie")}</p>
      <h2>{t("ueber.von_uns.titel")}</h2>
      <p>{t("ueber.von_uns")}</p>
      <h2>{t("ueber.grenzen.titel")}</h2>
      <ul>
        {[1, 2, 3, 4, 5].map((n) => (
          <li key={n}>{t(`ueber.grenzen.${n}`)}</li>
        ))}
      </ul>
      <p>
        {t("ueber.ereignis")} <Link to={pfad("amtlich", locale)}>{t("fuss.amtlich")}</Link>.
      </p>
      <h2 id="fehler-melden">{t("fuss.fehler")}</h2>
      <p>{t("ueber.fehler")}</p>
      <p>{kontakt}</p>
      <h2>{t("ueber.presse.titel")}</h2>
      <p>{t("ueber.presse")}</p>
      <p>{kontakt}</p>
    </div>
  );
}
