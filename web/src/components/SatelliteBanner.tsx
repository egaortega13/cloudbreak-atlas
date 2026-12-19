import { formatAge, satelliteIsStale } from "../format";
import { t, type Lang } from "../i18n";
import type { NowData } from "../types";

/** Explicitly says when there is no recent satellite image — the map is never a silent "safe". */
export function SatelliteBanner({ data, lang }: { data: NowData; lang: Lang }) {
  if (!satelliteIsStale(data)) return null;
  const age = formatAge(data.kpis.satellite_last_acquired_at, new Date(data.generated_at), lang);
  return (
    <div className="sat-banner" data-testid="satellite-banner" role="status">
      {data.kpis.satellite_last_acquired_at === null
        ? t(lang, "satellite.never")
        : t(lang, "satellite.none", { age })}
    </div>
  );
}
