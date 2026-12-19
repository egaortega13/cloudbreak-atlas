import { useSyncExternalStore } from "react";

/** PRD §10.4: three columns from 1280 px, drawer + bottom panel from 768 px, phone below. */
export type Layout = "wide" | "tablet" | "phone";

const PHONE = "(max-width: 767px)";
const TABLET = "(max-width: 1279px)";

function current(): Layout {
  if (matchMedia(PHONE).matches) return "phone";
  return matchMedia(TABLET).matches ? "tablet" : "wide";
}

export function useLayout(): Layout {
  return useSyncExternalStore((cb) => {
    const queries = [matchMedia(PHONE), matchMedia(TABLET)];
    queries.forEach((q) => q.addEventListener("change", cb));
    return () => queries.forEach((q) => q.removeEventListener("change", cb));
  }, current);
}
