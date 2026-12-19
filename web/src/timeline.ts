import type { Feature, FeatureCollection, Point } from "geojson";
import type { Alert, Confidence, Severity, StatusCode, Timeline } from "./types";

export const HOUR_MS = 3_600_000;
const REPORT_WINDOW_MS = 6 * HOUR_MS;
const GAUGE_MAX_AGE_MS = 24 * HOUR_MS;

export function hourTime(tl: Timeline, i: number): Date {
  return new Date(Date.parse(tl.start) + i * HOUR_MS);
}

/** Status per kelurahan at hour i; null = no run that hour (show "no data", never "safe"). */
export function statusAt(tl: Timeline, i: number): Record<string, [StatusCode, Confidence]> | null {
  return tl.status[i] ?? null;
}

/** Same tiers as floodlens.publish.now.report_severity. */
export function reportSeverity(depthCm: number | null, tiers: [number, number]): Severity {
  if (depthCm === null || depthCm < tiers[0]) return 1;
  return depthCm <= tiers[1] ? 2 : 3;
}

function point(lon: number | null, lat: number | null): Point | null {
  return lon === null || lat === null ? null : { type: "Point", coordinates: [lon, lat] };
}

function fc(features: (Feature | null)[]): FeatureCollection {
  return { type: "FeatureCollection", features: features.filter((f): f is Feature => f !== null) };
}

function reportsAt(tl: Timeline, i: number) {
  const t = hourTime(tl, i).getTime();
  return tl.reports.filter((r) => {
    const rt = Date.parse(r.time);
    return rt > t - REPORT_WINDOW_MS && rt <= t;
  });
}

/** Reports of the 6 h before hour i (the same window as the status rules). */
export function reportsFc(tl: Timeline, i: number): FeatureCollection {
  return fc(
    reportsAt(tl, i).map((r) => {
      const geometry = point(r.lon, r.lat);
      if (!geometry) return null;
      const severity = reportSeverity(r.depth_cm, tl.depth_tiers_cm);
      const properties = { id: r.id, time: r.time, depth_cm: r.depth_cm, severity, url: r.url };
      return { type: "Feature", geometry, properties };
    }),
  );
}

/** Each gauge's latest reading at or before hour i (at most 24 h old). */
function latestReadings(tl: Timeline, i: number) {
  const t = hourTime(tl, i).getTime();
  return tl.gauges.flatMap((g) => {
    const past = g.readings.filter(([time]) => {
      const rt = Date.parse(time);
      return rt <= t && rt > t - GAUGE_MAX_AGE_MS;
    });
    const last = past.at(-1);
    return last ? [{ gauge: g, time: last[0], level_cm: last[1], siaga: last[2] }] : [];
  });
}

export function gaugesFc(tl: Timeline, i: number): FeatureCollection {
  return fc(
    latestReadings(tl, i).map(({ gauge, time, level_cm, siaga }) => {
      const geometry = point(gauge.lon, gauge.lat);
      if (!geometry) return null;
      const severity = siaga === null ? 0 : 4 - siaga;
      const properties = { id: gauge.id, name: gauge.name, time, level_cm, siaga, severity };
      return { type: "Feature", geometry, properties };
    }),
  );
}

export function gaugesAt(tl: Timeline, i: number) {
  return latestReadings(tl, i);
}

/** Alerts at a past hour: gauge siaga 1–3 and reports of the last 6 h, ordered like now.json
 * (severity, then newest). BMKG warnings have no archive, so they appear only at "now". */
export function alertsAt(tl: Timeline, i: number): Alert[] {
  const gauges: Alert[] = latestReadings(tl, i)
    .filter((r) => r.siaga !== null && r.siaga <= 3)
    .map(({ gauge, time, level_cm, siaga }) => ({
      id: `gauge:${gauge.id}`,
      kind: "gauge",
      params: { name: gauge.name, siaga, level_cm },
      time,
      lon: gauge.lon,
      lat: gauge.lat,
      source: "BPBD DKI Jakarta",
      severity: (4 - (siaga ?? 4)) as Severity,
    }));
  const reports: Alert[] = reportsAt(tl, i).map((r) => ({
    id: `report:${r.id}`,
    kind: "report",
    params: { depth_cm: r.depth_cm },
    time: r.time,
    lon: r.lon,
    lat: r.lat,
    source: "PetaBencana.id",
    severity: reportSeverity(r.depth_cm, tl.depth_tiers_cm),
  }));
  return [...gauges, ...reports]
    .sort((a, b) => (b.time ?? "").localeCompare(a.time ?? ""))
    .sort((a, b) => b.severity - a.severity);
}
