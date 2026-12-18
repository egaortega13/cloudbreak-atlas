import { formatAge } from "../format";
import { t, type Lang } from "../i18n";
import { CHROME, CONFIDENCE_OPACITY, STATUS_COLORS, STATUS_ICONS } from "../theme";
import type { NowData } from "../types";

export function Legend({ data, lang }: { data: NowData; lang: Lang }) {
  const now = new Date(data.generated_at);
  return (
    <section className="legend" aria-label={t(lang, "legend.title")}>
      <h2>{t(lang, "legend.title")}</h2>
      <ul className="ramp">
        {STATUS_COLORS.map((c, s) => (
          <li key={c}>
            <span className="swatch" style={{ background: c }} aria-hidden="true" />
            <span aria-hidden="true">{STATUS_ICONS[s]}</span> {t(lang, `status.${s}`)}
          </li>
        ))}
      </ul>
      <h3>{t(lang, "confidence.title")}</h3>
      <ul className="confidence">
        {CONFIDENCE_OPACITY.map((o, c) => (
          <li key={o}>
            <span
              className="swatch"
              style={{ background: CHROME.text, opacity: o }}
              aria-hidden="true"
            />
            {t(lang, `confidence.${c}`)}
          </li>
        ))}
      </ul>
      <h3>{t(lang, "legend.sources")}</h3>
      <ul className="chips">
        {data.sources.map((s) => (
          <li
            key={s.id}
            className="chip"
            data-testid={`chip-${s.id}`}
            data-stale={String(s.stale)}
            title={s.last_observed_at ?? undefined}
          >
            <span>{t(lang, `source.${s.id}`)}</span>
            <span className="chip-age">
              {formatAge(s.last_observed_at ?? s.last_success_at, now, lang)}
              {s.stale && <strong className="stale"> · {t(lang, "stale")}</strong>}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
