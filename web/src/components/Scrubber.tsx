import { BarChart, type BarSeriesOption } from "echarts/charts";
import { GridComponent, type GridComponentOption } from "echarts/components";
import * as echarts from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";
import { useEffect, useRef } from "react";
import { formatWib } from "../format";
import { t, type Lang } from "../i18n";
import { STATUS_COLORS } from "../theme";
import { hourTime, HOUR_MS } from "../timeline";
import type { Timeline } from "../types";

echarts.use([BarChart, GridComponent, CanvasRenderer]);
type Option = echarts.ComposeOption<BarSeriesOption | GridComponentOption>;

interface Props {
  timeline: Timeline;
  hour: number;
  onHour: (hour: number) => void;
  /** Kelurahan at "Indikasi banjir" or worse per hour; null = no data that hour. */
  indicated: (number | null)[];
  /** The live timeline: its last hour is "now". */
  live: boolean;
  lang: Lang;
}

/** Slim 7-day histogram along the bottom; the whole strip is one keyboard slider. */
export function Scrubber({ timeline, hour, onHour, indicated, live, lang }: Props) {
  const chartEl = useRef<HTMLDivElement>(null);
  const chart = useRef<echarts.ECharts | null>(null);
  const n = timeline.hours;
  const last = n - 1;
  const at = (i: number) => hourTime(timeline, i).toISOString();
  const pct = (h: number) => `${((h + 0.5) / n) * 100}%`;

  useEffect(() => {
    if (!chartEl.current) return;
    const c = echarts.init(chartEl.current, null, { renderer: "canvas" });
    chart.current = c;
    const resize = new ResizeObserver(() => c.resize());
    resize.observe(chartEl.current);
    return () => {
      resize.disconnect();
      c.dispose();
    };
  }, []);

  useEffect(() => {
    const option: Option = {
      animation: false,
      grid: { left: 0, right: 0, top: 2, bottom: 0, outerBoundsMode: "none" },
      xAxis: { type: "category", show: false, data: indicated.map((_, i) => i) },
      yAxis: { type: "value", show: false, min: 0, max: (v) => Math.max(v.max, 1) },
      series: [
        {
          type: "bar",
          silent: true,
          barCategoryGap: "20%",
          data: indicated,
          itemStyle: { color: STATUS_COLORS[2], opacity: 0.75, borderRadius: [2, 2, 0, 0] },
        },
      ],
    };
    chart.current?.setOption(option, true);
  }, [indicated]);

  const step = (h: number) => onHour(Math.min(last, Math.max(0, h)));
  const onKey = (e: React.KeyboardEvent) => {
    const keys: Record<string, number> = {
      ArrowLeft: hour - 1,
      ArrowDown: hour - 1,
      ArrowRight: hour + 1,
      ArrowUp: hour + 1,
      PageDown: hour - 24,
      PageUp: hour + 24,
      Home: 0,
      End: last,
    };
    const next = keys[e.key];
    if (next === undefined) return;
    e.preventDefault();
    step(next);
  };
  const fromPointer = (e: React.PointerEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    step(Math.floor(((e.clientX - r.left) / r.width) * n));
  };

  const startMs = Date.parse(timeline.start);
  const ticks = timeline.passes
    .map((p) => (Date.parse(p) - startMs) / HOUR_MS)
    .filter((h) => h >= -0.5 && h <= last + 0.5);
  const missing = timeline.status.flatMap((s, i) => (s === null ? [i] : []));
  const time = formatWib(at(hour), lang);

  return (
    <section className="scrubber" aria-label={t(lang, "scrub.title")}>
      <div className="scrub-readout">
        <time dateTime={at(hour)}>{time}</time>
        {live && hour === last && <span className="scrub-now">{t(lang, "scrub.now")}</span>}
        <span className="scrub-range muted">
          {formatWib(at(0), lang)} – {formatWib(at(last), lang)}
        </span>
      </div>
      <div
        className="scrub-track"
        role="slider"
        tabIndex={0}
        aria-label={t(lang, "scrub.label")}
        aria-valuemin={0}
        aria-valuemax={last}
        aria-valuenow={hour}
        aria-valuetext={time}
        onKeyDown={onKey}
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          fromPointer(e);
        }}
        onPointerMove={(e) => {
          if (e.currentTarget.hasPointerCapture(e.pointerId)) fromPointer(e);
        }}
      >
        <div ref={chartEl} className="scrub-chart" aria-hidden="true" />
        {missing.map((i) => (
          <i
            key={i}
            className="scrub-gap"
            style={{ left: `${(i / n) * 100}%`, width: `${100 / n}%` }}
          />
        ))}
        {ticks.map((h) => (
          <i
            key={h}
            className="scrub-pass"
            data-testid="pass-tick"
            style={{ left: pct(h) }}
            title={t(lang, "scrub.pass")}
          />
        ))}
        <i className="scrub-handle" style={{ left: pct(hour) }} />
      </div>
    </section>
  );
}
