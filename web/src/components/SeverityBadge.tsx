import { t, type Lang } from "../i18n";
import { SEVERITY_COLORS } from "../theme";
import type { Severity } from "../types";

/** Rising bars, filled up to the level: its own glyph, so it never reads as a status icon. */
function Bars({ level }: { level: Severity }) {
  return (
    <svg width="12" height="10" viewBox="0 0 12 10" aria-hidden="true" className="sev-bars">
      {[0, 1, 2].map((b) => (
        <rect
          key={b}
          x={b * 4}
          y={6 - b * 3}
          width="3"
          height={4 + b * 3}
          rx="0.5"
          fill="currentColor"
          opacity={b < level ? 1 : 0.3}
        />
      ))}
    </svg>
  );
}

/** Severity never relies on colour alone: glyph + text label + colour. */
export function SeverityBadge({ severity, lang }: { severity: Severity; lang: Lang }) {
  return (
    <span className="badge" style={{ "--tone": SEVERITY_COLORS[severity] } as React.CSSProperties}>
      <Bars level={severity} />
      {t(lang, `severity.${severity}`)}
    </span>
  );
}
