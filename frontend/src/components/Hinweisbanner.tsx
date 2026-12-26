/**
 * Hinweisbanner auf jeder Seite, geschaltet über /hinweis.json.
 *
 * Die Datei liegt auf dem Server außerhalb des Images (tools/hinweis) und lässt
 * sich ohne Auslieferung ändern. Fehlt sie oder ist sie ungültig, erscheint
 * nichts. Der Inhalt ist reiner Text, nie HTML.
 */
import { useEffect, useState } from "react";
import { useI18n, type Locale } from "../i18n";

const ABSTAND_MS = 5 * 60 * 1000;

interface Hinweis {
  stand: string;
  de: string;
  en: string;
  link?: string;
  linktext?: Record<Locale, string>;
}

const text = (w: unknown): w is string => typeof w === "string" && w.trim() !== "";

/** Prüft die Datei; null, wenn sie abgeschaltet oder unvollständig ist. */
export function lesen(d: unknown): Hinweis | null {
  const h = d as (Partial<Hinweis> & { aktiv?: unknown }) | null;
  if (!h || h.aktiv !== true || !text(h.de) || !text(h.en)) return null;
  if (!text(h.stand) || Number.isNaN(Date.parse(h.stand))) return null;
  // Nur https: Ein javascript:-Link wäre ausführbar.
  const link = text(h.link) && h.link.startsWith("https://") && text(h.linktext?.de) && text(h.linktext?.en);
  return { stand: h.stand, de: h.de, en: h.en, ...(link ? { link: h.link, linktext: h.linktext } : {}) };
}

export function Hinweisbanner() {
  const { t, locale } = useI18n();
  const [hinweis, setHinweis] = useState<Hinweis | null>(null);

  useEffect(() => {
    let aktiv = true;
    const laden = async () => {
      try {
        const r = await fetch("/hinweis.json", { cache: "no-store" });
        const neu = r.ok ? lesen(await r.json().catch(() => null)) : null;
        if (aktiv) setHinweis(neu);
      } catch {
        // Kein Netz: Der zuletzt gelesene Hinweis bleibt stehen.
      }
    };
    void laden();
    const uhr = setInterval(laden, ABSTAND_MS);
    return () => {
      aktiv = false;
      clearInterval(uhr);
    };
  }, []);

  if (!hinweis) return null;
  const stand = new Intl.DateTimeFormat(locale, {
    dateStyle: "medium", timeStyle: "short", timeZone: "UTC",
  }).format(Date.parse(hinweis.stand));
  return (
    <aside className="hinweisbanner" role="status" aria-label={t("hinweis.aria")}>
      <p>
        {hinweis[locale]}{" "}
        {hinweis.link && (
          <a href={hinweis.link} target="_blank" rel="noopener noreferrer">
            {hinweis.linktext![locale]}
          </a>
        )}{" "}
        <small>{t("hinweis.stand", { zeit: stand })}</small>
      </p>
    </aside>
  );
}
