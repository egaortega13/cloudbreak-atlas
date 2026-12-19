import type { FeatureCollection } from "geojson";
import { useEffect, useState } from "react";
import validation from "../data/validation.json";
import { loadEvent, loadEventIndex } from "../data";
import { formatMetric, formatWib } from "../format";
import { t, type Lang } from "../i18n";
import type { EventMeta, EventTimeline, NowData, Places, Validation, VulnData } from "../types";
import type { Layout } from "../layout";
import { Dashboard } from "./Dashboard";

const STATUS = (validation as Validation).status;

interface Props {
  places: Places;
  now: NowData;
  vuln: VulnData | null;
  layout: Layout;
  lang: Lang;
}

type Loaded = { id: string; data: EventTimeline } | { id: string; error: true };
const NONE: FeatureCollection | null = null;

/** Past validation events replayed hour by hour, with the same views as Now. */
export function HistoryTab({ places, now, vuln, layout, lang }: Props) {
  const [events, setEvents] = useState<EventMeta[] | null>(null);
  const [indexError, setIndexError] = useState(false);
  const [chosen, setChosen] = useState<string | null>(null);
  const [loaded, setLoaded] = useState<Loaded | null>(null);

  useEffect(() => {
    loadEventIndex().then(setEvents, () => setIndexError(true));
  }, []);

  const id = chosen ?? events?.[0]?.id ?? null;
  useEffect(() => {
    if (id === null) return;
    let live = true;
    loadEvent(id).then(
      (data) => live && setLoaded({ id, data }),
      () => live && setLoaded({ id, error: true }),
    );
    return () => {
      live = false;
    };
  }, [id]);

  if (indexError) return <p className="state error">{t(lang, "error")}</p>;
  if (!events || id === null) return <p className="state">{t(lang, "loading")}</p>;

  const row = STATUS.find((r) => r.event === id);
  const current = loaded?.id === id ? loaded : null;
  return (
    <>
      <section className="event-bar" aria-label={t(lang, "history.title")}>
        <div className="event-pick" data-testid="event-pick" role="group">
          {events.map((e) => (
            <button
              key={e.id}
              type="button"
              aria-pressed={e.id === id}
              onClick={() => setChosen(e.id)}
            >
              <span>{e.name}</span>
              <span className="muted">
                {formatWib(e.window_start, lang)} – {formatWib(e.window_end, lang)}
              </span>
            </button>
          ))}
        </div>
        {row && (
          <dl className="event-validation" data-testid="event-validation">
            <div>
              <dt>{t(lang, "method.hit")}</dt>
              <dd>{formatMetric(row.hit_rate, lang)}</dd>
            </div>
            <div>
              <dt>{t(lang, "method.precision")}</dt>
              <dd>{formatMetric(row.precision, lang)}</dd>
            </div>
            <div>
              <dt>{t(lang, "method.lead")}</dt>
              <dd>
                {row.lead_time_h === null
                  ? "—"
                  : t(lang, "history.hours", { n: formatMetric(row.lead_time_h, lang, 1) })}
              </dd>
            </div>
            <div>
              <dt>{t(lang, "method.truth")}</dt>
              <dd>{row.n_truth}</dd>
            </div>
          </dl>
        )}
      </section>
      {current === null && <p className="state">{t(lang, "loading")}</p>}
      {current && "error" in current && (
        <p className="state error" data-testid="event-error" role="alert">
          {t(lang, "history.error")}
        </p>
      )}
      {current && "data" in current && (
        <Dashboard
          key={current.id}
          timeline={current.data}
          places={places}
          now={now}
          live={false}
          satellite={NONE}
          vuln={vuln}
          layout={layout}
          lang={lang}
        />
      )}
    </>
  );
}
