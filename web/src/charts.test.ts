import { describe, expect, it } from "vitest";
import { aoiCodes } from "./aoi";
import { areaChartOption, breakdownAt } from "./charts";
import { SIAGA_COLORS, SIAGA_UNKNOWN } from "./theme";
import { hourTime } from "./timeline";
import placesJson from "../tests/fixtures/data/places.json";
import timelineJson from "../tests/fixtures/data/timeline.json";
import type { Places, Timeline } from "./types";

const TL = timelineJson as unknown as Timeline;
const PLACES = placesJson as unknown as Places;
const ALL = aoiCodes(PLACES, { kind: "all" });

interface Axis {
  gridIndex: number;
  min: number;
  max: number;
}
interface Series {
  name: string;
  type: string;
  xAxisIndex?: number;
  data: [number, number | null][];
  lineStyle?: { color: string; type?: string };
  markLine?: { data: { xAxis: number }[] };
}
const parts = (tl: Timeline, hour = 3) => {
  const o = areaChartOption(tl, PLACES, ALL, "id", hour);
  return {
    o,
    x: o.xAxis as Axis[],
    y: o.yAxis as { gridIndex: number }[],
    s: o.series as Series[],
  };
};

describe("area chart", () => {
  it("area chart has two grids sharing x", () => {
    const { o, x, y } = parts(TL);
    expect(o.grid).toHaveLength(2);
    expect(x.map((a) => a.gridIndex)).toEqual([0, 1]);
    expect(y.map((a) => a.gridIndex)).toEqual([0, 1]);
    expect(x[0]?.min).toBe(x[1]?.min);
    expect(x[0]?.max).toBe(x[1]?.max);
  });

  it("null rain stays a gap", () => {
    const rain = parts(TL).s.find((s) => s.type === "bar");
    expect(rain?.data[1]).toEqual([hourTime(TL, 1).getTime(), 10]);
    expect(rain?.data[2]?.[1]).toBeNull();
    expect(rain?.data[3]?.[1]).toBeNull();
  });

  it("gauge segment takes the later reading's siaga; null levels break the line", () => {
    const lines = parts(TL).s.filter((s) => s.type === "line" && s.name === "Manggarai BKB");
    const orange = lines.find((s) => s.lineStyle?.color === SIAGA_COLORS[2]);
    expect(orange?.data.filter(([, v]) => v !== null).map(([, v]) => v)).toEqual([880, 905]);
    // 850 -> null -> 880: no segment touches the null reading.
    expect(lines.flatMap((s) => s.data).some(([, v]) => v === 850)).toBe(false);
  });

  it("unknown siaga is grey", () => {
    const tl: Timeline = {
      ...TL,
      gauges: [
        {
          id: "x",
          name: "Pos X",
          lon: 106.8,
          lat: -6.2,
          readings: [
            ["2026-01-23T02:00:00Z", 100, null],
            ["2026-01-23T03:00:00Z", 110, null],
          ],
        },
      ],
    };
    const grey = parts(tl).s.find((s) => s.name === "Pos X");
    expect(grey?.lineStyle).toEqual({ color: SIAGA_UNKNOWN, width: 1.5, type: "dashed" });
  });

  it("time ticks read in WIB on whole hours", () => {
    const x = parts(TL).o.xAxis as { axisLabel?: { formatter?: (v: number) => string } }[];
    const f = x[1]?.axisLabel?.formatter;
    expect(f?.(Date.parse("2026-01-23T05:00:00Z"))).toBe("12.00");
    expect(f?.(Date.parse("2026-01-23T17:00:00Z"))).toBe("24 Jan");
    expect(f?.(Date.parse("2026-01-23T05:30:00Z"))).toBe("");
  });

  it("markLine at the selected hour", () => {
    const { s } = parts(TL, 1);
    const marks = s.filter((x) => x.markLine).map((x) => x.markLine?.data[0]?.xAxis);
    expect(marks).toEqual([hourTime(TL, 1).getTime(), hourTime(TL, 1).getTime()]);
  });
});

describe("breakdown", () => {
  it("ranks kecamatan by indicated kelurahan with their share", () => {
    expect(breakdownAt(TL, PLACES, ALL, 3)).toEqual([
      { kecamatan: "Tebet", kabkota: "Kota Adm. Jakarta Selatan", indicated: 2, total: 2 },
    ]);
  });
  it("is null at a missing hour", () => {
    expect(breakdownAt(TL, PLACES, ALL, 2)).toBeNull();
  });
});
