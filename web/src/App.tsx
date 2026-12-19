import type { FeatureCollection } from "geojson";
import { useEffect, useState, useSyncExternalStore } from "react";
import { AlertRail } from "./components/AlertRail";
import { KpiStrip } from "./components/KpiStrip";
import { Legend, VulnLegend } from "./components/Legend";
import { MapView, type Mode } from "./components/MapView";
import { MethodTab } from "./components/MethodTab";
import { SatelliteBanner } from "./components/SatelliteBanner";
import { TabBar, type Tab } from "./components/TabBar";
import { TopBar } from "./components/TopBar";
import { loadGeo, loadNow, loadVuln } from "./data";
import { getLang, setLang, t, type Lang } from "./i18n";
import type { Alert, NowData, VulnData } from "./types";

type Geo = Record<"reports" | "gauges" | "satellite", FeatureCollection | null>;
const NO_GEO: Geo = { reports: null, gauges: null, satellite: null };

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

export default function App() {
  const narrow = useNarrow();
  const [lang, setLangState] = useState<Lang>(getLang);
  const [data, setData] = useState<NowData | null>(null);
  const [geo, setGeo] = useState<Geo>(NO_GEO);
  const [vuln, setVuln] = useState<VulnData | null>(null);
  const [mode, setMode] = useState<Mode>("map");
  const [error, setError] = useState(false);
  const [focus, setFocus] = useState<Alert | null>(null);
  const [tab, setTab] = useState<Tab>("now");

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  useEffect(() => {
    loadNow().then(setData, () => setError(true));
    // Missing file = not built yet; the layer then says so explicitly.
    loadVuln().then(setVuln, () => setVuln(null));
    Promise.all([loadGeo("reports"), loadGeo("gauges"), loadGeo("satellite")]).then(
      ([reports, gauges, satellite]) => setGeo({ reports, gauges, satellite }),
      () => setGeo(NO_GEO),
    );
  }, []);

  const toggleLang = () => {
    const next: Lang = lang === "id" ? "en" : "id";
    setLang(next);
    setLangState(next);
  };

  return (
    <div className={tab === "method" ? "app method-view" : "app"}>
      <TopBar lang={lang} generatedAt={data?.generated_at ?? null} onToggleLang={toggleLang}>
        <TabBar tab={tab} lang={lang} onTab={setTab} />
      </TopBar>
      {tab === "method" && <MethodTab lang={lang} />}
      {tab === "now" && error && <p className="state error">{t(lang, "error")}</p>}
      {tab === "now" && !data && !error && <p className="state">{t(lang, "loading")}</p>}
      {tab === "now" && data && (
        <>
          <KpiStrip data={data} lang={lang} />
          <main className="body">
            <AlertRail
              alerts={data.alerts}
              lang={lang}
              selected={focus?.id ?? null}
              onSelect={setFocus}
            >
              {narrow && (
                <div className="sheet-legend">
                  {mode === "vulnerability" && <VulnLegend vuln={vuln} lang={lang} />}
                  <Legend data={data} lang={lang} />
                </div>
              )}
            </AlertRail>
            <section className="center">
              <MapView
                data={data}
                vuln={vuln}
                mode={mode}
                onMode={setMode}
                overlayLegend={!narrow}
                geo={geo}
                focus={focus}
                lang={lang}
              />
              <SatelliteBanner data={data} lang={lang} />
            </section>
            {!narrow && (
              <aside className="side">
                <Legend data={data} lang={lang} />
                <p className="muted soon">{t(lang, "charts.soon")}</p>
              </aside>
            )}
          </main>
        </>
      )}
    </div>
  );
}
