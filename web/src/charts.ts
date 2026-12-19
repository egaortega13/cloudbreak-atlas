import type { BarSeriesOption, LineSeriesOption } from "echarts/charts";
import type {
  GridComponentOption,
  MarkAreaComponentOption,
  MarkLineComponentOption,
  TooltipComponentOption,
} from "echarts/components";
import type { ComposeOption } from "echarts/core";
import { t, type Lang } from "./i18n";
import { gaugeSeries, rainSeries } from "./series";
import { CHROME, RAIN_COLOR, SIAGA_COLORS, SIAGA_UNKNOWN } from "./theme";
import { hourTime, HOUR_MS, statusAt } from "./timeline";
import type { Places, Timeline } from "./types";

export type ChartOption = ComposeOption<
  | BarSeriesOption
  | LineSeriesOption
  | GridComponentOption
  | TooltipComponentOption
  | MarkLineComponentOption
  | MarkAreaComponentOption
>;

type Pt = [number, number | null];

/** Axis tick in WIB: "24 Jan" at midnight, "12.00" on other whole hours, nothing between. */
function wibTick(ms: number, lang: Lang): string {
  const parts = new Intl.DateTimeFormat(lang === "id" ? "id-ID" : "en-GB", {
    timeZone: "Asia/Jakarta",
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date(ms));
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  if (get("minute") !== "00") return "";
  const hour = get("hour");
  return hour === "00" ? `${get("day")} ${get("month").replace(".", "")}` : `${hour}.00`;
}

/** One line series per (gauge, siaga): each segment takes its later reading's siaga, and a
 * segment touching a null level is not drawn, so lines break instead of dropping to 0. */
function gaugeLines(tl: Timeline): LineSeriesOption[] {
  return gaugeSeries(tl).flatMap((g) => {
    const bySiaga = new Map<number | null, Pt[]>();
    g.points.forEach(([time, level, siaga], j) => {
      const prev = g.points[j - 1];
      if (!prev || prev[1] === null || level === null) return;
      const seg = bySiaga.get(siaga) ?? [];
      seg.push([prev[0], prev[1]], [time, level], [time, null]);
      bySiaga.set(siaga, seg);
    });
    return [...bySiaga].map(([siaga, data]): LineSeriesOption => {
      const known = siaga !== null && siaga in SIAGA_COLORS;
      return {
        type: "line",
        name: g.name,
        xAxisIndex: 1,
        yAxisIndex: 1,
        showSymbol: false,
        connectNulls: false,
        data,
        lineStyle: known
          ? { color: SIAGA_COLORS[siaga as keyof typeof SIAGA_COLORS], width: 1.5 }
          : { color: SIAGA_UNKNOWN, width: 1.5, type: "dashed" },
        itemStyle: {
          color: known ? SIAGA_COLORS[siaga as keyof typeof SIAGA_COLORS] : SIAGA_UNKNOWN,
        },
        tooltip: { valueFormatter: (v) => (v == null ? "—" : `${String(v)} cm`) },
      };
    });
  });
}

/** Rain (mm, top grid) over gauge level (cm, bottom grid): two scales never share an axis. */
export function areaChartOption(
  tl: Timeline,
  places: Places,
  codes: string[],
  lang: Lang,
  hour: number,
): ChartOption {
  const start = hourTime(tl, 0).getTime();
  const end = hourTime(tl, tl.hours - 1).getTime();
  const xMin = start - HOUR_MS / 2;
  const xMax = end + HOUR_MS / 2;
  const rain = rainSeries(tl, places, codes);
  const at = hourTime(tl, hour).getTime();
  const mark: MarkLineComponentOption = {
    silent: true,
    symbol: "none",
    label: { show: false },
    lineStyle: { color: CHROME.text, width: 1, type: "solid" },
    data: [{ xAxis: at }],
  };
  // IMERG Early lags ~5 h: the trailing hours without rain are labelled, never drawn as 0.
  let lag = rain.length;
  while (lag > 0 && rain[lag - 1] === null) lag--;
  const pending: MarkAreaComponentOption | undefined =
    lag < rain.length
      ? {
          silent: true,
          itemStyle: { color: "rgba(139,152,165,0.10)" },
          label: { color: CHROME.muted, fontSize: 11, position: "insideTop" },
          data: [
            [
              {
                name: t(lang, "chart.rain.pending"),
                xAxis: hourTime(tl, lag).getTime() - HOUR_MS / 2,
              },
              { xAxis: xMax },
            ],
          ],
        }
      : undefined;
  const axisLabel = { color: CHROME.muted, fontSize: 11 };
  const split = { lineStyle: { color: CHROME.hairline } };
  return {
    animation: false,
    tooltip: {
      trigger: "axis",
      backgroundColor: CHROME.raised,
      borderColor: CHROME.hairline,
      textStyle: { color: CHROME.text },
    },
    grid: [
      { left: 36, right: 8, top: 18, height: "34%" },
      { left: 36, right: 8, top: "58%", bottom: 22 },
    ],
    xAxis: [
      {
        type: "time",
        gridIndex: 0,
        min: xMin,
        max: xMax,
        axisLabel: { show: false },
        axisLine: { lineStyle: { color: CHROME.hairline } },
      },
      {
        type: "time",
        gridIndex: 1,
        min: xMin,
        max: xMax,
        axisLabel: { ...axisLabel, formatter: (v: number) => wibTick(v, lang), hideOverlap: true },
        axisLine: { lineStyle: { color: CHROME.hairline } },
      },
    ],
    yAxis: [
      {
        type: "value",
        gridIndex: 0,
        name: "mm",
        nameTextStyle: axisLabel,
        axisLabel,
        splitLine: split,
        minInterval: 1,
      },
      {
        type: "value",
        gridIndex: 1,
        name: "cm",
        nameTextStyle: axisLabel,
        axisLabel,
        splitLine: split,
        scale: true,
      },
    ],
    series: [
      {
        type: "bar",
        name: t(lang, "chart.rain"),
        xAxisIndex: 0,
        yAxisIndex: 0,
        barWidth: "70%",
        data: rain.map((mm, i): Pt => [
          hourTime(tl, i).getTime(),
          mm === null ? null : Math.round(mm * 10) / 10,
        ]),
        itemStyle: { color: RAIN_COLOR, borderRadius: [2, 2, 0, 0] },
        tooltip: {
          valueFormatter: (v) => (v == null ? t(lang, "chart.rain.pending") : `${String(v)} mm`),
        },
        markLine: mark,
        ...(pending && { markArea: pending }),
      },
      ...gaugeLines(tl),
      // Carries the hour marker on the gauge grid even when there are no gauges.
      {
        type: "line",
        name: "",
        xAxisIndex: 1,
        yAxisIndex: 1,
        data: [],
        markLine: mark,
        tooltip: { show: false },
      },
    ],
  };
}

export interface BreakdownRow {
  kecamatan: string;
  kabkota: string;
  indicated: number;
  total: number;
}

/** Kecamatan with kelurahan at "Indikasi banjir" or worse, most first; null = no data that hour. */
export function breakdownAt(
  tl: Timeline,
  places: Places,
  codes: string[],
  hour: number,
): BreakdownRow[] | null {
  const status = statusAt(tl, hour);
  if (status === null) return null;
  const rows = new Map<string, BreakdownRow>();
  for (const code of codes) {
    const p = places.kelurahan[code];
    if (!p) continue;
    const [, kecamatan, kabkota] = p;
    const key = `${kabkota}|${kecamatan}`;
    const row = rows.get(key) ?? { kecamatan, kabkota, indicated: 0, total: 0 };
    row.total += 1;
    if ((status[code]?.[0] ?? 0) >= 2) row.indicated += 1;
    rows.set(key, row);
  }
  return [...rows.values()]
    .filter((r) => r.indicated > 0)
    .sort((a, b) => b.indicated - a.indicated || a.kecamatan.localeCompare(b.kecamatan));
}
