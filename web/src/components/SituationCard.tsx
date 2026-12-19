import { formatAge, formatWib } from "../format";
import { t, type Lang } from "../i18n";
import { STATUS_COLORS, STATUS_ICONS } from "../theme";
import type { Confidence, StatusCode } from "../types";

interface Props {
  /** Status at the chosen hour; null = no run that hour. */
  status: Record<string, [StatusCode, Confidence]> | null;
  codes: string[];
  flagged: number | null;
  /** When the data shown was produced (the live run, or the chosen past hour). */
  asOf: Date;
  /** Null for a past event: show the absolute time, since "x ago" means nothing there. */
  now: Date | null;
  lang: Lang;
}

/** Phone: one line that answers "how bad is it in my area right now?". */
export function SituationCard({ status, codes, flagged, asOf, now, lang }: Props) {
  if (status === null || codes.length === 0) {
    return (
      <p className="situation nodata" data-testid="situation" role="status">
        {t(lang, codes.length === 0 ? "rail.empty" : "scrub.missing")}
      </p>
    );
  }
  const worst = Math.max(0, ...codes.map((c) => status[c]?.[0] ?? 0)) as StatusCode;
  return (
    <p className="situation" data-testid="situation" role="status">
      <span className="situation-word">
        <span aria-hidden="true" style={{ color: STATUS_COLORS[worst] }}>
          {STATUS_ICONS[worst]}
        </span>{" "}
        {t(lang, `status.${worst}`)}
      </span>
      {flagged !== null && flagged > 0 && (
        <span>{t(lang, "situation.flagged", { n: flagged })}</span>
      )}
      <span className="muted">
        {now ? formatAge(asOf.toISOString(), now, lang) : formatWib(asOf.toISOString(), lang)}
      </span>
    </p>
  );
}
