/** Filter. Wirkt auf Karte und Liste in jeder Zoomstufe. */
import type { ReactNode } from "react";
import type { Source } from "../api/types";
import { quelleFeld } from "../content/quellen";
import { useI18n } from "../i18n";
import { anzahlFilter, FILTER_LEER, type KartenFilter } from "./daten";

interface Props {
  id: string;
  /** Nur Quellen, von denen Stationen auf der Karte sind. */
  quellen: Source[];
  filter: KartenFilter;
  onFilter: (f: KartenFilter) => void;
}

/** Ländername in der Seitensprache; „weltweit" u. Ä. bleibt unverändert. */
export function landName(code: string, locale: string): string {
  if (!/^[A-Z]{2}$/.test(code)) return code;
  return new Intl.DisplayNames(locale, { type: "region" }).of(code) ?? code;
}

export function Filter({ id, quellen, filter, onFilter }: Props) {
  const { t, locale } = useI18n();
  const laender = [...new Set(quellen.map((q) => q.land))];

  const wahl = (feld: keyof KartenFilter, optionen: ReactNode) => (
    <label>
      <span>{t(`filter.${feld}`)}</span>
      <select value={filter[feld]} onChange={(e) => onFilter({ ...filter, [feld]: e.target.value })}>
        {optionen}
      </select>
    </label>
  );
  const alle = <option value="alle">{t("filter.alle")}</option>;

  return (
    <div className="filter" id={id}>
      <div className="filter-felder">
        {wahl("zeit", (["24h", "7t", "30t"] as const).map((z) => <option key={z} value={z}>{t(`filter.zeit.${z}`)}</option>))}
        {wahl("land", <>{alle}{laender.map((l) => <option key={l} value={l}>{l === "weltweit" ? t("quellen.land.weltweit") : landName(l, locale)}</option>)}</>)}
        {wahl("quelle", <>{alle}{quellen.map((q) => <option key={q.id} value={q.id}>{quelleFeld(q, "name", locale) ?? q.name}</option>)}</>)}
        {wahl("einheit", <>{alle}<option value="usvh">µSv/h</option><option value="cpm">CPM</option></>)}
      </div>
      {anzahlFilter(filter) > 0 && (
        <button type="button" className="filter-reset" onClick={() => onFilter(FILTER_LEER)}>
          {t("filter.reset")}
        </button>
      )}
    </div>
  );
}
