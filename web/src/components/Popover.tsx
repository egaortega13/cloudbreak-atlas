import type { ReactNode } from "react";
import { alertTitle } from "../alerts";
import { formatAge, formatWib } from "../format";
import { t, type Lang } from "../i18n";
import { STATUS_ICONS } from "../theme";
import type { Alert, Confidence, Places, StatusCode } from "../types";
import { SeverityBadge } from "./SeverityBadge";

export interface Row {
  label: string;
  value: ReactNode;
  /** Explains a term (HAND) without a sentence on screen. */
  hint?: string;
}

/** Feature popover: a title and label/value rows. Values are tabular; status carries its icon. */
export function Popover({ title, rows }: { title: string; rows: Row[] }) {
  return (
    <div className="popover" data-testid="popover">
      <strong>{title}</strong>
      <dl>
        {rows.map((r) => (
          <div key={r.label}>
            <dt title={r.hint}>{r.label}</dt>
            <dd>{r.value}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

const coords = (lat: number, lon: number) => `${lat.toFixed(5)}, ${lon.toFixed(5)}`;

export function alertRows(alert: Alert, now: Date, lang: Lang): Row[] {
  const p = alert.params;
  const rows: Row[] = [
    {
      label: t(lang, "pop.severity"),
      value: <SeverityBadge severity={alert.severity} lang={lang} />,
    },
  ];
  if (alert.kind === "report" && p.depth_cm != null) {
    rows.push({ label: t(lang, "pop.depth"), value: `${String(p.depth_cm)} cm` });
  }
  if (alert.kind === "gauge") {
    rows.push({
      label: t(lang, "pop.level"),
      value: p.level_cm == null ? "—" : `${String(p.level_cm)} cm · Siaga ${String(p.siaga)}`,
    });
  }
  if (alert.lat !== null && alert.lon !== null) {
    rows.push({ label: t(lang, "pop.coords"), value: coords(alert.lat, alert.lon) });
  }
  if (alert.time) {
    rows.push({
      label: t(lang, "pop.age"),
      value: `${formatWib(alert.time, lang)} · ${formatAge(alert.time, now, lang)}`,
    });
  }
  rows.push({ label: t(lang, "pop.source"), value: alert.source });
  return rows;
}

export function alertPopover(alert: Alert, now: Date, lang: Lang) {
  return <Popover title={alertTitle(alert, lang)} rows={alertRows(alert, now, lang)} />;
}

/** A kelurahan at one hour. status null = no run that hour (never "no indication"). */
export function kelurahanPopover(
  code: string,
  places: Places,
  status: Record<string, [StatusCode, Confidence]> | null,
  reports6h: Record<string, number> | null,
  hourAt: Date,
  now: Date,
  lang: Lang,
) {
  const p = places.kelurahan[code];
  const [s, c] = status?.[code] ?? [0, 1];
  const fmt = new Intl.NumberFormat(lang === "id" ? "id-ID" : "en-GB", {
    maximumFractionDigits: 1,
  });
  const rows: Row[] = [
    {
      label: t(lang, "pop.status"),
      value:
        status === null ? (
          t(lang, "scrub.missing")
        ) : (
          <>
            <span aria-hidden="true">{STATUS_ICONS[s]}</span> {t(lang, `status.${s}`)}
          </>
        ),
    },
    {
      label: t(lang, "confidence.title"),
      value: status === null ? "—" : t(lang, `confidence.${c}`),
    },
    {
      label: t(lang, "pop.reports"),
      value: reports6h === null ? "—" : String(reports6h[code] ?? 0),
    },
  ];
  if (p) {
    const [, , , lon, lat, hand] = p;
    rows.push(
      { label: t(lang, "pop.coords"), value: coords(lat, lon) },
      {
        label: "HAND",
        hint: t(lang, "pop.hand.hint"),
        value: hand === null ? "—" : `${fmt.format(hand)} m`,
      },
    );
  }
  rows.push({
    label: t(lang, "pop.age"),
    value: `${formatWib(hourAt.toISOString(), lang)} · ${formatAge(hourAt.toISOString(), now, lang)}`,
  });
  const title = p ? `${p[0]} · ${p[1]}` : code;
  return <Popover title={title} rows={rows} />;
}
