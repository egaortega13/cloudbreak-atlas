import { describe, expect, it } from "vitest";
import { aoiCodes, aoiDimFilter, cellOf, pointInRing } from "./aoi";
import { kpisAt } from "./kpis";
import { affectedSeries, gaugeSeries, rain3hMaxFor, rainSeries } from "./series";
import { alertsAt, gaugesFc, hourTime, reportsFc, statusAt } from "./timeline";
import placesJson from "../tests/fixtures/data/places.json";
import timelineJson from "../tests/fixtures/data/timeline.json";
import type { Places, Timeline } from "./types";

const TL = timelineJson as unknown as Timeline;
const PLACES = placesJson as unknown as Places;
const ALL = aoiCodes(PLACES, { kind: "all" });

describe("timeline", () => {
  it("hourTime counts hours from start", () => {
    expect(hourTime(TL, 3).toISOString()).toBe("2026-01-23T05:00:00.000Z");
  });
  it("statusAt returns null for a missing hour", () => {
    expect(statusAt(TL, 2)).toBeNull();
    expect(statusAt(TL, 3)?.["31.74.01.1001"]).toEqual([3, 1]);
  });
  it("reportsFc keeps only the last 6 h", () => {
    expect(reportsFc(TL, 0).features).toHaveLength(1); // 22:30 is within 6 h of 02:00
    expect(reportsFc(TL, 3).features.map((f) => f.properties?.["id"])).toEqual(["400300"]);
  });
  it("gaugesFc takes the latest reading at or before the hour", () => {
    const at1 = gaugesFc(TL, 1).features.find((f) => f.properties?.["id"] === "manggarai-bkb");
    expect(at1?.properties).toMatchObject({ level_cm: null, siaga: null, severity: 0 });
    const kat = gaugesFc(TL, 1).features.find((f) => f.properties?.["id"] === "katulampa");
    expect(kat).toBeUndefined(); // its only reading is later
  });
  it("alertsAt gauge breach has severity 4 - siaga", () => {
    const g = alertsAt(TL, 3).find((a) => a.id === "gauge:manggarai-bkb");
    expect(g).toMatchObject({ kind: "gauge", severity: 2, params: { siaga: 2, level_cm: 905 } });
    expect(alertsAt(TL, 3).some((a) => a.id === "gauge:katulampa")).toBe(false); // siaga 4
  });
  it("alertsAt rates reports by the depth tiers", () => {
    const r = alertsAt(TL, 3).find((a) => a.id === "report:400300");
    expect(r).toMatchObject({ kind: "report", severity: 3, params: { depth_cm: 80 } });
  });
});

describe("aoi", () => {
  it("aoiDimFilter dims by code, since the tiles carry no kecamatan", () => {
    const f = aoiDimFilter({ kind: "kecamatan", kabkota: "K", name: "Tebet" }, ["3174010001"]);
    expect(f).toEqual(["!", ["in", ["get", "code"], ["literal", ["3174010001"]]]]);
    expect(JSON.stringify(f)).not.toContain("kecamatan");
  });

  it("cellOf matches stg_kelurahan", () => {
    expect(cellOf(106.8456, -6.2088)).toBe("106.85,-6.25");
    expect(cellOf(106.8166, -6.1757)).toBe("106.85,-6.15");
  });
  it("pointInRing", () => {
    const ring: [number, number][] = [
      [0, 0],
      [2, 0],
      [2, 2],
      [0, 2],
      [0, 0],
    ];
    expect(pointInRing([1, 1], ring)).toBe(true);
    expect(pointInRing([3, 1], ring)).toBe(false);
  });
  it("aoiCodes all returns every code", () => {
    expect(ALL).toHaveLength(4);
  });
  it("aoiCodes on an empty box returns []", () => {
    const sea: [number, number][] = [
      [106.5, -5.95],
      [106.6, -5.95],
      [106.6, -5.9],
      [106.5, -5.9],
      [106.5, -5.95],
    ];
    expect(aoiCodes(PLACES, { kind: "box", ring: sea })).toEqual([]);
  });
  it("aoiCodes kabkota and kecamatan filter by name", () => {
    expect(aoiCodes(PLACES, { kind: "kabkota", name: "Kota Adm. Jakarta Selatan" })).toEqual([
      "31.74.01.1001",
      "31.74.01.1002",
    ]);
    expect(
      aoiCodes(PLACES, { kind: "kecamatan", kabkota: "Kota Bekasi", name: "Bekasi Timur" }),
    ).toEqual(["32.75.01.1001"]);
  });
});

