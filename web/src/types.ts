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

export type SarMethod = "otsu" | "unet" | "gfm";

/** Pixel or kelurahan confusion scores; null where a denominator is zero. */
interface Scores {
  precision: number | null;
  recall: number | null;
  f1: number | null;
  csi: number | null;
}

/** web/src/data/validation.json, written by `python -m floodlens validate`. */
export interface Validation {
  method_version: string;
  generated_at: string;
  stage1: (Scores & { method: SarMethod })[];
  stage2: (Scores & { event: string; method: SarMethod; n_scored: number })[];
  agreement: {
    event: string;
    pass_time: string;
    method: SarMethod;
    valid_share: number | null;
    csi_vs_gfm: number | null;
  }[];
  status: {
    event: string;
    n_kelurahan: number;
    n_truth: number;
    n_flagged: number;
    hit_rate: number | null;
    precision: number | null;
    false_alarm_rate: number | null;
    lead_time_h: number | null;
    n_lead: number;
    n_news_only: number;
    hit_rate_news_only: number | null;
  }[];
  sar_mask: SarMethod;
}

/** timeline.json — mirrors floodlens.publish.timeline.build_timeline (Python).
 * Hour i is `start + i h`; null means no data for that hour (never "no flood"). */
export interface Timeline {
  method_version: string;
  generated_at: string;
  start: string;
  hours: number;
  status: (Record<string, [StatusCode, Confidence]> | null)[];
  reports6h: (Record<string, number> | null)[];
  rain: { cells: string[]; mm10: (number | null)[][] };
  gauges: {
    id: string;
    name: string;
    lon: number | null;
    lat: number | null;
    readings: [time: string, levelCm: number | null, siaga: number | null][];
  }[];
  reports: {
    id: string;
    time: string;
    lon: number | null;
    lat: number | null;
    depth_cm: number | null;
    url: string;
  }[];
  depth_tiers_cm: [number, number];
  passes: string[];
}

export interface EventMeta {
  id: string;
  name: string;
  window_start: string;
  window_end: string;
}

export type EventTimeline = Timeline & { event: EventMeta };

/** places.json: [name, kecamatan, kabkota, lon, lat, hand_m]. */
export interface Places {
  kelurahan: Record<
    string,
    [
      name: string,
      kecamatan: string,
      kabkota: string,
      lon: number,
      lat: number,
      handM: number | null,
    ]
  >;
}
