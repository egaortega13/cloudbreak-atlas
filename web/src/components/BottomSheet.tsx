import { useState, type ReactNode } from "react";
import { t, type Lang } from "../i18n";

export interface SheetTab {
  id: string;
  label: string;
  content: ReactNode;
}

/** Phone: tabs Peringatan / Area / Linimasa under the scrubber; one panel at a time.
 * The footer (legend and data age) shows under every tab: it must always be visible. */
export function BottomSheet({
  tabs,
  footer,
  lang,
}: {
  tabs: SheetTab[];
  footer: ReactNode;
  lang: Lang;
}) {
  const [active, setActive] = useState(tabs[0]?.id ?? "");
  const tab = tabs.find((x) => x.id === active) ?? tabs[0];
  return (
    <section className="sheet" data-testid="sheet" aria-label={t(lang, "sheet.label")}>
      <div className="sheet-tabs" role="tablist">
        {tabs.map((x) => (
          <button
            key={x.id}
            type="button"
            role="tab"
            id={`sheet-tab-${x.id}`}
            aria-selected={x.id === tab?.id}
            aria-controls="sheet-panel"
            onClick={() => setActive(x.id)}
          >
            {x.label}
          </button>
        ))}
      </div>
      <div
        className="sheet-panel"
        id="sheet-panel"
        role="tabpanel"
        aria-labelledby={`sheet-tab-${tab?.id ?? ""}`}
      >
        {tab?.content}
      </div>
      {footer}
    </section>
  );
}
