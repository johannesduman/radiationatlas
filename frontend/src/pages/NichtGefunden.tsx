/**
 * 404 error page: short, calm, with an inverted 404 figure, clear ways
 * back and a reference to official authorities.
 */
import { Link } from "react-router-dom";
import { useI18n } from "../i18n";
import { pfad } from "../seiten";

export function NichtGefunden() {
  const { t, locale } = useI18n();
  return (
    <div className="seite seite--schmal">
      <section className="fehler-ansicht">
        <span className="nummer-badge">{t("nichtgefunden.code")}</span>
        <h1>{t("nichtgefunden.titel")}</h1>
        <p className="fehler-ansicht-text">{t("nichtgefunden.text")}</p>
        <div className="fehler-aktionen">
          <Link to={pfad("karte", locale)} className="aktion-btn aktion-btn--primaer">
            {t("nichtgefunden.link")}
          </Link>
          <Link to={pfad("einfach", locale)} className="aktion-btn">
            {t("nav.einfach")}
          </Link>
          <Link to={`${pfad("ueber", locale)}#fehler-melden`} className="aktion-btn">
            {t("fuss.fehler")}
          </Link>
        </div>
        <p className="fehler-hinweis-amtlich">
          {t("nichtgefunden.ereignis")}{" "}
          <Link to={pfad("amtlich", locale)}>{t("fuss.amtlich")}</Link>
        </p>
      </section>
    </div>
  );
}
