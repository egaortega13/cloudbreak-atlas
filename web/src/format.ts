import { t, type Lang } from "./i18n";
import type { NowData } from "./types";

const HOUR_MS = 3_600_000;

/** "23 Jan 12.00 WIB": every time is stored in UTC and shown in Asia/Jakarta. */
export function formatWib(iso: string, lang: Lang): string {
  const parts = new Intl.DateTimeFormat(lang === "id" ? "id-ID" : "en-GB", {
    timeZone: "Asia/Jakarta",
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date(iso));
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  const month = get("month").replace(".", "");
  return `${get("day")} ${month} ${get("hour")}.${get("minute")} WIB`;
}

export function formatAge(iso: string | null, now: Date, lang: Lang): string {
  if (iso === null) return t(lang, "age.none");
  const ms = Math.max(0, now.getTime() - new Date(iso).getTime());
  if (ms < HOUR_MS) return t(lang, "age.minutes", { n: Math.round(ms / 60_000) });
  if (ms < 48 * HOUR_MS) return t(lang, "age.hours", { n: Math.floor(ms / HOUR_MS) });
  return t(lang, "age.days", { n: Math.floor(ms / (24 * HOUR_MS)) });
}

/** True when there is no satellite image, or the last one is older than 24 h. */
export function satelliteIsStale(data: NowData): boolean {
  const last = data.kpis.satellite_last_acquired_at;
  if (last === null) return true;
  return new Date(data.generated_at).getTime() - new Date(last).getTime() > 24 * HOUR_MS;
}

/** A 0–1 score with three decimals in the reader's locale; "—" when there is none. */
export function formatMetric(value: number | null, lang: Lang, digits = 3): string {
  if (value === null) return "—";
  return value.toLocaleString(lang === "id" ? "id-ID" : "en-GB", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}
