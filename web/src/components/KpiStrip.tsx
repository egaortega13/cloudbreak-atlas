import { formatAge } from "../format";
import { t, type Lang } from "../i18n";
import type { NowData, Severity } from "../types";
import { SeverityBadge } from "./SeverityBadge";

interface TileProps {
  id: string;
  label: string;
  value: string | null;
  lang: Lang;
  extra?: React.ReactNode;
}

function Tile({ id, label, value, lang, extra }: TileProps) {
  const [top, bottom] = label.split("|");
  return (
    <div className="kpi" data-testid={`kpi-${id}`}>
      <span className="kpi-label">
        {top}
        <br />
        {bottom}
      </span>
      {value === null ? (
        <span className="kpi-value nodata" title={t(lang, "kpi.nodata")}>
          —<span className="sr-only"> {t(lang, "kpi.nodata")}</span>
        </span>
      ) : (
        <span className="kpi-value">{value}</span>
      )}
      {extra}
    </div>
  );
}

export function KpiStrip({ data, lang }: { data: NowData; lang: Lang }) {
  const k = data.kpis;
  const num = new Intl.NumberFormat(lang === "id" ? "id-ID" : "en-GB", {
    maximumFractionDigits: 1,
  });
  const g = k.gauge_worst;
  return (
    <section className="kpis" aria-label="KPI">
      <Tile
        id="flagged"
        label={t(lang, "kpi.flagged")}
        value={num.format(k.kelurahan_flagged)}
        lang={lang}
      />
      <Tile
        id="reports"
        label={t(lang, "kpi.reports")}
        value={num.format(k.reports_6h)}
        lang={lang}
      />
      <Tile
        id="rain"
        label={t(lang, "kpi.rain")}
        value={k.rain_3h_max_mm === null ? null : num.format(k.rain_3h_max_mm)}
        lang={lang}
      />
      <Tile
        id="gauge"
        label={t(lang, "kpi.gauge")}
        value={g ? g.name : null}
        lang={lang}
        extra={
          g && (
            <span className="kpi-sub">
              <SeverityBadge severity={(4 - g.siaga) as Severity} lang={lang} /> Siaga {g.siaga}
              {g.level_cm !== null && ` ${num.format(g.level_cm)} cm`}
            </span>
          )
        }
      />
      <Tile
        id="satellite"
        label={t(lang, "kpi.satellite")}
        value={
          k.satellite_last_acquired_at === null
            ? null
            : formatAge(k.satellite_last_acquired_at, new Date(data.generated_at), lang)
        }
        lang={lang}
      />
    </section>
  );
}
