import { Link } from "react-router-dom";
import { useI18n } from "../i18n";
import { pfad } from "../seiten";

/** Dieselben Links unten auf jeder Seite und, auf schmalen Fenstern, im Menü. */
export function Fusszeile() {
  const { t, locale } = useI18n();
  return (
    <>
      <span>{t("fuss.kein_warndienst")}</span>
      <Link to={pfad("amtlich", locale)}>{t("fuss.amtlich")}</Link>
      <Link to={`${pfad("ueber", locale)}#fehler-melden`}>{t("fuss.fehler")}</Link>
      <Link to={pfad("impressum", locale)}>{t("fuss.impressum")}</Link>
      <Link to={pfad("datenschutz", locale)}>{t("fuss.datenschutz")}</Link>
      <Link to={pfad("barrierefreiheit", locale)}>{t("fuss.barrierefreiheit")}</Link>
    </>
  );
}
