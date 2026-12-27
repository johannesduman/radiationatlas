/**
 * Sub-navigation of the learning section ("Simply explained" / „Strahlung verstehen“):
 * switches between the learning page and the subpage „Methodik“.
 */
import { NavLink } from "react-router-dom";
import { useI18n } from "../i18n";
import { pfad } from "../seiten";

export function LernNav() {
  const { t, locale } = useI18n();
  return (
    <nav className="lern-nav" aria-label={t("lern.nav.aria")}>
      <NavLink to={pfad("einfach", locale)} end>
        {t("lern.nav.grundlagen")}
      </NavLink>
      <NavLink to={pfad("methodik", locale)} end>
        {t("nav.methodik")}
      </NavLink>
    </nav>
  );
}
