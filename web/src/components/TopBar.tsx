import type { ReactNode } from "react";
import { formatWib } from "../format";
import { t, type Lang } from "../i18n";
import { Disclaimer } from "./Disclaimer";

interface Props {
  lang: Lang;
  generatedAt: string | null;
  onToggleLang: () => void;
  children?: ReactNode;
}

export function TopBar({ lang, generatedAt, onToggleLang, children }: Props) {
  return (
    <header className="topbar">
      <div className="brand">
        <h1>{t(lang, "app.title")}</h1>
        <span className="muted">{t(lang, "app.subtitle")}</span>
      </div>
      {children}
      {generatedAt && (
        <span className="updated">
          {t(lang, "updated", { time: formatWib(generatedAt, lang) })}
        </span>
      )}
      <Disclaimer lang={lang} />
      <button
        type="button"
        className="lang"
        onClick={onToggleLang}
        lang={lang === "id" ? "en" : "id"}
      >
        {t(lang, "lang.toggle")}
      </button>
    </header>
  );
}
