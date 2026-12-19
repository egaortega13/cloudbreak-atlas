import validation from "../data/validation.json";
import { formatMetric, formatWib } from "../format";
import { t, type Lang } from "../i18n";
import type { SarMethod, Validation } from "../types";

const DATA = validation as Validation;
const REPO = "https://github.com/egaortega13/cloudbreak-atlas/blob/main";
const METHOD_NAME: Record<SarMethod, string> = { otsu: "Otsu", unet: "U-Net", gfm: "GFM" };
const LIMITS = ["truth", "negatives", "domain", "replay"];

function Empty({ lang, cols }: { lang: Lang; cols: number }) {
  return (
    <tr>
      <td colSpan={cols} className="muted">
        {t(lang, "method.empty")}
      </td>
    </tr>
  );
}

function ScoreCells({
  s,
  lang,
}: {
  s: { precision: number | null; recall: number | null; f1: number | null; csi: number | null };
  lang: Lang;
}) {
  return (
    <>
      <td className="num">{formatMetric(s.precision, lang)}</td>
      <td className="num">{formatMetric(s.recall, lang)}</td>
      <td className="num">{formatMetric(s.f1, lang)}</td>
      <td className="num">{formatMetric(s.csi, lang)}</td>
    </>
  );
}

function ScoreHeads({ lang }: { lang: Lang }) {
  return (
    <>
      <th className="num">{t(lang, "method.precision")}</th>
      <th className="num">{t(lang, "method.recall")}</th>
      <th className="num">F1</th>
      <th className="num">CSI</th>
    </>
  );
}

export function MethodTab({ lang }: { lang: Lang }) {
  const chosen = (m: SarMethod) => (m === DATA.sar_mask ? "chosen" : undefined);
  return (
    <main className="method" data-testid="method">
      <section className="method-head">
        <h2>{t(lang, "method.title")}</h2>
        <p>
          {t(lang, "method.chosen")}{" "}
          <strong data-testid="sar-mask">{METHOD_NAME[DATA.sar_mask]}</strong>
          <span className="muted">
            {" "}
            · {t(lang, "method.version", { v: DATA.method_version })} ·{" "}
            {formatWib(DATA.generated_at, lang)}
          </span>
        </p>
      </section>

      <section>
        <h3>{t(lang, "method.stage1")}</h3>
        <p className="muted">{t(lang, "method.stage1.note")}</p>
        <table>
          <thead>
            <tr>
              <th>{t(lang, "method.method")}</th>
              <ScoreHeads lang={lang} />
            </tr>
          </thead>
          <tbody>
            {DATA.stage1.length === 0 && <Empty lang={lang} cols={5} />}
            {DATA.stage1.map((r) => (
              <tr key={r.method} className={chosen(r.method)}>
                <td>{METHOD_NAME[r.method]}</td>
                <ScoreCells s={r} lang={lang} />
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section>
        <h3>{t(lang, "method.stage2")}</h3>
        <p className="muted">{t(lang, "method.stage2.note")}</p>
        <table>
          <thead>
            <tr>
              <th>{t(lang, "method.event")}</th>
              <th>{t(lang, "method.method")}</th>
              <th className="num">{t(lang, "method.scored")}</th>
              <ScoreHeads lang={lang} />
            </tr>
          </thead>
          <tbody>
            {DATA.stage2.length === 0 && <Empty lang={lang} cols={7} />}
            {DATA.stage2.map((r) => (
              <tr
                key={`${r.event}-${r.method}`}
                className={r.event === "all" ? `total ${chosen(r.method) ?? ""}` : undefined}
              >
                <td>{r.event === "all" ? t(lang, "method.all") : r.event}</td>
                <td>{METHOD_NAME[r.method]}</td>
                <td className="num">{r.n_scored}</td>
                <ScoreCells s={r} lang={lang} />
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section>
        <h3>{t(lang, "method.passes")}</h3>
        <table>
          <thead>
            <tr>
              <th>{t(lang, "method.event")}</th>
              <th>{t(lang, "method.pass")}</th>
              <th>{t(lang, "method.method")}</th>
              <th className="num">{t(lang, "method.cover")}</th>
              <th className="num">{t(lang, "method.agree")}</th>
            </tr>
          </thead>
          <tbody>
            {DATA.agreement.length === 0 && <Empty lang={lang} cols={5} />}
            {DATA.agreement.map((r) => (
              <tr key={`${r.pass_time}-${r.method}`}>
                <td>{r.event}</td>
                <td>{formatWib(r.pass_time, lang)}</td>
                <td>{METHOD_NAME[r.method]}</td>
                <td className="num">{formatMetric(r.valid_share, lang, 2)}</td>
                <td className="num">{formatMetric(r.csi_vs_gfm, lang)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section>
        <h3>{t(lang, "method.status")}</h3>
        <p className="muted">{t(lang, "method.status.note")}</p>
        <table>
          <thead>
            <tr>
              <th>{t(lang, "method.event")}</th>
              <th className="num">{t(lang, "method.truth")}</th>
              <th className="num">{t(lang, "method.flagged")}</th>
              <th className="num">{t(lang, "method.hit")}</th>
              <th className="num">{t(lang, "method.hitnews")}</th>
              <th className="num">{t(lang, "method.precision")}</th>
              <th className="num">{t(lang, "method.false")}</th>
              <th className="num">{t(lang, "method.lead")}</th>
            </tr>
          </thead>
          <tbody>
            {DATA.status.length === 0 && <Empty lang={lang} cols={8} />}
            {DATA.status.map((r) => (
              <tr key={r.event}>
                <td>{r.event}</td>
                <td className="num">{r.n_truth}</td>
                <td className="num">{r.n_flagged}</td>
                <td className="num">{formatMetric(r.hit_rate, lang)}</td>
                <td className="num">{formatMetric(r.hit_rate_news_only, lang)}</td>
                <td className="num">{formatMetric(r.precision, lang)}</td>
                <td className="num">{formatMetric(r.false_alarm_rate, lang)}</td>
                <td className="num">{formatMetric(r.lead_time_h, lang, 1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section>
        <h3>{t(lang, "method.limits")}</h3>
        <ul className="limits">
          {LIMITS.map((k) => (
            <li key={k}>{t(lang, `method.limit.${k}`)}</li>
          ))}
        </ul>
        <p className="method-links">
          <a href={`${REPO}/docs/validation/report.md`} target="_blank" rel="noreferrer">
            {t(lang, "method.report")}
          </a>
          <a href={`${REPO}/docs/method.md`} target="_blank" rel="noreferrer">
            {t(lang, "method.doc")}
          </a>
        </p>
      </section>
    </main>
  );
}
