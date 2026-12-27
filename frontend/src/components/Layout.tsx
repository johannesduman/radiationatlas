import { Suspense, useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { useTheme } from "../theme";
import { useI18n } from "../i18n";
import { Hinweisbanner } from "./Hinweisbanner";
import { Fusszeile } from "./Fusszeile";
import { Logo } from "./Logo";
import { Ladezustand } from "./Zustand";
import { CreatorCorner } from "./CreatorCorner";
import { andereFassung, pfad, SEITEN, seiteZu } from "../seiten";

/**
 * App-Layout: Header (Marke + Navigation + Sprache + Theme), <Outlet/>, Footer.
 * Auf schmalen Fenstern steckt die Navigation in einem Menü; auf der Karte am
 * Handy ersetzt dessen unterer Teil die Fußzeile.
 */
export function Layout() {
  const { modus, toggle } = useTheme();
  const { t, locale } = useI18n();
  const { pathname } = useLocation();
  const seite = seiteZu(pathname);
  const istKarte = seite === "karte";
  const [menueOffen, setMenueOffen] = useState(false);
  const kopf = useRef<HTMLElement>(null);
  const menueKnopf = useRef<HTMLButtonElement>(null);

  useEffect(() => setMenueOffen(false), [pathname]);
  useEffect(() => {
    const { titel, beschreibung } = SEITEN[seite ?? "karte"][locale];
    document.title = titel;
    document.querySelector('meta[name="description"]')?.setAttribute("content", beschreibung);
  }, [seite, locale]);
  useEffect(() => {
    if (!menueOffen) return;
    // Die Links stehen im Dokument vor dem Menüknopf: ohne Sprung liefe Tab an ihnen vorbei.
    kopf.current?.querySelector<HTMLElement>("nav a")?.focus();
    const klick = (e: PointerEvent) => {
      if (!kopf.current?.contains(e.target as Node)) setMenueOffen(false);
    };
    const taste = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setMenueOffen(false);
      menueKnopf.current?.focus();
    };
    document.addEventListener("pointerdown", klick);
    document.addEventListener("keydown", taste);
    return () => {
      document.removeEventListener("pointerdown", klick);
      document.removeEventListener("keydown", taste);
    };
  }, [menueOffen]);

  return (
    <div className={istKarte ? "app-layout app-layout--karte" : "app-layout"}>
      <header className="app-header" ref={kopf}>
        <Link to={pfad("karte", locale)} className="marke">
          <Logo />
          RadiationAtlas
        </Link>
        <nav id="hauptnavigation" aria-label={t("layout.nav.aria")} data-offen={menueOffen}>
          <NavLink to={pfad("karte", locale)} end>
            {t("nav.karte")}
          </NavLink>
          <NavLink to={pfad("einfach", locale)}>{t("nav.einfach")}</NavLink>
          <NavLink to={pfad("quellen", locale)}>{t("nav.quellen")}</NavLink>
          <NavLink to={pfad("ueber", locale)}>{t("nav.ueber")}</NavLink>
          <div className="nav-fuss">
            <Fusszeile />
          </div>
        </nav>
        <Link
          className="sprach-toggle"
          to={andereFassung(pathname)}
          hrefLang={locale === "de" ? "en" : "de"}
          // Der sichtbare Text gehört in den Namen (Sprachsteuerung, WCAG 2.5.3).
          aria-label={`${t(`layout.sprache.${locale === "de" ? "en" : "de"}`)}: ${t("layout.sprache.aria", { locale: t(`layout.sprache.${locale}`) })}`}
          title={t("layout.sprache.aria", { locale: t(`layout.sprache.${locale}`) })}
        >
          {locale === "de" ? t("layout.sprache.en") : t("layout.sprache.de")}
        </Link>
        <button
          className="theme-toggle"
          onClick={toggle}
          aria-label={`${t(`layout.theme.${modus === "hell" ? "dunkel" : "hell"}`)}: ${t("layout.theme.aria", { modus: t(`layout.modus.${modus}`) })}`}
          aria-pressed={modus === "dunkel"}
        >
          {/* Sonne und Mond als Zeichnung: Emojis sehen auf jedem Gerät anders aus. */}
          <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round">
            {modus === "hell" ? (
              <path d="M15.5 12.5A6.5 6.5 0 017.5 4.5a6.5 6.5 0 108 8z" />
            ) : (
              <path d="M10 6.5a3.5 3.5 0 100 7 3.5 3.5 0 000-7zM10 2v1.5M10 16.5V18M2 10h1.5M16.5 10H18M4.3 4.3l1.1 1.1M14.6 14.6l1.1 1.1M15.7 4.3l-1.1 1.1M5.4 14.6l-1.1 1.1" />
            )}
          </svg>
          {modus === "hell" ? t("layout.theme.dunkel") : t("layout.theme.hell")}
        </button>
        <button
          ref={menueKnopf}
          className="menue-knopf"
          onClick={() => setMenueOffen(!menueOffen)}
          aria-expanded={menueOffen}
          aria-controls="hauptnavigation"
        >
          {t("layout.menue")}
        </button>
      </header>
      <Hinweisbanner />
      <main className="app-main">
        <Suspense fallback={<div className="seite"><Ladezustand text={t("layout.laden")} /></div>}>
          <Outlet />
        </Suspense>
      </main>
      <footer className="app-footer">
        <Fusszeile />
      </footer>
      <CreatorCorner isMapPage={istKarte} />
    </div>
  );
}
