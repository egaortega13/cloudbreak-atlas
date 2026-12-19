import type { FeatureCollection } from "geojson";
import { useMemo, useState } from "react";
import { aoiCodes, type Aoi } from "../aoi";
import type { Lang } from "../i18n";
import { kpisAt } from "../kpis";
import { affectedSeries } from "../series";
import { alertsAt, gaugesFc, hourTime, reportsFc, statusAt } from "../timeline";
import type { NowData, Places, Timeline, VulnData } from "../types";
import { AlertRail } from "./AlertRail";
import { KpiStrip } from "./KpiStrip";
import { Legend, VulnLegend } from "./Legend";
import { MapView, type Focus, type Mode } from "./MapView";
import { alertPopover, kelurahanPopover } from "./Popover";
import { RightRail, type SourceFilter } from "./RightRail";
import { SatelliteBanner } from "./SatelliteBanner";
import { Scrubber } from "./Scrubber";

interface Props {
  timeline: Timeline;
  places: Places;
  /** Live data: source chips in the legend, and alerts/satellite at the latest live hour. */
  now: NowData;
  /** True for the live 7-day timeline; false for a past event (no BMKG, no satellite polygons). */
  live: boolean;
  satellite: FeatureCollection | null;
  vuln: VulnData | null;
  narrow: boolean;
  lang: Lang;
}

const EMPTY: FeatureCollection = { type: "FeatureCollection", features: [] };

/** KPIs, alert rail, map, right rail and scrubber over one timeline (Now, or a past event). */
export function Dashboard({ timeline, places, now, live, satellite, vuln, narrow, lang }: Props) {
  const [mode, setMode] = useState<Mode>("map");
  // null = follow the last hour.
  const [hour, setHour] = useState<number | null>(null);
  const [aoi, setAoi] = useState<Aoi>({ kind: "all" });
  const [source, setSource] = useState<SourceFilter>("all");
  // An alert id, or "kel:<code>" with the clicked point.
  const [selected, setSelected] = useState<{ id: string; at?: [number, number] } | null>(null);

  const last = timeline.hours - 1;
  const codes = useMemo(() => aoiCodes(places, aoi), [places, aoi]);
  const indicated = useMemo(() => affectedSeries(timeline, codes).indicated, [timeline, codes]);

  const view = useMemo(() => {
    const i = hour ?? last;
    const isNow = live && i === last;
    // The live hour keeps now.json's alerts (BMKG warnings, satellite); other hours rebuild
    // gauges and reports from the timeline.
    const alerts = isNow ? now.alerts : alertsAt(timeline, i);
    const kind = { all: null, reports: "report", gauges: "gauge" }[source];
    const at = hourTime(timeline, i);
    return {
      i,
      isNow,
      at,
      // Ages count from the live run, or from the chosen hour of a past event.
      ref: live ? new Date(now.generated_at) : at,
      kpis: kpisAt(timeline, places, i, codes),
      alerts: kind ? alerts.filter((a) => a.kind === kind) : alerts,
      status: statusAt(timeline, i),
      reports: source === "gauges" ? EMPTY : reportsFc(timeline, i),
      gauges: source === "reports" ? EMPTY : gaugesFc(timeline, i),
    };
  }, [timeline, places, now, live, last, hour, codes, source]);

  const focus = useMemo((): Focus | null => {
    if (!selected) return null;
    if (selected.id.startsWith("kel:")) {
      const code = selected.id.slice(4);
      const p = places.kelurahan[code];
      const at = selected.at ?? (p ? [p[3], p[4]] : null);
      if (!at) return null;
      const content = kelurahanPopover(code, places, view.status, view.at, view.ref, lang);
      return { key: selected.id, at, fly: false, content };
    }
    const alert = view.alerts.find((a) => a.id === selected.id);
    if (!alert || alert.lon === null || alert.lat === null) return null;
    const content = alertPopover(alert, view.ref, lang);
    return { key: alert.id, at: [alert.lon, alert.lat], fly: true, content };
  }, [places, view, selected, lang]);

  const closeFocus = () => {
    const id = selected?.id;
    setSelected(null);
    // Back to the card that opened it, for keyboard users.
    if (id && !id.startsWith("kel:")) {
      document.querySelector<HTMLElement>(`[data-testid="alert-${CSS.escape(id)}"]`)?.focus();
    }
  };

  return (
    <>
      <KpiStrip kpis={view.kpis} at={view.at} lang={lang} />
      <main className="body">
        <AlertRail
          alerts={view.alerts}
          lang={lang}
          selected={focus?.key ?? null}
          onSelect={(a) => setSelected({ id: a.id })}
          note={view.isNow ? null : live ? "alerts.liveonly" : "alerts.noarchive"}
        >
          {narrow && (
            <div className="sheet-legend">
              {mode === "vulnerability" && <VulnLegend vuln={vuln} lang={lang} />}
              <Legend data={now} lang={lang} />
            </div>
          )}
        </AlertRail>
        <section className="center">
          <MapView
            status={view.status}
            reports={view.reports}
            gauges={view.gauges}
            satellite={view.isNow ? satellite : null}
            vuln={vuln}
            mode={mode}
            onMode={setMode}
            overlayLegend={!narrow}
            focus={focus}
            aoi={aoi}
            onAoi={setAoi}
            aoiCount={codes.length}
            places={places}
            onPick={(code, at) => setSelected({ id: `kel:${code}`, at })}
            onClose={closeFocus}
            lang={lang}
          />
          {view.isNow && <SatelliteBanner data={now} lang={lang} />}
        </section>
        {!narrow && (
          <aside className="side">
            <RightRail
              timeline={timeline}
              places={places}
              codes={codes}
              hour={view.i}
              lang={lang}
              source={source}
              onSource={setSource}
            />
            <Legend data={now} lang={lang} />
          </aside>
        )}
      </main>
      <Scrubber
        timeline={timeline}
        hour={view.i}
        onHour={(h) => setHour(h === last ? null : h)}
        indicated={indicated}
        live={live}
        lang={lang}
      />
    </>
  );
}
