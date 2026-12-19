import { useEffect, useMemo, useState } from "react";
import { aoiCodes } from "../aoi";
import { kpiDelta, type Moment } from "../compare";
import { loadEvent, loadEventIndex } from "../data";
import { formatWib } from "../format";
import { t, type Lang } from "../i18n";
import { kpisAt, type HourKpis } from "../kpis";
import { hourTime, statusAt } from "../timeline";
import type { EventMeta, NowData, Places, Timeline } from "../types";
import { Legend } from "./Legend";
import { SwipeMap } from "./SwipeMap";

interface Props {
  timeline: Timeline;
  places: Places;
  now: NowData;
  lang: Lang;
}

/** hour < 0 means "the source's last hour" until its timeline is loaded. */
const resolve = (tl: Timeline, hour: number) =>
  hour < 0 ? tl.hours - 1 : Math.min(hour, tl.hours - 1);

/** Two moments, A and B, from the 7-day window or a past event: swipe map and B − A. */
export function CompareTab({ timeline, places, now, lang }: Props) {
  const last = timeline.hours - 1;
  const [events, setEvents] = useState<EventMeta[]>([]);
  const [loaded, setLoaded] = useState<Record<string, Timeline | "error">>({});
  const [a, setA] = useState<Moment>({ source: "live", hour: Math.max(0, last - 24) });
  const [b, setB] = useState<Moment>({ source: "live", hour: last });

  useEffect(() => {
    loadEventIndex().then(setEvents, () => setEvents([]));
  }, []);
  useEffect(() => {
    for (const m of [a, b]) {
      if (m.source === "live" || m.source in loaded) continue;
      const id = m.source;
      loadEvent(id).then(
        (tl) => setLoaded((l) => ({ ...l, [id]: tl })),
        () => setLoaded((l) => ({ ...l, [id]: "error" })),
      );
    }
  }, [a, b, loaded]);

  const tlOf = (m: Moment): Timeline | "error" | null =>
    m.source === "live" ? timeline : (loaded[m.source] ?? null);
  const all = useMemo(() => aoiCodes(places, { kind: "all" }), [places]);
  const side = (m: Moment) => {
    const tl = tlOf(m);
    if (tl === null || tl === "error") return { tl, hour: 0, kpis: null, status: null, at: null };
    const hour = resolve(tl, m.hour);
    return {
      tl,
      hour,
      kpis: kpisAt(tl, places, hour, all),
      status: statusAt(tl, hour),
      at: hourTime(tl, hour).toISOString(),
    };
  };
  const A = side(a);
  const B = side(b);
  const delta = A.kpis && B.kpis ? kpiDelta(A.kpis, B.kpis) : null;

  const picker = (name: "A" | "B", m: Moment, set: (m: Moment) => void, s: typeof A) => (
    <fieldset className="moment">
      <legend>{name}</legend>
      <select
        aria-label={t(lang, "compare.source", { side: name })}
        value={m.source}
        onChange={(e) => set({ source: e.target.value, hour: -1 })}
      >
        <option value="live">{t(lang, "compare.live")}</option>
        {events.map((e) => (
          <option key={e.id} value={e.id}>
            {e.name}
          </option>
        ))}
      </select>
      {s.tl === "error" && <span className="error-text">{t(lang, "history.error")}</span>}
      {s.tl && s.tl !== "error" && (
        <>
          <input
            type="range"
            aria-label={t(lang, "compare.hour", { side: name })}
            aria-valuetext={s.at ? formatWib(s.at, lang) : undefined}
            min={0}
            max={s.tl.hours - 1}
            value={s.hour}
            onChange={(e) => set({ source: m.source, hour: Number(e.target.value) })}
          />
          <time dateTime={s.at ?? undefined}>{s.at && formatWib(s.at, lang)}</time>
        </>
      )}
    </fieldset>
  );

  return (
    <>
      <section className="compare-bar" aria-label={t(lang, "compare.title")}>
        {picker("A", a, setA, A)}
        {picker("B", b, setB, B)}
      </section>
      <main className="compare-body">
        <section className="center">
          <SwipeMap
            a={{ label: A.at ? formatWib(A.at, lang) : "—", status: A.status }}
            b={{ label: B.at ? formatWib(B.at, lang) : "—", status: B.status }}
            lang={lang}
          />
        </section>
        <aside className="side">
          <DeltaTiles b={B.kpis} delta={delta} lang={lang} />
          <Legend data={now} lang={lang} />
        </aside>
      </main>
    </>
  );
}

function DeltaTiles({
  b,
  delta,
  lang,
}: {
  b: HourKpis | null;
  delta: Record<keyof HourKpis, number | null> | null;
  lang: Lang;
}) {
  const num = new Intl.NumberFormat(lang === "id" ? "id-ID" : "en-GB", {
    maximumFractionDigits: 1,
  });
  const signed = (d: number | null) =>
    d === null ? "—" : d > 0 ? `+${num.format(d)}` : d < 0 ? `−${num.format(-d)}` : "±0";
  const rows: { id: string; key: keyof HourKpis; label: string; warm: boolean }[] = [
    { id: "flagged", key: "flagged", label: "kpi.flagged", warm: true },
    { id: "reports", key: "reports6h", label: "kpi.reports", warm: true },
    { id: "rain", key: "rain3hMax", label: "kpi.rain", warm: false },
    { id: "gauge", key: "gaugeWorst", label: "compare.gauge", warm: false },
  ];
  const valueOf = (key: keyof HourKpis) => {
    const v = b?.[key] ?? null;
    if (v === null) return "—";
    if (typeof v === "number") return num.format(v);
    return v.level_cm === null ? v.name : `${v.name} · ${num.format(v.level_cm)} cm`;
  };
  return (
    <section className="deltas" aria-label={t(lang, "compare.delta")}>
      <h2>{t(lang, "compare.delta")}</h2>
      <ul>
        {rows.map((r) => {
          const d = delta?.[r.key] ?? null;
          const grew = r.warm && d !== null && d > 0;
          return (
            <li key={r.id} data-testid={`delta-${r.id}`}>
              <span className="delta-label">{t(lang, r.label).replace("|", " ")}</span>
              <span className="delta-b">{valueOf(r.key)}</span>
              <span className={grew ? "delta warm" : "delta"}>{signed(d)}</span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
