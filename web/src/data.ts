import type { FeatureCollection } from "geojson";
import type { NowData, VulnData } from "./types";

export const DATA_BASE: string = import.meta.env.VITE_DATA_BASE_URL ?? "/data";

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${DATA_BASE}/${path}`, { cache: "no-cache" });
  if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
  return (await res.json()) as T;
}

export function loadNow(): Promise<NowData> {
  return getJson<NowData>("now.json");
}

export function loadVuln(): Promise<VulnData> {
  return getJson<VulnData>("vulnerability.json");
}

export function loadGeo(name: "reports" | "gauges" | "satellite"): Promise<FeatureCollection> {
  return getJson<FeatureCollection>(`${name}.geojson`);
}

export const STATIC_BASE: string = import.meta.env.VITE_STATIC_BASE_URL ?? "/static";
