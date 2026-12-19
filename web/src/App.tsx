import type { FeatureCollection } from "geojson";
import { useEffect, useState, useSyncExternalStore } from "react";
import { CompareTab } from "./components/CompareTab";
import { Dashboard } from "./components/Dashboard";
import { HistoryTab } from "./components/HistoryTab";
import { MethodTab } from "./components/MethodTab";
import { TabBar, type Tab } from "./components/TabBar";
import { TopBar } from "./components/TopBar";
import { loadGeo, loadNow, loadPlaces, loadTimeline, loadVuln } from "./data";
import { getLang, setLang, t, type Lang } from "./i18n";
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
  const [error, setError] = useState(false);
  const [tab, setTab] = useState<Tab>("now");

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

  const mapTab = tab !== "method";
  return (
    <div className={`app ${tab}-view`}>
      <TopBar lang={lang} generatedAt={live?.now.generated_at ?? null} onToggleLang={toggleLang}>
        <TabBar tab={tab} lang={lang} onTab={setTab} />
      </TopBar>
      {tab === "method" && <MethodTab lang={lang} />}
      {mapTab && error && <p className="state error">{t(lang, "error")}</p>}
      {mapTab && !live && !error && <p className="state">{t(lang, "loading")}</p>}
      {tab === "now" && live && (
        <Dashboard
          timeline={live.timeline}
          places={live.places}
          now={live.now}
          live
          satellite={satellite}
          vuln={vuln}
          narrow={narrow}
          lang={lang}
        />
      )}
      {tab === "compare" && live && (
        <CompareTab timeline={live.timeline} places={live.places} now={live.now} lang={lang} />
      )}
      {tab === "history" && live && (
        <HistoryTab places={live.places} now={live.now} vuln={vuln} narrow={narrow} lang={lang} />
      )}
    </div>
  );
}
