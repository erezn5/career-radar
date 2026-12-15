import { z } from "zod";
import {
  matchingPreviewEnabled,
  workspaceRequest,
} from "../../../lib/workspace";

const headers = {
  "Cache-Control": "no-store, private",
  "Referrer-Policy": "no-referrer",
  "X-Content-Type-Options": "nosniff",
};

export async function GET(request: Request) {
  if (!matchingPreviewEnabled())
    return new Response(null, { status: 404, headers });
  const posting = z
    .uuid()
    .safeParse(new URL(request.url).searchParams.get("posting"));
  if (!posting.success) return new Response(null, { status: 422, headers });
  try {
    const response = await workspaceRequest(`matches/${posting.data}`, {
      signal: request.signal,
    });
    if (!response.ok)
      return new Response(null, { status: response.status, headers });
    return new Response(response.body, {
      headers: { ...headers, "Content-Type": "application/json" },
    });
  } catch {
    return new Response(null, { status: 503, headers });
  }
}
