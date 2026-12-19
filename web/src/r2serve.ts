// Serves public bucket objects on the site's own origin (Pages Function), because
// Indonesian ISP filters block *.r2.dev (PRD §13). Range requests carry PMTiles.

export interface R2ObjectLike {
  size: number;
  httpEtag: string;
  range?: { offset?: number; length?: number; suffix?: number };
  body: ReadableStream;
  writeHttpMetadata(headers: Headers): void;
}

export interface R2BucketLike {
  get(key: string, options?: { range?: Headers }): Promise<R2ObjectLike | null>;
}

export async function serveR2(
  bucket: R2BucketLike,
  key: string,
  request: Request,
): Promise<Response> {
  const ranged = request.headers.has("range");
  const object = await bucket.get(key, ranged ? { range: request.headers } : undefined);
  if (!object) return new Response("Not found", { status: 404 });

  const headers = new Headers({ etag: object.httpEtag, "accept-ranges": "bytes" });
  object.writeHttpMetadata(headers);
  if (!headers.has("cache-control")) headers.set("cache-control", "public, max-age=3600");

  if (!ranged || !object.range) return new Response(object.body, { headers });
  const length = object.range.suffix ?? object.range.length ?? object.size;
  const offset =
    object.range.suffix !== undefined ? object.size - length : (object.range.offset ?? 0);
  headers.set("content-range", `bytes ${offset}-${offset + length - 1}/${object.size}`);
  return new Response(object.body, { status: 206, headers });
}
