/**
 * i18n — einfaches Dictionary (keine Library).
 *
 * WARUM: Vite+React SPA ohne Next.js; für ~5 Seiten mit statischem Text
 * reicht ein eigener Context + Hook + JSON-Dictionaries. Keine neue
 * Dependency (passt zur Selbsthost-Philosophie). EN ist Standard, DE dazu.
 *
 * Nutzung in Komponenten:
 *   const { t, locale } = useI18n();
 *   <h1>{t("methodik.titel")}</h1>
 *   {t("quellen.aktive.titel", { n: 5 })}  → "Aktive Quellen (5)"
 *
 * Fallback-Reihenfolge: aktuelle Locale → DE → Roh-Key (fallthrough,
 * damit fehlende Keys im UI sichtbar sind und nicht stillschweigend leer).
 *
 * Die Sprache kommt aus der Adresse (/de/… ist Deutsch), siehe seiten.ts.
 */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  type ReactNode,
} from "react";
import { de } from "./locales/de";
import { en } from "./locales/en";
import { setEinstufungLocale } from "../einstufung";
import type { Locale } from "../seiten";

export type { Locale };

const DICTS: Record<Locale, Record<string, string>> = { de, en };

interface I18nContextValue {
  locale: Locale;
  /** Übersetzt einen Key mit optionaler {var}-Interpolation. */
  t: (key: string, vars?: Record<string, string | number>) => string;
}

const I18nContext = createContext<I18nContextValue | null>(null);

export function I18nProvider({ locale = "en", children }: { locale?: Locale; children: ReactNode }) {
  // einstufung.ts (reine Funktionen, ohne React-Zugang) über die Locale
  // informieren. Schon beim Rendern: Ein Effekt käme erst nach den Kindern dran,
  // und deren Labels blieben in der alten Sprache stehen.
  setEinstufungLocale(locale);

  // <html lang> synchron halten (Screenreader). Titel setzt das Layout je Seite.
  useEffect(() => {
    document.documentElement.lang = locale;
  }, [locale]);

  const t = useCallback(
    (key: string, vars?: Record<string, string | number>) => {
      const dict = DICTS[locale];
      let str = dict[key] ?? (de as Record<string, string>)[key] ?? key;
      if (vars) {
        for (const [k, v] of Object.entries(vars)) {
          str = str.replace(new RegExp(`\\{${k}\\}`, "g"), String(v));
        }
      }
      return str;
    },
    [locale],
  );

  return (
    <I18nContext.Provider value={{ locale, t }}>
      {children}
    </I18nContext.Provider>
  );
}

export function useI18n(): I18nContextValue {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n muss innerhalb von I18nProvider verwendet werden");
  return ctx;
}
