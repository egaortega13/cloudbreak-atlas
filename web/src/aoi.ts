import type { Places } from "./types";

export type Ring = [number, number][];
export type Aoi =
  | { kind: "all" }
  | { kind: "box"; ring: Ring }
  | { kind: "kabkota"; name: string }
  | { kind: "kecamatan"; kabkota: string; name: string };

/** IMERG cell of a point, the same formula as dbt stg_kelurahan: floor(x*10)/10 + 0.05. */
export function cellOf(lon: number, lat: number): string {
  const c = (x: number) => (Math.floor(x * 10) / 10 + 0.05).toFixed(2);
  return `${c(lon)},${c(lat)}`;
}

/** Ray casting; the ring is [lon, lat] pairs. */
export function pointInRing([x, y]: [number, number], ring: Ring): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const a = ring[i];
    const b = ring[j];
    if (!a || !b) continue;
    const [xi, yi] = a;
    const [xj, yj] = b;
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

/** Kelurahan codes in the AOI (by centroid for a drawn box), sorted. */
export function aoiCodes(places: Places, aoi: Aoi): string[] {
  return Object.entries(places.kelurahan)
    .filter(([, [, kecamatan, kabkota, lon, lat]]) => {
      switch (aoi.kind) {
        case "all":
          return true;
        case "box":
          return pointInRing([lon, lat], aoi.ring);
        case "kabkota":
          return kabkota === aoi.name;
        case "kecamatan":
          return kabkota === aoi.kabkota && kecamatan === aoi.name;
      }
    })
    .map(([code]) => code)
    .sort();
}

/** Map filter for the "dim outside the picked area" layer; null when nothing is picked.
 * By code: the kelurahan tiles carry code, name and kabkota only (no kecamatan). */
export function aoiDimFilter(aoi: Aoi, codes: string[]): unknown[] | null {
  if (aoi.kind !== "kabkota" && aoi.kind !== "kecamatan") return null;
  return ["!", ["in", ["get", "code"], ["literal", codes]]];
}
