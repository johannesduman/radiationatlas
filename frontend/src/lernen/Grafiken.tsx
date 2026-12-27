/**
 * SVG illustrations for the learning section („Strahlung verstehen“).
 * Rendered purely locally, without external assets; they respond to light and dark
 * mode via CSS variables. All numbers are based on BfS, ODLinfo and UNSCEAR.
 */
import { useI18n } from "../i18n";

/** 1. Electromagnetic spectrum: non-ionizing vs. ionizing. */
export function SpektrumGrafik() {
  const { t } = useI18n();
  const stufen = [
    { x: 10, w: 115, key: "lernen.grafik.spektrum.radio", ion: false },
    { x: 130, w: 115, key: "lernen.grafik.spektrum.mikro", ion: false },
    { x: 250, w: 115, key: "lernen.grafik.spektrum.licht", ion: false },
    { x: 375, w: 115, key: "lernen.grafik.spektrum.roentgen", ion: true },
    { x: 495, w: 115, key: "lernen.grafik.spektrum.gamma", ion: true },
  ];
  return (
    <figure className="lern-grafik">
      <svg viewBox="0 0 620 128" role="img" aria-label={t("lernen.grafik.spektrum.aria")}>
        <text x="10" y="18" fill="var(--text-mute)" fontSize="12" fontWeight="600">
          {t("lernen.grafik.spektrum.nicht_ion")}
        </text>
        <text x="375" y="18" fill="var(--logo-akzent)" fontSize="12" fontWeight="700">
          {t("lernen.grafik.spektrum.ion")}
        </text>
        <line x1="370" y1="6" x2="370" y2="108" stroke="var(--logo-akzent)" strokeWidth="2" strokeDasharray="4 4" />
        {stufen.map((s) => (
          <g key={s.key}>
            <rect
              x={s.x}
              y={30}
              width={s.w}
              height={48}
              rx={6}
              fill={s.ion ? "var(--logo-akzent)" : "var(--bg-card)"}
              fillOpacity={s.ion ? 0.18 : 1}
              stroke={s.ion ? "var(--logo-akzent)" : "var(--rand)"}
              strokeWidth={s.ion ? 1.8 : 1}
            />
            <text
              x={s.x + s.w / 2}
              y={58}
              textAnchor="middle"
              fill="var(--text)"
              fontSize="12.5"
              fontWeight={s.ion ? "600" : "400"}
            >
              {t(s.key as never)}
            </text>
          </g>
        ))}
        {/* Energy arrow at the bottom */}
        <line x1="14" y1="100" x2="598" y2="100" stroke="var(--text-mute)" strokeWidth="1.5" />
        <polygon points="606,100 596,95 596,105" fill="var(--text-mute)" />
        <text x="310" y="119" textAnchor="middle" fill="var(--text-mute)" fontSize="11.5">
          {t("lernen.grafik.spektrum.energie")}
        </text>
      </svg>
      <figcaption>{t("lernen.grafik.spektrum.caption")}</figcaption>
    </figure>
  );
}

/** 3. Chain of units: becquerel (source) -> gray (energy) -> sievert (effect). */
export function EinheitenKetteGrafik() {
  const { t } = useI18n();
  const felder = [
    { x: 10, einheit: "Bq", titel: "lernen.grafik.einheiten.bq.titel", text: "lernen.grafik.einheiten.bq.text" },
    { x: 215, einheit: "Gy", titel: "lernen.grafik.einheiten.gy.titel", text: "lernen.grafik.einheiten.gy.text" },
    { x: 420, einheit: "Sv", titel: "lernen.grafik.einheiten.sv.titel", text: "lernen.grafik.einheiten.sv.text" },
  ];
  return (
    <figure className="lern-grafik">
      <svg viewBox="0 0 620 120" role="img" aria-label={t("lernen.grafik.einheiten.aria")}>
        {felder.map((f, i) => (
          <g key={f.einheit}>
            <rect
              x={f.x}
              y={10}
              width={185}
              height={96}
              rx={8}
              fill="var(--bg-card)"
              stroke={i === 2 ? "var(--logo-akzent)" : "var(--rand)"}
              strokeWidth={i === 2 ? 2 : 1}
            />
            <text x={f.x + 14} y={36} fill="var(--logo-akzent)" fontSize="20" fontWeight="700">
              {f.einheit}
            </text>
            <text x={f.x + 14} y={58} fill="var(--text)" fontSize="13" fontWeight="600">
              {t(f.titel as never)}
            </text>
            <text x={f.x + 14} y={78} fill="var(--text-mute)" fontSize="11.5">
              {t(f.text as never)}
            </text>
            {i < 2 && (
              <>
                <line x1={f.x + 188} y1={58} x2={f.x + 206} y2={58} stroke="var(--text-mute)" strokeWidth="2" />
                <polygon points={`${f.x + 212},58 ${f.x + 204},53 ${f.x + 204},63`} fill="var(--text-mute)" />
              </>
            )}
          </g>
        ))}
      </svg>
      <figcaption>{t("lernen.grafik.einheiten.caption")}</figcaption>
    </figure>
  );
}

