/** Legend: narrow color bar with tick marks, plus the meaning of the shapes. */
import type { FarbModus } from "../einstufung";
import { useI18n } from "../i18n";
import { SKALEN, skalaVerlauf, type Ansicht } from "./skala";

function markeText(ansicht: Ansicht, wert: number, locale: string): string {
  return new Intl.NumberFormat(locale, ansicht === "veraenderung" ? { signDisplay: "exceptZero" } : {}).format(wert);
}

export function Legende({ ansicht, modus }: { ansicht: Ansicht; modus: FarbModus }) {
  const { t, locale } = useI18n();
  const marken = SKALEN[ansicht].marken;
  return (
    <section className="legende" aria-label={t("legende.aria")}>
      <p className="legende-titel">{t(`legende.titel.${ansicht}`)}</p>
      <div className="legende-balken" style={{ background: skalaVerlauf(ansicht, modus) }} aria-hidden="true" />
      <ol className="legende-marken" aria-label={t("legende.marken")}>
        {marken.map((m) => (
          <li key={m}>{markeText(ansicht, m, locale)}</li>
        ))}
      </ol>
      <div className="legende-zeile">
        <p className="legende-hinweis">{t("legende.hinweis")}</p>
        <details className="legende-formen">
          <summary>{t("legende.formen")}</summary>
          <ul>
            <li>
              <svg viewBox="0 0 20 20" aria-hidden="true">
                <circle cx="10" cy="10" r="4.5" fill="currentColor" />
                <circle cx="10" cy="10" r="8" fill="none" stroke="currentColor" strokeWidth="2" />
              </svg>
              {t("legende.ring")}
            </li>
            <li>
              <svg viewBox="0 0 20 20" aria-hidden="true">
                <path d="M10 2l8 8-8 8-8-8z" fill="currentColor" />
              </svg>
              {t("legende.raute")}
            </li>
            <li>
              <svg viewBox="0 0 20 20" aria-hidden="true">
                <circle cx="10" cy="10" r="6" fill="currentColor" opacity="0.3" />
              </svg>
              {t(`legende.hohl.${ansicht}`)}
            </li>
            <li>
              <svg viewBox="0 0 20 20" aria-hidden="true">
                <path d="M10 1.5l7.4 4.25v8.5L10 18.5l-7.4-4.25v-8.5z" fill="currentColor" opacity="0.45" />
              </svg>
              {t("legende.sechseck")}
            </li>
          </ul>
        </details>
      </div>
    </section>
  );
}
