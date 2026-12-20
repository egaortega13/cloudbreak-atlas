// Cron entry only; the logic and its tests live in src/dispatch.ts.
import { dispatchHourly } from "../src/dispatch";

interface Env {
  GH_DISPATCH_TOKEN?: string;
}

export default {
  // Awaited, not waitUntil: a failed dispatch rejects the handler, so the cron run shows as failed.
  async scheduled(_event: unknown, env: Env) {
    await dispatchHourly(env.GH_DISPATCH_TOKEN, fetch);
  },
};
