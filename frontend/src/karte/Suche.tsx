/** Place search on the map: input field with a suggestion list (ARIA combobox). */
import { useEffect, useId, useState, type KeyboardEvent } from "react";
import { useI18n } from "../i18n";
import { falten, ortSuchen, type Ort } from "./orte";

type Stand = "leer" | "laden" | "fertig" | "fehler";

export function Suche({ onOrt }: { onOrt: (ort: Ort) => void }) {
  const { t, locale } = useI18n();
  const id = useId();
  const [text, setText] = useState("");
  const [offen, setOffen] = useState(false);
  const [treffer, setTreffer] = useState<Ort[]>([]);
  const [stand, setStand] = useState<Stand>("leer");
  const [aktiv, setAktiv] = useState(0);

  useEffect(() => {
    setAktiv(0);
    if ([...falten(text)].length < 2) {
      setTreffer([]);
      setStand("leer");
      return;
    }
    let gilt = true;
    setStand("laden");
    ortSuchen(text, locale).then(
      (o) => {
        if (!gilt) return;
        setTreffer(o);
        setStand("fertig");
      },
      () => {
        if (!gilt) return;
        setTreffer([]);
        setStand("fehler");
      },
    );
    return () => {
      gilt = false;
    };
  }, [text, locale]);

  const waehlen = (o: Ort) => {
    setText(o.name);
    setOffen(false);
    onOrt(o);
  };

  const zeigen = offen && stand !== "leer";
  const liste = zeigen && treffer.length > 0;
  const hinweis =
    stand === "fehler" ? t("suche.fehler") : stand === "fertig" && !treffer.length ? t("suche.nichts") : null;

  const taste = (e: KeyboardEvent) => {
    if (e.key === "Escape") {
      if (offen) setOffen(false);
      else setText("");
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      setOffen(true);
      if (treffer.length) setAktiv((aktiv + (e.key === "ArrowDown" ? 1 : -1) + treffer.length) % treffer.length);
    } else if (e.key === "Enter" && liste) {
      e.preventDefault();
      waehlen(treffer[aktiv]);
    }
  };

  return (
    <div className="suche" role="search" onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && setOffen(false)}>
      <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
        <circle cx="8.5" cy="8.5" r="5.5" />
        <path d="M13 13l4.5 4.5" />
      </svg>
      <input
        type="text"
        role="combobox"
        aria-label={t("suche.label")}
        aria-autocomplete="list"
        aria-expanded={liste}
        aria-controls={`${id}-liste`}
        aria-activedescendant={liste ? `${id}-${aktiv}` : undefined}
        placeholder={t("suche.platzhalter")}
        autoComplete="off"
        spellCheck={false}
        enterKeyHint="search"
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setOffen(true);
        }}
        onFocus={() => setOffen(true)}
        onKeyDown={taste}
      />
      <div className="suche-liste" hidden={!liste}>
        <ul role="listbox" id={`${id}-liste`} aria-label={t("suche.label")}>
          {treffer.map((o, i) => (
            <li
              key={`${o.name}${o.lat}${o.lon}`}
              id={`${id}-${i}`}
              role="option"
              aria-selected={i === aktiv}
              // Focus stays in the input field, otherwise the list closes before the click.
              onPointerDown={(e) => e.preventDefault()}
              onClick={() => waehlen(o)}
            >
              <span>{o.name}</span>
              {o.zusatz && <small>{o.zusatz}</small>}
            </li>
          ))}
        </ul>
        <p>{t("suche.herkunft")}</p>
      </div>
      <p className="suche-hinweis" role="status" hidden={!zeigen || !hinweis}>
        {zeigen && hinweis}
      </p>
    </div>
  );
}
