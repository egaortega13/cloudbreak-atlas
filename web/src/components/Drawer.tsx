import { useEffect, useRef, type ReactNode } from "react";
import { t, type Lang } from "../i18n";

/** Tablet: the alert rail slides over the map from the left. Esc or × closes it. */
export function Drawer({
  open,
  onClose,
  lang,
  children,
}: {
  open: boolean;
  onClose: () => void;
  lang: Lang;
  children: ReactNode;
}) {
  const el = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    el.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);
  return (
    <div ref={el} className="drawer" id="alert-drawer" hidden={!open} tabIndex={-1}>
      <button type="button" className="drawer-close" onClick={onClose}>
        <span aria-hidden="true">×</span>
        <span className="sr-only">{t(lang, "drawer.close")}</span>
      </button>
      {children}
    </div>
  );
}
