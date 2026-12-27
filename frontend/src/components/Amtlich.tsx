import { Link } from "react-router-dom";
import { AMT } from "../content/quellen";
import { useI18n } from "../i18n";
import { pfad } from "../seiten";

/** „Kein Warndienst“ right next to the reading, with the country's official authority. */
export function Amtlich({ quelle }: { quelle: string }) {
  const { t, locale } = useI18n();
  const amt = AMT[quelle]?.[locale];
  return (
    <>
      {t("station.kein_warndienst")}{" "}
      {amt ? (
        <a href={amt.url} target="_blank" rel="noopener noreferrer">{amt.name}</a>
      ) : (
        <Link to={pfad("amtlich", locale)}>{t("fuss.amtlich")}</Link>
      )}
    </>
  );
}
