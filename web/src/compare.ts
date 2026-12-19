import type { HourKpis } from "./kpis";

/** One side of a comparison: the live 7-day timeline or a past event, at one hour. */
export interface Moment {
  source: "live" | string;
  hour: number;
}

const diff = (a: number | null, b: number | null) => (a === null || b === null ? null : b - a);

/** Change B − A per KPI; null when either side has no value. The worst gauge's change is its
 * level change, and only when both sides name the same gauge. */
export function kpiDelta(a: HourKpis, b: HourKpis): Record<keyof HourKpis, number | null> {
  const ga = a.gaugeWorst;
  const gb = b.gaugeWorst;
  return {
    flagged: diff(a.flagged, b.flagged),
    reports6h: diff(a.reports6h, b.reports6h),
    rain3hMax: ((d) => (d === null ? null : Math.round(d * 10) / 10))(
      diff(a.rain3hMax, b.rain3hMax),
    ),
    gaugeWorst: ga && gb && ga.name === gb.name ? diff(ga.level_cm, gb.level_cm) : null,
    passAgeH: diff(a.passAgeH, b.passAgeH),
  };
}