describe("kpis", () => {
  it("kpisAt counts status>=2 inside the aoi only", () => {
    expect(kpisAt(TL, PLACES, 3, ALL).flagged).toBe(2);
    expect(kpisAt(TL, PLACES, 3, ["31.74.01.1002", "31.71.01.1001"]).flagged).toBe(1);
    expect(kpisAt(TL, PLACES, 1, ALL).flagged).toBe(1);
    expect(kpisAt(TL, PLACES, 3, ALL).reports6h).toBe(3);
  });
  it("kpisAt with no codes is null except gauge and pass", () => {
    const k = kpisAt(TL, PLACES, 3, []);
    expect([k.flagged, k.reports6h, k.rain3hMax]).toEqual([null, null, null]);
    expect(k.gaugeWorst).toEqual({ name: "Manggarai BKB", siaga: 2, level_cm: 905 });
    expect(k.passAgeH).toBeCloseTo(6.45, 2);
  });
  it("kpisAt at a missing hour has no flagged count", () => {
    expect(kpisAt(TL, PLACES, 2, ALL).flagged).toBeNull();
  });
  it("rain3hMax sums the 3 hours per cell", () => {
    expect(kpisAt(TL, PLACES, 2, ["31.74.01.1001"]).rain3hMax).toBe(55);
  });
  it("rain3hMax falls back to the newest complete 3 h, as gold does (IMERG lags ~5 h)", () => {
    // Hour 3 has no rain yet; the newest complete window ends at hour 2 (cell 2: 5+20+30 mm).
    expect(kpisAt(TL, PLACES, 3, ALL).rain3hMax).toBe(55);
    expect(kpisAt(TL, PLACES, 1, ALL).rain3hMax).toBeNull(); // only 2 hours exist before hour 1
  });
  it("rain3hMax stays null when the newest complete window is older than 8 h", () => {
    const empty = TL.rain.cells.map(() => null);
    const mm10 = [...TL.rain.mm10.slice(0, 3), ...Array.from({ length: 9 }, () => empty)];
    const tl = { ...TL, hours: 12, rain: { ...TL.rain, mm10 } };
    expect(rain3hMaxFor(tl, PLACES, ALL, 10)).toBe(55); // window ends at hour 2, 8 h earlier
    expect(rain3hMaxFor(tl, PLACES, ALL, 11)).toBeNull(); // 9 h old: too old
  });
});

describe("series", () => {
  it("rainSeries keeps null", () => {
    expect(rainSeries(TL, PLACES, ["31.74.01.1001", "31.74.01.1002"])).toEqual([5, 20, 30, null]);
    expect(rainSeries(TL, PLACES, ALL)[2]).toBeNull(); // the Bekasi cell has no value
  });
  it("affectedSeries counts per hour, null for a missing hour", () => {
    expect(affectedSeries(TL, ALL)).toEqual({ indicated: [0, 1, null, 2], watch: [1, 1, null, 1] });
  });
  it("gaugeSeries keeps gaps", () => {
    const m = gaugeSeries(TL).find((g) => g.id === "manggarai-bkb");
    expect(m?.points[1]).toEqual([Date.parse("2026-01-23T03:00:00Z"), null, null]);
    expect(m?.points).toHaveLength(4);
  });
});
