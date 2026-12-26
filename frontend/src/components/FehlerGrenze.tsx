/**
 * Kurze, sachliche Fehlerseite für unerwartete Laufzeit- oder Routingfehler.
 * Wird als errorElement im Router und als Fallback genutzt.
 */
import { isRouteErrorResponse, Link, useLocation, useRouteError } from "react-router-dom";
import { I18nProvider, useI18n } from "../i18n";
import { pfad, spracheVon } from "../seiten";
import { Logo } from "./Logo";

function FehlerInhalt({ status }: { status?: number }) {
  const { t, locale } = useI18n();
  const ist404 = status === 404;

  return (
    <div className="app-layout">
      <header className="app-header">
        <Link to={pfad("karte", locale)} className="marke">
          <Logo />
          RadiationAtlas
        </Link>
      </header>
      <main className="app-main">
        <div className="seite seite--schmal">
          <section className="fehler-ansicht" role="alert">
            <span className="nummer-badge">
              {status ? String(status) : t("fehlerseite.code")}
            </span>
            <h1>{ist404 ? t("nichtgefunden.titel") : t("fehlerseite.titel")}</h1>
            <p className="fehler-ansicht-text">
              {ist404 ? t("nichtgefunden.text") : t("fehlerseite.text")}
            </p>
            <div className="fehler-aktionen">
              <Link to={pfad("karte", locale)} className="aktion-btn aktion-btn--primaer">
                {t("fehlerseite.karte")}
              </Link>
              {!ist404 && (
                <button
                  type="button"
                  className="aktion-btn"
                  onClick={() => window.location.reload()}
                >
                  {t("fehlerseite.neuladen")}
                </button>
              )}
            </div>
            <p className="fehler-hinweis-amtlich">
              {t("nichtgefunden.ereignis")}{" "}
              <Link to={pfad("amtlich", locale)}>{t("fuss.amtlich")}</Link>
            </p>
          </section>
        </div>
      </main>
    </div>
  );
}

export function FehlerGrenze() {
  const fehler = useRouteError();
  const { pathname } = useLocation();
  const status = isRouteErrorResponse(fehler) ? fehler.status : undefined;
  return (
    <I18nProvider locale={spracheVon(pathname)}>
      <FehlerInhalt status={status} />
    </I18nProvider>
  );
}
