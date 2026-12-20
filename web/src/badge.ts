/** Data-quality badge (PRD §8): a shields.io endpoint computed at request time from now.json,
 * so a pipeline that stops writing turns it red instead of freezing on "fresh". */
import type { R2BucketLike } from "./r2serve";
import type { NowData } from "./types";

export interface ShieldsBadge {
  schemaVersion: 1;
  label: "data";
  message: string;
  color: "brightgreen" | "yellow" | "red";
  cacheSeconds: 300;
}

/** Hourly runs: more than 3 h without one means the pipeline has stalled. */
const STALLED_H = 3;
/** Sentinel-1 revisits every 6-12 days, so a stale satellite source is normal between passes. */
const EXPECTED_GAPS = new Set(["gfm"]);

function age(ms: number): string {
  const min = Math.floor(ms / 60_000);
  if (min < 60) return `${min} min`;
  const h = Math.floor(min / 60);
  return h < 48 ? `${h} h` : `${Math.floor(h / 24)} d`;
}

const badge = (message: string, color: ShieldsBadge["color"]): ShieldsBadge => ({
  schemaVersion: 1,
  label: "data",
  message,
  color,
  cacheSeconds: 300,
});

export function dataBadge(now: NowData | null, at: Date): ShieldsBadge {
  // A now.json of the wrong shape (schema drift) also reads as "no data", never a 500.
  const generated = Array.isArray(now?.sources) ? Date.parse(now.generated_at) : NaN;
  if (!now || Number.isNaN(generated)) return badge("no data", "red");
  const ms = at.getTime() - generated;
  if (ms > STALLED_H * 3_600_000) return badge(`stalled · ${age(ms)}`, "red");
  const fresh = now.sources.filter((s) => !s.stale).length;
  const worrying = now.sources.some((s) => s.stale && !EXPECTED_GAPS.has(s.id));
  return badge(
    `${fresh}/${now.sources.length} fresh · ${age(ms)}`,
    worrying ? "yellow" : "brightgreen",
  );
}

export async function badgeResponse(bucket: R2BucketLike, at: Date): Promise<Response> {
  let now: NowData | null = null;
  try {
    const object = await bucket.get("data/now.json");
    if (object) now = (await new Response(object.body).json()) as NowData;
  } catch {
    now = null; // unreadable now.json reads as "no data", never a 500
  }
  return new Response(JSON.stringify(dataBadge(now, at)), {
    headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "public, max-age=300",
    },
  });
}
