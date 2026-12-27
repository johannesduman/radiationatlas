/**
 * Notice banner on every page, controlled via /hinweis.json.
 *
 * The file is on the server outside the image (tools/hinweis) and can be changed
 * without a deployment. If it is missing or invalid, nothing appears. The
 * content is plain text, never HTML.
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

/** Checks the file; null if it is switched off or incomplete. */
export function lesen(d: unknown): Hinweis | null {
  const h = d as (Partial<Hinweis> & { aktiv?: unknown }) | null;
  if (!h || h.aktiv !== true || !text(h.de) || !text(h.en)) return null;
  if (!text(h.stand) || Number.isNaN(Date.parse(h.stand))) return null;
  // https only: a javascript: link would be executable.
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
        // No network: the last notice read stays in place.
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
