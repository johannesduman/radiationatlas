/** Barrierefreiheit (/accessibility, /de/barrierefreiheit). */
import { useI18n } from "../i18n";

const PUNKTE = [1, 2, 3, 4, 5, 6, 7].map((n) => `methodik.barriere.${n}`);

export function Barrierefreiheit() {
  const { t } = useI18n();
  return (
    <div className="seite">
      <h1>{t("methodik.barriere.titel")}</h1>
      <p>{t("methodik.barriere.intro")}</p>
      <ul>
        {PUNKTE.map((k) => (
          <li key={k}>{t(k)}</li>
        ))}
      </ul>
      <p>{t("methodik.barriere.melden")}</p>
    </div>
  );
}
