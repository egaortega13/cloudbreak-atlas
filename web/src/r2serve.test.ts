import { describe, expect, it } from "vitest";
import { serveR2, type R2BucketLike } from "./r2serve";

function fakeBucket(
  files: Record<string, { bytes: Uint8Array<ArrayBuffer>; cacheControl?: string }>,
): R2BucketLike {
  return {
    async get(key, opts) {
      const file = files[key];
      if (!file) return null;
      const m = /^bytes=(\d+)-(\d+)$/.exec(opts?.range?.get("range") ?? "");
      const range = m
        ? { offset: Number(m[1]), length: Number(m[2]) - Number(m[1]) + 1 }
        : undefined;
      const bytes = range
        ? file.bytes.slice(range.offset, range.offset + range.length)
        : file.bytes;
      return {
        size: file.bytes.length,
        httpEtag: '"e1"',
        range,
        body: new Blob([bytes]).stream(),
        writeHttpMetadata(h: Headers) {
          if (file.cacheControl) h.set("cache-control", file.cacheControl);
        },
      };
    },
  };
}

const bucket = fakeBucket({
  "data/now.json": { bytes: new TextEncoder().encode('{"ok":1}'), cacheControl: "max-age=300" },
  "static/k.pmtiles": { bytes: new Uint8Array([0, 1, 2, 3, 4, 5, 6, 7, 8, 9]) },
});

describe("serveR2", () => {
  it("serves a whole object with its own cache-control", async () => {
    const res = await serveR2(bucket, "data/now.json", new Request("https://x/data/now.json"));
    expect(res.status).toBe(200);
    expect(await res.text()).toBe('{"ok":1}');
    expect(res.headers.get("cache-control")).toBe("max-age=300");
    expect(res.headers.get("etag")).toBe('"e1"');
  });

  it("answers a byte range with 206 and content-range (pmtiles)", async () => {
    const req = new Request("https://x/static/k.pmtiles", { headers: { range: "bytes=2-5" } });
    const res = await serveR2(bucket, "static/k.pmtiles", req);
    expect(res.status).toBe(206);
    expect(res.headers.get("content-range")).toBe("bytes 2-5/10");
    expect([...new Uint8Array(await res.arrayBuffer())]).toEqual([2, 3, 4, 5]);
  });

  it("falls back to a default cache-control when the object has none", async () => {
    const res = await serveR2(
      bucket,
      "static/k.pmtiles",
      new Request("https://x/static/k.pmtiles"),
    );
    expect(res.headers.get("cache-control")).toBe("public, max-age=3600");
  });

  it("returns 404 for a missing object", async () => {
    const res = await serveR2(bucket, "data/nope.json", new Request("https://x/data/nope.json"));
    expect(res.status).toBe(404);
  });
});