/** 4. Natural annual dose: Germany (2.1 mSv, BfS) vs. world average (3.0 mSv, UNSCEAR 2024). */
export function JahresdosisGrafik() {
  const { t, locale } = useI18n();
  const fmt = (n: number) => n.toLocaleString(locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const max = 3.2;
  const balkenBreite = 390;
  const x0 = 170;

  const reihen = [
    {
      label: t("lernen.grafik.dosis.de"),
      summe: 2.1,
      teile: [
        { wert: 1.1, farbe: "#0f5c5c", name: t("lernen.grafik.dosis.radon") },
        { wert: 0.4, farbe: "#278483", name: t("lernen.grafik.dosis.boden") },
        { wert: 0.3, farbe: "#5fb0ad", name: t("lernen.grafik.dosis.kosmos") },
        { wert: 0.3, farbe: "#9099a2", name: t("lernen.grafik.dosis.nahrung") },
      ],
    },
    {
      label: t("lernen.grafik.dosis.welt"),
      summe: 3.0,
      teile: [
        { wert: 1.8, farbe: "#0f5c5c", name: t("lernen.grafik.dosis.radon") },
        { wert: 0.4, farbe: "#278483", name: t("lernen.grafik.dosis.boden") },
        { wert: 0.3, farbe: "#5fb0ad", name: t("lernen.grafik.dosis.kosmos") },
        { wert: 0.5, farbe: "#9099a2", name: t("lernen.grafik.dosis.nahrung") },
      ],
    },
  ];

  const legende = [
    { farbe: "#0f5c5c", label: t("lernen.grafik.dosis.radon") },
    { farbe: "#278483", label: t("lernen.grafik.dosis.boden") },
    { farbe: "#5fb0ad", label: t("lernen.grafik.dosis.kosmos") },
    { farbe: "#9099a2", label: t("lernen.grafik.dosis.nahrung") },
  ];

  return (
    <figure className="lern-grafik">
      <svg viewBox="0 0 620 156" role="img" aria-label={t("lernen.grafik.dosis.aria")}>
        {reihen.map((r, ri) => {
          let cursor = x0;
          const y = 20 + ri * 48;
          return (
            <g key={r.label}>
              <text x="10" y={y + 19} fill="var(--text)" fontSize="13" fontWeight="600">
                {r.label}
              </text>
              {r.teile.map((p) => {
                const w = (p.wert / max) * balkenBreite;
                const x = cursor;
                cursor += w;
                return (
                  <g key={p.name}>
                    <rect x={x} y={y} width={Math.max(2, w - 1)} height={28} rx={3} fill={p.farbe} />
                    {w > 34 && (
                      <text x={x + w / 2} y={y + 18} textAnchor="middle" fill="#ffffff" fontSize="11" fontWeight="600">
                        {fmt(p.wert)}
                      </text>
                    )}
                  </g>
                );
              })}
              <text x={cursor + 8} y={y + 19} fill="var(--text)" fontSize="12.5" fontWeight="700">
                ~{fmt(r.summe)} mSv
              </text>
            </g>
          );
        })}
        {/* Legend */}
        <g transform="translate(10, 128)">
          {legende.map((l, i) => (
            <g key={l.label} transform={`translate(${i * 150}, 0)`}>
              <rect x={0} y={-10} width={12} height={12} rx={2} fill={l.farbe} />
              <text x={18} y={0} fill="var(--text-mute)" fontSize="11.5">
                {l.label}
              </text>
            </g>
          ))}
        </g>
      </svg>
      <figcaption>{t("lernen.grafik.dosis.caption")}</figcaption>
    </figure>
  );
}

/** 5. Weather and location effects on the ambient dose rate (rain, snow, granite/altitude). */
export function WetterGrafik() {
  const { t } = useI18n();
  const karten = [
    {
      x: 10,
      titel: t("lernen.grafik.wetter.regen.titel"),
      unter: t("lernen.grafik.wetter.regen.unter"),
      pfad: "M22 72 L56 71 L74 34 L94 42 L118 65 L150 71 L182 72",
      basisY: 72,
    },
    {
      x: 215,
      titel: t("lernen.grafik.wetter.schnee.titel"),
      unter: t("lernen.grafik.wetter.schnee.unter"),
      pfad: "M227 56 L258 56 L274 72 L348 73 L366 57 L387 56",
      basisY: 56,
    },
    {
      x: 420,
      titel: t("lernen.grafik.wetter.granit.titel"),
      unter: t("lernen.grafik.wetter.granit.unter"),
      pfad: "M432 42 L592 42",
      basisY: 72,
    },
  ];
  return (
    <figure className="lern-grafik">
      <svg viewBox="0 0 620 124" role="img" aria-label={t("lernen.grafik.wetter.aria")}>
        {karten.map((k) => (
          <g key={k.titel}>
            <rect x={k.x} y={6} width={190} height={110} rx={8} fill="var(--bg-card)" stroke="var(--rand)" />
            <text x={k.x + 12} y={26} fill="var(--text)" fontSize="12.5" fontWeight="600">
              {k.titel}
            </text>
            <line
              x1={k.x + 12}
              x2={k.x + 178}
              y1={k.basisY}
              y2={k.basisY}
              stroke="var(--text-mute)"
              strokeDasharray="4 4"
              strokeWidth="1.2"
            />
            <path d={k.pfad} fill="none" stroke="var(--logo-akzent)" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" />
            <text x={k.x + 12} y={104} fill="var(--text-mute)" fontSize="11">
              {k.unter}
            </text>
          </g>
        ))}
      </svg>
      <figcaption>{t("lernen.grafik.wetter.caption")}</figcaption>
    </figure>
  );
}

/** 8. Schematic structure of an ambient dose rate (ODL) probe (1 m above ground, what is measured and what is not). */
export function SondeGrafik() {
  const { t } = useI18n();
  return (
    <figure className="lern-grafik">
      <svg viewBox="0 0 620 150" role="img" aria-label={t("lernen.grafik.sonde.aria")}>
        {/* Ground */}
        <rect x="10" y="114" width="330" height="24" rx="4" fill="var(--bg-card)" stroke="var(--rand)" />
        <text x="24" y="130" fill="var(--text-mute)" fontSize="11.5">
          {t("lernen.grafik.sonde.boden")}
        </text>
        {/* Mast + probe */}
        <line x1="175" y1="54" x2="175" y2="114" stroke="var(--text-mute)" strokeWidth="4" />
        <rect x="159" y="24" width="32" height="34" rx="8" fill="var(--logo-akzent)" />
        <text x="199" y="45" fill="var(--text)" fontSize="12" fontWeight="600">
          {t("lernen.grafik.sonde.kopf")}
        </text>
        <text x="199" y="88" fill="var(--text-mute)" fontSize="11.5">
          {t("lernen.grafik.sonde.hoehe")}
        </text>
        {/* Arrows for cosmos (top) and ground (bottom) */}
        <path d="M126 24 L154 36" stroke="var(--logo-akzent)" strokeWidth="1.8" strokeDasharray="4 3" />
        <text x="12" y="22" fill="var(--text-mute)" fontSize="11.5">
          {t("lernen.grafik.sonde.kosmos")}
        </text>
        <path d="M108 110 L154 52" stroke="var(--logo-akzent)" strokeWidth="1.8" strokeDasharray="4 3" />
        {/* Delimitation on the right: what ambient dose rate (ODL) does not measure */}
        <rect x="360" y="12" width="250" height="126" rx="8" fill="var(--bg-card)" stroke="var(--rand)" />
        <text x="376" y="34" fill="var(--text)" fontSize="12.5" fontWeight="700">
          {t("lernen.grafik.sonde.nicht.titel")}
        </text>
        <text x="376" y="60" fill="var(--text-mute)" fontSize="12">
          • {t("lernen.grafik.sonde.nicht.1")}
        </text>
        <text x="376" y="84" fill="var(--text-mute)" fontSize="12">
          • {t("lernen.grafik.sonde.nicht.2")}
        </text>
        <text x="376" y="108" fill="var(--text-mute)" fontSize="12">
          • {t("lernen.grafik.sonde.nicht.3")}
        </text>
      </svg>
      <figcaption>{t("lernen.grafik.sonde.caption")}</figcaption>
    </figure>
  );
}
