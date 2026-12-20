import { badgeResponse } from "../../src/badge";
import type { R2BucketLike } from "../../src/r2serve";

// GET /badge/data: shields.io endpoint JSON for the README's data-quality badge.
export const onRequestGet = (ctx: { env: { PUBLIC: R2BucketLike } }): Promise<Response> =>
  badgeResponse(ctx.env.PUBLIC, new Date());
