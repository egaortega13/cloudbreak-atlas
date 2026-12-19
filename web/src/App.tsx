import type { FeatureCollection } from "geojson";
import { useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { aoiCodes, type Aoi } from "./aoi";
import { AlertRail } from "./components/AlertRail";
import { KpiStrip } from "./components/KpiStrip";
import { Legend, VulnLegend } from "./components/Legend";
import { MapView, type Focus, type Mode } from "./components/MapView";
import { MethodTab } from "./components/MethodTab";
import { alertPopover, kelurahanPopover } from "./components/Popover";
import { RightRail, type SourceFilter } from "./components/RightRail";
import { SatelliteBanner } from "./components/SatelliteBanner";
import { Scrubber } from "./components/Scrubber";
import { TabBar, type Tab } from "./components/TabBar";
import { TopBar } from "./components/TopBar";
import { loadGeo, loadNow, loadPlaces, loadTimeline, loadVuln } from "./data";
import { getLang, setLang, t, type Lang } from "./i18n";
import { kpisAt } from "./kpis";
import { affectedSeries } from "./series";
import { alertsAt, gaugesFc, hourTime, reportsFc, statusAt } from "./timeline";
import type { NowData, Places, Timeline, VulnData } from "./types";

const NARROW = "(max-width: 1023px)";
function useNarrow(): boolean {
  return useSyncExternalStore(
    (cb) => {
      const mq = matchMedia(NARROW);
      mq.addEventListener("change", cb);
      return () => mq.removeEventListener("change", cb);
    },
    () => matchMedia(NARROW).matches,
  );
}

interface Live {
  now: NowData;
  timeline: Timeline;
  places: Places;
}

export default function App() {
  const narrow = useNarrow();
  const [lang, setLangState] = useState<Lang>(getLang);
  const [live, setLive] = useState<Live | null>(null);
  const [satellite, setSatellite] = useState<FeatureCollection | null>(null);
  const [vuln, setVuln] = useState<VulnData | null>(null);
  const [mode, setMode] = useState<Mode>("map");
  const [error, setError] = useState(false);
  const [tab, setTab] = useState<Tab>("now");
  // null = follow the latest hour.
  const [hour, setHour] = useState<number | null>(null);
  const [aoi, setAoi] = useState<Aoi>({ kind: "all" });
  const [source, setSource] = useState<SourceFilter>("all");
  // An alert id, or "kel:<code>" with the clicked point.
  const [selected, setSelected] = useState<{ id: string; at?: [number, number] } | null>(null);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  useEffect(() => {
    Promise.all([loadNow(), loadTimeline(), loadPlaces()]).then(
      ([now, timeline, places]) => setLive({ now, timeline, places }),
      () => setError(true),
    );
    // Missing file = not built yet; the layer then says so explicitly.
    loadVuln().then(setVuln, () => setVuln(null));
    loadGeo("satellite").then(setSatellite, () => setSatellite(null));
  }, []);

  const toggleLang = () => {
    const next: Lang = lang === "id" ? "en" : "id";
    setLang(next);
    setLangState(next);
  };

  const codes = useMemo(() => (live ? aoiCodes(live.places, aoi) : []), [live, aoi]);
  const indicated = useMemo(
    () => (live ? affectedSeries(live.timeline, codes).indicated : []),
    [live, codes],
  );

  const view = useMemo(() => {
    if (!live) return null;
    const { now, timeline, places } = live;
    const last = timeline.hours - 1;
    const i = hour ?? last;
    const isNow = i === last;
    const empty: FeatureCollection = { type: "FeatureCollection", features: [] };
    const alerts = isNow ? now.alerts : alertsAt(timeline, i);
    const kind = { all: null, reports: "report", gauges: "gauge" }[source];
    return {
      i,
      isNow,
      at: hourTime(timeline, i),
      kpis: kpisAt(timeline, places, i, codes),
      // The live hour keeps now.json's alerts (BMKG warnings, satellite); past hours rebuild
      // gauges and reports from the timeline.
      alerts: kind ? alerts.filter((a) => a.kind === kind) : alerts,
      status: statusAt(timeline, i),
      reports: source === "gauges" ? empty : reportsFc(timeline, i),
      gauges: source === "reports" ? empty : gaugesFc(timeline, i),
    };
  }, [live, hour, codes, source]);

  const focus = useMemo((): Focus | null => {
    if (!live || !view || !selected) return null;
    const now = new Date(live.now.generated_at);
    if (selected.id.startsWith("kel:")) {
      const code = selected.id.slice(4);
      const p = live.places.kelurahan[code];
      const at = selected.at ?? (p ? [p[3], p[4]] : null);
      if (!at) return null;
      const content = kelurahanPopover(code, live.places, view.status, view.at, now, lang);
      return { key: selected.id, at, fly: false, content };
    }
    const alert = view.alerts.find((a) => a.id === selected.id);
    if (!alert || alert.lon === null || alert.lat === null) return null;
    const content = alertPopover(alert, now, lang);
    return { key: alert.id, at: [alert.lon, alert.lat], fly: true, content };
  }, [live, view, selected, lang]);

  const closeFocus = () => {
    const id = selected?.id;
    setSelected(null);
    // Back to the card that opened it, for keyboard users.
    if (id && !id.startsWith("kel:")) {
      document.querySelector<HTMLElement>(`[data-testid="alert-${CSS.escape(id)}"]`)?.focus();
    }
  };

  return (
    <div className={tab === "method" ? "app method-view" : "app"}>
      <TopBar lang={lang} generatedAt={live?.now.generated_at ?? null} onToggleLang={toggleLang}>
        <TabBar tab={tab} lang={lang} onTab={setTab} />
      </TopBar>
      {tab === "method" && <MethodTab lang={lang} />}
      {tab === "now" && error && <p className="state error">{t(lang, "error")}</p>}
      {tab === "now" && !live && !error && <p className="state">{t(lang, "loading")}</p>}
      {tab === "now" && live && view && (
        <>
          <KpiStrip kpis={view.kpis} at={view.at} lang={lang} />
          <main className="body">
            <AlertRail
              alerts={view.alerts}
              lang={lang}
              selected={focus?.key ?? null}
              onSelect={(a) => setSelected({ id: a.id })}
              past={!view.isNow}
            >
              {narrow && (
                <div className="sheet-legend">
                  {mode === "vulnerability" && <VulnLegend vuln={vuln} lang={lang} />}
                  <Legend data={live.now} lang={lang} />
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
                places={live.places}
                onPick={(code, at) => setSelected({ id: `kel:${code}`, at })}
                onClose={closeFocus}
                lang={lang}
              />
              {view.isNow && <SatelliteBanner data={live.now} lang={lang} />}
            </section>
            {!narrow && (
              <aside className="side">
                <RightRail
                  timeline={live.timeline}
                  places={live.places}
                  codes={codes}
                  hour={view.i}
                  lang={lang}
                  source={source}
                  onSource={setSource}
                />
                <Legend data={live.now} lang={lang} />
              </aside>
            )}
          </main>
          <Scrubber
            timeline={live.timeline}
            hour={view.i}
            onHour={(h) => setHour(h === live.timeline.hours - 1 ? null : h)}
            indicated={indicated}
            lang={lang}
          />
        </>
      )}
    </div>
  );
}
