import type { FeatureCollection } from "geojson";
import { useCallback, useMemo, useState } from "react";
import { aoiCodes, type Aoi } from "../aoi";
import { t, type Lang } from "../i18n";
import { kpisAt } from "../kpis";
import { affectedSeries } from "../series";
import { alertsAt, gaugesFc, hourTime, reportsFc, statusAt } from "../timeline";
import type { NowData, Places, Timeline, VulnData } from "../types";
import type { Layout } from "../layout";
import { AlertRail } from "./AlertRail";
import { AoiPicker } from "./AoiControl";
import { BottomSheet } from "./BottomSheet";
import { Drawer } from "./Drawer";
import { KpiStrip } from "./KpiStrip";
import { Legend, VulnLegend } from "./Legend";
import { MapView, type Focus, type Mode } from "./MapView";
import { alertPopover, kelurahanPopover } from "./Popover";
import { RightRail, type Pill, type SourceFilter } from "./RightRail";
import { SatelliteBanner } from "./SatelliteBanner";
import { Scrubber } from "./Scrubber";
import { SituationCard } from "./SituationCard";

interface Props {
  timeline: Timeline;
  places: Places;
  /** Live data: source chips in the legend, and alerts/satellite at the latest live hour. */
  now: NowData;
  /** True for the live 7-day timeline; false for a past event (no BMKG, no satellite polygons). */
  live: boolean;
  satellite: FeatureCollection | null;
  vuln: VulnData | null;
  layout: Layout;
  lang: Lang;
}

const EMPTY: FeatureCollection = { type: "FeatureCollection", features: [] };

/** KPIs, alert rail, map, right rail and scrubber over one timeline (Now, or a past event). */
export function Dashboard({ timeline, places, now, live, satellite, vuln, layout, lang }: Props) {
  const [mode, setMode] = useState<Mode>("map");
  // Tablet: the alert drawer starts closed and the area panel open (it holds the legend).
  const [drawer, setDrawer] = useState(false);
  const [panel, setPanel] = useState(true);
  const closeDrawer = useCallback(() => setDrawer(false), []);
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
      const content = kelurahanPopover(
        code,
        places,
        view.status,
        timeline.reports6h[view.i] ?? null,
        view.at,
        view.ref,
        lang,
      );
      return { key: selected.id, at, fly: false, content };
    }
    const alert = view.alerts.find((a) => a.id === selected.id);
    if (!alert || alert.lon === null || alert.lat === null) return null;
    const content = alertPopover(alert, view.ref, lang);
    return { key: alert.id, at: [alert.lon, alert.lat], fly: true, content };
  }, [timeline, places, view, selected, lang]);

  const closeFocus = () => {
    const id = selected?.id;
    setSelected(null);
    // Back to the card that opened it, for keyboard users.
    if (id && !id.startsWith("kel:")) {
      document.querySelector<HTMLElement>(`[data-testid="alert-${CSS.escape(id)}"]`)?.focus();
    }
  };

  const alertRail = (
    <AlertRail
      alerts={view.alerts}
      lang={lang}
      selected={focus?.key ?? null}
      onSelect={(a) => {
        setSelected({ id: a.id });
        if (layout === "tablet") setDrawer(false);
      }}
      note={view.isNow ? null : live ? "alerts.liveonly" : "alerts.noarchive"}
    />
  );
  const rightRail = (fixed?: Pill) => (
    <RightRail
      timeline={timeline}
      places={places}
      codes={codes}
      hour={view.i}
      lang={lang}
      source={source}
      onSource={setSource}
      fixed={fixed}
    />
  );

  return (
    <div className={`dash ${layout}`}>
      {layout === "phone" && (
        <SituationCard
          status={view.status}
          codes={codes}
          flagged={view.kpis.flagged}
          asOf={live && view.isNow ? new Date(now.generated_at) : view.at}
          lang={lang}
        />
      )}
      <KpiStrip
        kpis={view.kpis}
        at={view.at}
        satelliteAt={live && view.isNow ? now.kpis.satellite_last_acquired_at : null}
        lang={lang}
      />
      <main className="body">
        {layout === "wide" && alertRail}
        <section className="center">
          <MapView
            status={view.status}
            reports={view.reports}
            gauges={view.gauges}
            satellite={view.isNow ? satellite : null}
            vuln={vuln}
            mode={mode}
            onMode={setMode}
            overlayLegend={layout !== "phone"}
            focus={focus}
            aoi={aoi}
            onAoi={setAoi}
            aoiCodes={codes}
            aoiTools={layout !== "phone"}
            places={places}
            onPick={(code, at) => setSelected({ id: `kel:${code}`, at })}
            onClose={closeFocus}
            lang={lang}
          />
          {view.isNow && <SatelliteBanner data={now} lang={lang} />}
          {layout === "tablet" && (
            <button
              type="button"
              className="bell"
              aria-expanded={drawer}
              aria-controls="alert-drawer"
              onClick={() => setDrawer(!drawer)}
            >
              <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
                <path
                  d="M8 2.5a3.5 3.5 0 0 0-3.5 3.5v2.6L3.2 11h9.6l-1.3-2.4V6A3.5 3.5 0 0 0 8 2.5ZM6.5 12.5a1.5 1.5 0 0 0 3 0"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.2"
                />
              </svg>
              {t(lang, "alerts.title")}
              <span className="badge-count">{view.alerts.length}</span>
            </button>
          )}
        </section>
        {layout === "tablet" && (
          <Drawer open={drawer} onClose={closeDrawer} lang={lang}>
            {alertRail}
          </Drawer>
        )}
        {layout === "wide" && (
          <aside className="side">
            {rightRail()}
            <Legend data={now} lang={lang} />
          </aside>
        )}
      </main>
      {layout === "tablet" && (
        <section className="panel">
          <button
            type="button"
            className="panel-toggle"
            aria-expanded={panel}
            aria-controls="area-panel"
            onClick={() => setPanel(!panel)}
          >
            {t(lang, "panel.toggle")}
            <span aria-hidden="true">{panel ? "▾" : "▴"}</span>
          </button>
          <div className="panel-body" id="area-panel" hidden={!panel}>
            {rightRail()}
            <Legend data={now} lang={lang} />
          </div>
        </section>
      )}
      <Scrubber
        timeline={timeline}
        hour={view.i}
        onHour={(h) => setHour(h === last ? null : h)}
        indicated={indicated}
        live={live}
        lang={lang}
      />
      {layout === "phone" && (
        <BottomSheet
          lang={lang}
          footer={
            <div className="sheet-legend">
              {mode === "vulnerability" && <VulnLegend vuln={vuln} lang={lang} />}
              <Legend data={now} lang={lang} />
            </div>
          }
          tabs={[
            { id: "alerts", label: t(lang, "alerts.title"), content: alertRail },
            {
              id: "area",
              label: t(lang, "sheet.area"),
              content: (
                <>
                  <div className="sheet-aoi" role="group" aria-label={t(lang, "aoi.title")}>
                    <AoiPicker places={places} aoi={aoi} onAoi={setAoi} lang={lang} />
                  </div>
                  {rightRail("affected")}
                </>
              ),
            },
            { id: "timeline", label: t(lang, "sheet.timeline"), content: rightRail("rain") },
          ]}
        />
      )}
    </div>
  );
}
