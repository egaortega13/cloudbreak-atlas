import { t, type Lang } from "./i18n";
import type { Alert } from "./types";

/** Human title of an alert, from its kind and params (no sentences, just the fact). */
export function alertTitle(alert: Alert, lang: Lang): string {
  const p = alert.params as Record<string, string | number>;
  if (alert.kind === "report") {
    return p.depth_cm == null ? t(lang, "alert.report") : t(lang, "alert.report_depth", p);
  }
  return t(lang, `alert.${alert.kind}`, p);
}
