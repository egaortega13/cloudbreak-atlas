import { t, type Lang } from "../i18n";

export function Disclaimer({ lang }: { lang: Lang }) {
  return (
    <p className="disclaimer" data-testid="disclaimer" role="note">
      <span>{t(lang, "disclaimer")}</span>{" "}
      <span className="disclaimer-follow">{t(lang, "disclaimer.follow")}</span>{" "}
      <a href="https://bpbd.jakarta.go.id" target="_blank" rel="noreferrer">
        BPBD DKI
      </a>{" "}
      <a href="https://www.bmkg.go.id" target="_blank" rel="noreferrer">
        BMKG
      </a>
    </p>
  );
}
