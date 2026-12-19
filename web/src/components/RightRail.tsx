import { BarChart, LineChart } from "echarts/charts";
import {
  GridComponent,
  MarkAreaComponent,
  MarkLineComponent,
  TooltipComponent,
} from "echarts/components";
import * as echarts from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Aoi } from "../aoi";
import { areaChartOption, breakdownAt, type ChartOption } from "../charts";
import { t, type Lang } from "../i18n";
import { SIAGA_COLORS, SIAGA_UNKNOWN, STATUS_COLORS } from "../theme";
import type { Places, Timeline } from "../types";

echarts.use([
  BarChart,
  LineChart,
  GridComponent,
  TooltipComponent,
  MarkLineComponent,
  MarkAreaComponent,
  CanvasRenderer,
]);

export type SourceFilter = "all" | "reports" | "gauges";
type Pill = "affected" | "rain";

function Chart({ option }: { option: ChartOption }) {
  const el = useRef<HTMLDivElement>(null);
  const chart = useRef<echarts.ECharts | null>(null);
  useEffect(() => {
    if (!el.current) return;
    const c = echarts.init(el.current);
    chart.current = c;
    const resize = new ResizeObserver(() => c.resize());
    resize.observe(el.current);
    return () => {
      resize.disconnect();
      c.dispose();
    };
  }, []);
  useEffect(() => {
    chart.current?.setOption(option, true);
  }, [option]);
  return <div ref={el} className="area-chart" data-testid="area-chart" />;
}

interface Props {
  timeline: Timeline;
  places: Places;
  codes: string[];
  hour: number;
  lang: Lang;
  aoi: Aoi;
  onAoi: (aoi: Aoi) => void;
  source: SourceFilter;
  onSource: (source: SourceFilter) => void;
}

export function RightRail(props: Props) {
  const { timeline, places, codes, hour, lang, aoi, onAoi, source, onSource } = props;
  const [pill, setPill] = useState<Pill>("affected");
  const kabkota = useMemo(
    () => [...new Set(Object.values(places.kelurahan).map((p) => p[2]))].sort(),
    [places],
  );
  const option = useMemo(
    () => areaChartOption(timeline, places, codes, lang, hour),
    [timeline, places, codes, lang, hour],
  );
  const rows = breakdownAt(timeline, places, codes, hour);
  const empty = codes.length === 0;

  return (
    <section className="right-rail" data-testid="right-rail" aria-label={t(lang, "rail.title")}>
      <div className="filters">
        <label>
          <span>{t(lang, "rail.area")}</span>
          <select
            value={aoi.kind === "kabkota" ? aoi.name : ""}
            onChange={(e) =>
              onAoi(e.target.value ? { kind: "kabkota", name: e.target.value } : { kind: "all" })
            }
          >
            <option value="">{t(lang, "rail.area.all")}</option>
            {kabkota.map((k) => (
              <option key={k} value={k}>
                {k}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span>{t(lang, "rail.source")}</span>
          <select value={source} onChange={(e) => onSource(e.target.value as SourceFilter)}>
            {(["all", "reports", "gauges"] as const).map((s) => (
              <option key={s} value={s}>
                {t(lang, `rail.source.${s}`)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="pills" role="tablist">
        {(["affected", "rain"] as const).map((p) => (
          <button
            key={p}
            type="button"
            role="tab"
            aria-selected={pill === p}
            className="pill"
            onClick={() => setPill(p)}
          >
            {t(lang, `rail.${p}`)}
          </button>
        ))}
      </div>
      <div role="tabpanel">
        {empty ? (
          <p className="empty">{t(lang, "rail.empty")}</p>
        ) : pill === "affected" ? (
          <Breakdown rows={rows} lang={lang} />
        ) : (
          <>
            <Chart option={option} />
            <ul className="siaga-key" aria-label={t(lang, "chart.gauge")}>
              {([1, 2, 3, 4] as const).map((s) => (
                <li key={s}>
                  <i style={{ background: SIAGA_COLORS[s] }} aria-hidden="true" />
                  Siaga {s}
                </li>
              ))}
              <li>
                <i className="dashed" style={{ borderColor: SIAGA_UNKNOWN }} aria-hidden="true" />
                {t(lang, "chart.siaga.unknown")}
              </li>
            </ul>
          </>
        )}
      </div>
    </section>
  );
}

function Breakdown({ rows, lang }: { rows: ReturnType<typeof breakdownAt>; lang: Lang }) {
  if (rows === null) return <p className="empty">{t(lang, "scrub.missing")}</p>;
  if (rows.length === 0) return <p className="empty">{t(lang, "rail.none")}</p>;
  return (
    <ol className="breakdown" data-testid="breakdown">
      {rows.map((r) => (
        <li key={`${r.kabkota}|${r.kecamatan}`}>
          <span className="bd-name">{r.kecamatan}</span>
          <span className="bd-count">
            {r.indicated}
            <span className="muted">/{r.total}</span>
          </span>
          <span className="bd-area muted">{r.kabkota}</span>
          <i className="bd-share" aria-hidden="true">
            <b
              style={{
                width: `${(r.indicated / r.total) * 100}%`,
                background: STATUS_COLORS[2],
              }}
            />
          </i>
        </li>
      ))}
    </ol>
  );
}
