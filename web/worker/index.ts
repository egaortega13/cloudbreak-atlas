// Cron entry only; the logic and its tests live in src/dispatch.ts.
import { dispatchHourly } from "../src/dispatch";

interface Env {
  GH_DISPATCH_TOKEN?: string;
}

export default {
  scheduled(_event: unknown, env: Env, ctx: { waitUntil(p: Promise<unknown>): void }) {
    ctx.waitUntil(dispatchHourly(env.GH_DISPATCH_TOKEN, fetch));
  },
};
