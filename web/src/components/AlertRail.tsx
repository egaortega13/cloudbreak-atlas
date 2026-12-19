import { alertTitle } from "../alerts";
import { formatWib } from "../format";
import { t, type Lang } from "../i18n";
import type { Alert } from "../types";
import { SeverityBadge } from "./SeverityBadge";

interface Props {
  alerts: Alert[];
  lang: Lang;
  selected: string | null;
  onSelect: (alert: Alert) => void;
  /** Past hours: BMKG warnings have no archive, so the rail says so (i18n key). */
  note: string | null;
  children?: React.ReactNode;
}

export function AlertRail({ alerts, lang, selected, onSelect, note, children }: Props) {
  return (
    <aside className="rail" data-testid="alert-sheet" aria-label={t(lang, "alerts.title")}>
      <h2>
        {t(lang, "alerts.title")} <span className="count">{alerts.length}</span>
      </h2>
      {note && <p className="rail-note muted">{t(lang, note)}</p>}
      {alerts.length === 0 && (
        <p className="empty">{t(lang, note ? "alerts.empty_past" : "alerts.empty")}</p>
      )}
      <ul>
        {alerts.map((a) => (
          <li key={a.id}>
            <button
              type="button"
              className="card"
              data-testid={`alert-${a.id}`}
              aria-pressed={selected === a.id}
              onClick={() => onSelect(a)}
            >
              <span className="card-title">{alertTitle(a, lang)}</span>
              <SeverityBadge severity={a.severity} lang={lang} />
              <span className="card-meta">
                {a.time && <time dateTime={a.time}>{formatWib(a.time, lang)}</time>}
                {a.lon !== null && a.lat !== null && (
                  <span>
                    {a.lat.toFixed(4)}, {a.lon.toFixed(4)}
                  </span>
                )}
                <span>{a.source}</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
      {children}
    </aside>
  );
}
