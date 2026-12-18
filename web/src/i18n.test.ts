import { describe, expect, it } from "vitest";
import en from "./i18n/en.json";
import id from "./i18n/id.json";
import { t } from "./i18n";

describe("i18n", () => {
  it("has the same keys in both languages", () => {
    expect(Object.keys(en).sort()).toEqual(Object.keys(id).sort());
  });
  it("defaults to Bahasa Indonesia and interpolates", () => {
    expect(t("id", "disclaimer")).toContain("Bukan peringatan resmi");
    expect(t("en", "age.hours", { n: 3 })).toBe("3 h ago");
  });
  it("returns the key when missing", () => {
    expect(t("en", "no.such.key")).toBe("no.such.key");
  });
});
