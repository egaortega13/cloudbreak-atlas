// NowData contract — mirrors floodlens.publish.now.build_now (Python).
export type StatusCode = 0 | 1 | 2 | 3;
export type Confidence = 0 | 1 | 2;
export type Severity = 0 | 1 | 2 | 3;
export type SourceId = "rain" | "bmkg_cap" | "petabencana_reports" | "bpbd_gauges" | "gfm";

export interface Source {
  id: SourceId;
  last_success_at: string | null;
  last_observed_at: string | null;
  stale: boolean;
}

export interface GaugeWorst {
  name: string;
  siaga: number;
  level_cm: number | null;
}

export interface Kpis {
  kelurahan_flagged: number;
  reports_6h: number;
  rain_3h_max_mm: number | null;
  gauge_worst: GaugeWorst | null;
  satellite_last_acquired_at: string | null;
}

export interface Alert {
  id: string;
  kind: "gauge" | "report" | "warning" | "satellite";
  params: Record<string, string | number | null>;
  time: string | null;
  lon: number | null;
  lat: number | null;
  source: string;
  severity: Severity;
}

export interface NowData {
  generated_at: string;
  run_ts: string;
  method_version: string;
  sources: Source[];
  kpis: Kpis;
  /** Only kelurahan with status > 0 or confidence ≠ 1; absent codes mean [0, 1]. */
  kelurahan: Record<string, [StatusCode, Confidence]>;
  alerts: Alert[];
}

/** vulnerability.json — mirrors floodlens.publish.now.vulnerability_json (Python). */
export type VulnClass = 1 | 2 | 3;
export type VulnRow = [
  relativeClass: VulnClass,
  perkaClass: VulnClass,
  score: number | null,
  social: number | null,
  economic: number | null,
  physical: number | null,
  environmental: number | null,
  povertyPctProxy: number | null,
];

export interface VulnData {
  method_version: string;
  generated_at: string;
  kelurahan: Record<string, VulnRow>;
}
