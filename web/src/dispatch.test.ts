import { describe, expect, it } from "vitest";
import { dispatchHourly } from "./dispatch";
import worker from "../worker/index";

type Call = { url: string; init: RequestInit };

function fakeFetch(status: number) {
  const calls: Call[] = [];
  const fetcher = (async (url: string, init: RequestInit) => {
    calls.push({ url, init });
    return new Response(null, { status });
  }) as unknown as typeof fetch;
  return { calls, fetcher };
}

describe("dispatchHourly", () => {
  it("dispatchHourly posts to the hourly workflow", async () => {
    const { calls, fetcher } = fakeFetch(204);
    await dispatchHourly("t0k", fetcher);
    expect(calls).toHaveLength(1);
    const [{ url, init }] = calls as [Call];
    expect(url).toBe(
      "https://api.github.com/repos/egaortega13/cloudbreak-atlas/actions/workflows/hourly.yml/dispatches",
    );
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({ ref: "main" });
    const h = new Headers(init.headers);
    expect(h.get("authorization")).toBe("Bearer t0k");
    expect(h.get("accept")).toBe("application/vnd.github+json");
    expect(h.get("x-github-api-version")).toBe("2022-11-28");
    expect(h.get("user-agent")).toBe("cloudbreak-atlas-cron");
  });

  it("dispatchHourly throws on a non-204", async () => {
    const { fetcher } = fakeFetch(403);
    await expect(dispatchHourly("t0k", fetcher)).rejects.toThrow(/403/);
  });

  it("dispatchHourly throws without a token", async () => {
    const { calls, fetcher } = fakeFetch(204);
    await expect(dispatchHourly(undefined, fetcher)).rejects.toThrow(/GH_DISPATCH_TOKEN/);
    expect(calls).toHaveLength(0);
  });
});

it("the cron handler itself rejects when the dispatch fails, so Cloudflare marks the run failed", async () => {
  await expect(worker.scheduled({}, {})).rejects.toThrow();
});
