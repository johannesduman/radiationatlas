/**
 * i18n — simple dictionary (no library).
 *
 * WHY: Vite+React SPA without Next.js; for ~5 pages with static text,
 * our own context + hook + JSON dictionaries are enough. No new
 * dependency (fits the self-hosting philosophy). EN is the default, DE in addition.
 *
 * Usage in components:
 *   const { t, locale } = useI18n();
 *   <h1>{t("methodik.titel")}</h1>
 *   {t("quellen.aktive.titel", { n: 5 })}  → "Aktive Quellen (5)"
 *
 * Fallback order: current locale → DE → raw key (fallthrough,
 * so that missing keys are visible in the UI and not silently empty).
 *
 * The language comes from the address (/de/… is German), see seiten.ts.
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
  /** Translates a key with optional {var} interpolation. */
  t: (key: string, vars?: Record<string, string | number>) => string;
}

const I18nContext = createContext<I18nContextValue | null>(null);

export function I18nProvider({ locale = "en", children }: { locale?: Locale; children: ReactNode }) {
  // Inform einstufung.ts (pure functions, without React access) about the
  // locale. Already during rendering: an effect would only run after the children,
  // and their labels would remain in the old language.
  setEinstufungLocale(locale);

  // Keep <html lang> in sync (screen readers). The layout sets the title per page.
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
