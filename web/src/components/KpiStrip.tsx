import { formatAge } from "../format";
import { t, type Lang } from "../i18n";
import type { HourKpis } from "../kpis";
import { HOUR_MS } from "../timeline";
import type { Severity } from "../types";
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
        {top} <br />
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

interface Props {
  kpis: HourKpis;
  at: Date;
  /** Live latest hour only: now.json's last satellite image, for when the last pass is older
   * than the timeline window (Sentinel-1 revisits every 6-12 days). */
  satelliteAt?: string | null;
  lang: Lang;
}

export function KpiStrip({ kpis, at, satelliteAt = null, lang }: Props) {
  const num = new Intl.NumberFormat(lang === "id" ? "id-ID" : "en-GB", {
    maximumFractionDigits: 1,
  });
  const g = kpis.gaugeWorst;
  const n = (x: number | null) => (x === null ? null : num.format(x));
  return (
    <section className="kpis" aria-label="KPI">
      <Tile id="flagged" label={t(lang, "kpi.flagged")} value={n(kpis.flagged)} lang={lang} />
      <Tile id="reports" label={t(lang, "kpi.reports")} value={n(kpis.reports6h)} lang={lang} />
      <Tile id="rain" label={t(lang, "kpi.rain")} value={n(kpis.rain3hMax)} lang={lang} />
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
          kpis.passAgeH !== null
            ? formatAge(new Date(at.getTime() - kpis.passAgeH * HOUR_MS).toISOString(), at, lang)
            : satelliteAt
              ? formatAge(satelliteAt, at, lang)
              : null
        }
        lang={lang}
      />
    </section>
  );
}
