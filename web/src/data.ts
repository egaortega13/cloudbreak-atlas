import type { FeatureCollection } from "geojson";
import type { EventMeta, EventTimeline, NowData, Places, Timeline, VulnData } from "./types";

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

export function loadTimeline(): Promise<Timeline> {
  return getJson<Timeline>("timeline.json");
}

export function loadPlaces(): Promise<Places> {
  return getJson<Places>("places.json");
}

/** Past events ship with the site (web/public/events), not from R2: they never change. */
async function getEventJson<T>(name: string): Promise<T> {
  const res = await fetch(`${import.meta.env.BASE_URL}events/${name}`);
  if (!res.ok) throw new Error(`events/${name}: HTTP ${res.status}`);
  return (await res.json()) as T;
}

export function loadEventIndex(): Promise<(EventMeta & { passes: string[] })[]> {
  return getEventJson("index.json");
}

export function loadEvent(id: string): Promise<EventTimeline> {
  return getEventJson<EventTimeline>(`${id}.json`);
}

export const STATIC_BASE: string = import.meta.env.VITE_STATIC_BASE_URL ?? "/static";
