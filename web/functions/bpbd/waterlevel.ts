// Relay for the hourly job: bpbd.jakarta.go.id resets connections from GitHub's runners.
// Fixed upstream URL (not an open proxy), edge-cached for 5 minutes.
const UPSTREAM = "https://bpbd.jakarta.go.id/waterlevel";

export const onRequestGet = async (): Promise<Response> => {
  const upstream = await fetch(UPSTREAM, {
    headers: { "user-agent": "CloudbreakAtlas/1.0 (flood monitor; credit BPBD DKI Jakarta)" },
    cf: { cacheTtl: 300, cacheEverything: true },
  } as RequestInit);
  return new Response(upstream.body, {
    status: upstream.status,
    headers: {
      "content-type": upstream.headers.get("content-type") ?? "text/html",
      "cache-control": "max-age=300",
    },
  });
};
