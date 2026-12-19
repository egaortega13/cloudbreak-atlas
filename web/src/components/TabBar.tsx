import { t, type Lang } from "../i18n";

export type Tab = "now" | "history" | "compare" | "method";
const TABS: Tab[] = ["now", "history", "compare", "method"];

interface Props {
  tab: Tab;
  lang: Lang;
  onTab: (tab: Tab) => void;
}

export function TabBar({ tab, lang, onTab }: Props) {
  return (
    <nav className="tabs" role="tablist" aria-label={t(lang, "tab.label")}>
      {TABS.map((name) => (
        <button
          key={name}
          type="button"
          role="tab"
          aria-selected={tab === name}
          className={tab === name ? "tab active" : "tab"}
          onClick={() => onTab(name)}
        >
          {t(lang, `tab.${name}`)}
        </button>
      ))}
    </nav>
  );
}
