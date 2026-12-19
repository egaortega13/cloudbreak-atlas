import { cellOf } from "./aoi";
import type { Places, Timeline } from "./types";

/** Distinct IMERG cell columns of the codes (places gives each kelurahan's centroid). */
export function cellColumns(tl: Timeline, places: Places, codes: string[]): number[] {
  const index = new Map(tl.rain.cells.map((c, i) => [c, i]));
  const cols = new Set<number>();
  for (const code of codes) {
    const p = places.kelurahan[code];
    const col = p ? index.get(cellOf(p[3], p[4])) : undefined;
    // A cell with no rain rows at all is "no data" for every hour.
    cols.add(col ?? -1);
  }
  return [...cols];
}

function cellMm(tl: Timeline, hour: number, col: number): number | null {
  if (col < 0) return null;
  const v = tl.rain.mm10[hour]?.[col];
  return v === undefined || v === null ? null : v / 10;
}

/** Mean hourly rain (mm) over the AOI's cells; null when any cell has no value that hour. */
export function rainSeries(tl: Timeline, places: Places, codes: string[]): (number | null)[] {
  const cols = cellColumns(tl, places, codes);
  return Array.from({ length: tl.hours }, (_, h) => {
    if (cols.length === 0) return null;
    const vals = cols.map((c) => cellMm(tl, h, c));
    if (vals.some((v) => v === null)) return null;
    return (vals as number[]).reduce((a, b) => a + b, 0) / vals.length;
  });
}

/** Highest 3-hour rain (mm) over the AOI's cells ending at hour i; null unless all 3 hours of a
 * cell are present (IMERG Early lags ~5 h), and null when no cell is complete. */
export function rain3hMaxFor(
  tl: Timeline,
  places: Places,
  codes: string[],
  i: number,
): number | null {
  if (i < 2) return null;
  let best: number | null = null;
  for (const col of cellColumns(tl, places, codes)) {
    const vals = [i - 2, i - 1, i].map((h) => cellMm(tl, h, col));
    if (vals.some((v) => v === null)) continue;
    const sum = (vals as number[]).reduce((a, b) => a + b, 0);
    best = best === null ? sum : Math.max(best, sum);
  }
  return best === null ? null : Math.round(best * 10) / 10;
}

export function affectedSeries(
  tl: Timeline,
  codes: string[],
): { indicated: (number | null)[]; watch: (number | null)[] } {
  const inAoi = new Set(codes);
  const indicated: (number | null)[] = [];
  const watch: (number | null)[] = [];
  for (const s of tl.status) {
    if (s === null || codes.length === 0) {
      indicated.push(null);
      watch.push(null);
      continue;
    }
    const rows = Object.entries(s).filter(([code]) => inAoi.has(code));
    indicated.push(rows.filter(([, [st]]) => st >= 2).length);
    watch.push(rows.filter(([, [st]]) => st === 1).length);
  }
  return { indicated, watch };
}

/** Gauge readings as [epoch ms, level_cm, siaga]; nulls stay, so lines break instead of
 * dropping to 0. */
export function gaugeSeries(
  tl: Timeline,
): { id: string; name: string; points: [number, number | null, number | null][] }[] {
  return tl.gauges.map((g) => ({
    id: g.id,
    name: g.name,
    points: g.readings.map(([t, level, siaga]) => [Date.parse(t), level, siaga]),
  }));
}
