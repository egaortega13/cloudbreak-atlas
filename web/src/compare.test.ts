import { describe, expect, it } from "vitest";
import { aoiCodes } from "./aoi";
import { kpiDelta } from "./compare";
import { kpisAt } from "./kpis";
import placesJson from "../tests/fixtures/data/places.json";
import timelineJson from "../tests/fixtures/data/timeline.json";
import type { Places, Timeline } from "./types";

const TL = timelineJson as unknown as Timeline;
const PLACES = placesJson as unknown as Places;
const ALL = aoiCodes(PLACES, { kind: "all" });
const at = (i: number) => kpisAt(TL, PLACES, i, ALL);

describe("kpiDelta", () => {
  it("delta B-A", () => {
    const d = kpiDelta(at(1), at(3));
    expect(d.flagged).toBe(1);
    expect(d.reports6h).toBe(2);
    expect(d.rain3hMax).toBeNull(); // hour 1 has no 3 complete hours yet
    expect(d.gaugeWorst).toBeNull(); // no gauge with a known siaga at hour 1
  });
  it("delta null when a side is null", () => {
    const d = kpiDelta(at(2), at(3));
    expect(d.flagged).toBeNull();
    expect(d.reports6h).toBeNull();
  });
  it("same moment gives zeros", () => {
    const d = kpiDelta(at(3), at(3));
    expect(d).toEqual({ flagged: 0, reports6h: 0, rain3hMax: null, gaugeWorst: 0, passAgeH: 0 });
  });
});
