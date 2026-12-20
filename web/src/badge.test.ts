import { describe, expect, it } from "vitest";
import { badgeResponse, dataBadge } from "./badge";
import nowJson from "../tests/fixtures/data/now.json";
import type { R2BucketLike } from "./r2serve";
import type { NowData, SourceId } from "./types";

const AT = new Date("2026-01-23T05:25:00Z");
const ago = (min: number) => new Date(AT.getTime() - min * 60_000).toISOString();

function now(minAgo: number, stale: SourceId[] = []): NowData {
  const base = nowJson as unknown as NowData;
  return {
    ...base,
    generated_at: ago(minAgo),
    sources: base.sources.map((s) => ({ ...s, stale: stale.includes(s.id) })),
  };
}

/** Same shape as r2serve.test.ts's fake: just enough of an R2 bucket for get(). */
function fakeBucket(files: Record<string, string>): R2BucketLike {
  return {
    async get(key) {
      const text = files[key];
      if (text === undefined) return null;
      return {
        size: text.length,
        httpEtag: '"e1"',
        body: new Blob([text]).stream(),
        writeHttpMetadata() {},
      };
    },
  };
}

describe("dataBadge", () => {
  it("dataBadge all fresh is green", () => {
    const b = dataBadge(now(20), AT);
    expect(b).toEqual({
      schemaVersion: 1,
      label: "data",
      message: "5/5 fresh · 20 min",
      color: "brightgreen",
      cacheSeconds: 300,
    });
  });

  it("dataBadge stale gfm stays green", () => {
    const b = dataBadge(now(20, ["gfm"]), AT);
    expect([b.message, b.color]).toEqual(["4/5 fresh · 20 min", "brightgreen"]);
  });

  it("dataBadge stale rain is yellow", () => {
    const b = dataBadge(now(20, ["rain"]), AT);
    expect([b.message, b.color]).toEqual(["4/5 fresh · 20 min", "yellow"]);
  });

  it("dataBadge is red when the run is over 3 h old", () => {
    const b = dataBadge(now(240), AT);
    expect([b.message, b.color]).toEqual(["stalled · 4 h", "red"]);
  });

  it("dataBadge ages in days from 48 h", () => {
    expect(dataBadge(now(3 * 24 * 60), AT).message).toBe("stalled · 3 d");
  });

  it("dataBadge null is no data", () => {
    const b = dataBadge(null, AT);
    expect([b.message, b.color]).toEqual(["no data", "red"]);
  });
});

describe("badgeResponse", () => {
  it('badge function answers "no data" when now.json is missing', async () => {
    const res = await badgeResponse(fakeBucket({}), AT);
    expect(res.status).toBe(200);
    expect(res.headers.get("content-type")).toContain("application/json");
    expect((await res.json()).message).toBe("no data");
  });

  it("badge function answers no data when now.json has the wrong shape", async () => {
    const json = JSON.stringify({ generated_at: ago(20) });
    const res = await badgeResponse(fakeBucket({ "data/now.json": json }), AT);
    expect(res.status).toBe(200);
    expect(await res.json()).toMatchObject({ message: "no data", color: "red" });
  });

  it("badge function answers no data when now.json is not JSON", async () => {
    const res = await badgeResponse(fakeBucket({ "data/now.json": "<html>" }), AT);
    expect((await res.json()).message).toBe("no data");
  });

  it("badge function reads data/now.json", async () => {
    const res = await badgeResponse(fakeBucket({ "data/now.json": JSON.stringify(now(20)) }), AT);
    expect((await res.json()).color).toBe("brightgreen");
    expect(res.headers.get("cache-control")).toContain("max-age=300");
  });
});
