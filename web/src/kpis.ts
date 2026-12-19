import { rain3hMaxFor } from "./series";
import { gaugesAt, hourTime, HOUR_MS, statusAt } from "./timeline";
import type { GaugeWorst, Places, Timeline } from "./types";

/** Top-bar numbers at one hour for one AOI. null = no data (shown as "—"), never 0. */
export interface HourKpis {
  flagged: number | null;
  reports6h: number | null;
  rain3hMax: number | null;
  /** Gauges are upstream signals for the areas below them, so not filtered by the AOI. */
  gaugeWorst: GaugeWorst | null;
  /** Hours since the latest satellite pass; not an area quantity either. */
  passAgeH: number | null;
}

export function kpisAt(tl: Timeline, places: Places, i: number, codes: string[]): HourKpis {
  const t = hourTime(tl, i).getTime();
  const status = statusAt(tl, i);
  const reports = tl.reports6h[i] ?? null;
  const empty = codes.length === 0;
  const known = gaugesAt(tl, i).flatMap((g) =>
    g.siaga === null ? [] : [{ ...g, siaga: g.siaga }],
  );
  // Most severe: lowest siaga number (BPBD's scale is inverted), then highest level.
  const worst = known.sort(
    (a, b) => a.siaga - b.siaga || (b.level_cm ?? -Infinity) - (a.level_cm ?? -Infinity),
  )[0];
  const past = tl.passes.map(Date.parse).filter((p) => p <= t);
  return {
    flagged:
      empty || status === null ? null : codes.filter((c) => (status[c]?.[0] ?? 0) >= 2).length,
    reports6h: empty || reports === null ? null : codes.reduce((n, c) => n + (reports[c] ?? 0), 0),
    rain3hMax: empty ? null : rain3hMaxFor(tl, places, codes, i),
    gaugeWorst: worst
      ? { name: worst.gauge.name, siaga: worst.siaga, level_cm: worst.level_cm }
      : null,
    passAgeH: past.length ? (t - Math.max(...past)) / HOUR_MS : null,
  };
}
