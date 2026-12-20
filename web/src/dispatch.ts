/** Hourly trigger (PRD §8, ADR 0007): a Cloudflare Worker cron calls GitHub's
 * workflow_dispatch for hourly.yml, because GitHub's own schedule never fired in this repo.
 * Throws on any failure so the Worker run is marked failed in Cloudflare's logs. */
const URL =
  "https://api.github.com/repos/egaortega13/cloudbreak-atlas/actions/workflows/hourly.yml/dispatches";

export async function dispatchHourly(
  token: string | undefined,
  fetcher: typeof fetch,
): Promise<void> {
  if (!token) throw new Error("GH_DISPATCH_TOKEN is not set");
  const res = await fetcher(URL, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "cloudbreak-atlas-cron",
    },
    body: JSON.stringify({ ref: "main" }),
  });
  if (res.status !== 204) throw new Error(`workflow_dispatch failed: HTTP ${res.status}`);
}
