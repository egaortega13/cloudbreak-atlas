import en from "./i18n/en.json";
import id from "./i18n/id.json";

export type Lang = "id" | "en";
type Dict = Record<string, string>;
const DICTS: Record<Lang, Dict> = { id, en };
const KEY = "lang";

/** Translate; falls back to Bahasa Indonesia, then to the key itself. */
export function t(lang: Lang, key: string, params: Record<string, string | number> = {}): string {
  const text = DICTS[lang][key] ?? DICTS.id[key] ?? key;
  return text.replace(/\{(\w+)\}/g, (m, name: string) =>
    name in params ? String(params[name]) : m,
  );
}

export function getLang(): Lang {
  return localStorage.getItem(KEY) === "en" ? "en" : "id";
}

export function setLang(lang: Lang): void {
  localStorage.setItem(KEY, lang);
}
