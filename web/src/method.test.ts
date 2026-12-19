import { describe, expect, it } from "vitest";
import { formatMetric } from "./format";

describe("formatMetric", () => {
  it("formats metrics with dash for null", () => {
    expect(formatMetric(null, "id")).toBe("—");
    expect(formatMetric(0.6234, "id")).toBe("0,623");
    expect(formatMetric(0.6234, "en")).toBe("0.623");
  });

  it("keeps a fixed three decimals so columns align", () => {
    expect(formatMetric(1, "en")).toBe("1.000");
  });
});
