import { serveR2, type R2BucketLike } from "../../src/r2serve";

export const onRequestGet = (ctx: {
  request: Request;
  env: { PUBLIC: R2BucketLike };
  params: { path?: string | string[] };
}): Promise<Response> => {
  const path = [ctx.params.path ?? []].flat().join("/");
  return serveR2(ctx.env.PUBLIC, `static/${path}`, ctx.request);
};
