import { describe, expect, it } from "vitest";
import { formatAge, formatWib, satelliteIsStale } from "./format";
import type { NowData } from "./types";

const NOW = new Date("2026-01-23T05:00:00Z");

function withSatellite(iso: string | null): NowData {
  return {
    generated_at: "2026-01-23T05:00:00Z",
    run_ts: "2026-01-23T05:00:00Z",
    method_version: "v0",
    sources: [],
    kpis: {
      kelurahan_flagged: 0,
      reports_6h: 0,
      rain_3h_max_mm: null,
      gauge_worst: null,
      satellite_last_acquired_at: iso,
    },
    kelurahan: {},
    alerts: [],
  };
}

describe("formatWib", () => {
  it("shows UTC times in WIB (UTC+7)", () => {
    expect(formatWib("2026-01-23T05:00:00Z", "id")).toContain("12.00 WIB");
    expect(formatWib("2026-01-23T05:00:00Z", "id")).toContain("23 Jan");
  });
});

describe("formatAge", () => {
  it("says no data for null", () => {
    expect(formatAge(null, NOW, "id")).toBe("tidak ada data");
    expect(formatAge(null, NOW, "en")).toBe("no data");
  });
  it("counts hours", () => {
    expect(formatAge("2026-01-23T02:00:00Z", NOW, "en")).toBe("3 h ago");
    expect(formatAge("2026-01-23T02:00:00Z", NOW, "id")).toBe("3 jam lalu");
  });
  it("uses minutes under an hour and days past two", () => {
    expect(formatAge("2026-01-23T04:40:00Z", NOW, "en")).toBe("20 min ago");
    expect(formatAge("2026-01-20T05:00:00Z", NOW, "id")).toBe("3 hari lalu");
  });
});

describe("satelliteIsStale", () => {
  it("is stale without an image or after 24 h", () => {
    expect(satelliteIsStale(withSatellite(null))).toBe(true);
    expect(satelliteIsStale(withSatellite("2026-01-22T04:00:00Z"))).toBe(true);
    expect(satelliteIsStale(withSatellite("2026-01-22T23:00:00Z"))).toBe(false);
  });
});
