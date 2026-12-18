import { t, type Lang } from "../i18n";
import { SEVERITY_COLORS, STATUS_ICONS } from "../theme";
import type { Severity } from "../types";

/** Severity never relies on colour alone: icon + text label + colour. */
export function SeverityBadge({ severity, lang }: { severity: Severity; lang: Lang }) {
  return (
    <span className="badge" style={{ "--tone": SEVERITY_COLORS[severity] } as React.CSSProperties}>
      <span aria-hidden="true">{STATUS_ICONS[severity]}</span>
      {t(lang, `severity.${severity}`)}
    </span>
  );
}
