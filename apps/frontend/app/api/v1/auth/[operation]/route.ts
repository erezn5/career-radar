import type { NextRequest } from "next/server";
import {
  matchesPreviewHost,
  privatePreviewConfig,
  previewCacheHeaders,
  previewCookie,
  previewServiceHeaders,
} from "../../../../../lib/private-preview";
import { backendFetch } from "../../../../../lib/request-diagnostics";

const googleAuthorization = "https://accounts.google.com/o/oauth2/v2/auth";

async function forward(
  request: NextRequest,
  { params }: { params: Promise<{ operation: string }> },
) {
  const config = privatePreviewConfig();
  const { operation } = await params;
  const method = request.method;
  const result = (status: number) =>
    new Response(null, { status, headers: previewCacheHeaders });
  if (
    !config ||
    !matchesPreviewHost(request, config.browser) ||
    !(
      (method === "POST" && ["sign-in", "sign-out"].includes(operation)) ||
      (method === "GET" && operation === "callback")
    )
  )
    return result(404);

  const origin = request.headers.get("origin");
  if (method === "POST" && origin !== config.browser) return result(403);
  const query = request.nextUrl.search;
  // These forms carry only query parameters, and the callback query is bounded.
  if (
    query.length > 8192 ||
    (request.headers.get("content-length") ?? "0") !== "0"
  )
    return result(413);

  const headers = new Headers(previewServiceHeaders(config));
  if (origin) headers.set("Origin", origin);
  const cookies = (["session", "signin"] as const)
    .map((name) =>
      previewCookie(
        name,
        request.cookies.get(`__Host-careerradar_${name}`)?.value,
      ),
    )
    .filter(Boolean);
  if (cookies.length) headers.set("Cookie", cookies.join("; "));
  try {
    const response = await backendFetch(
      `${config.upstream}/api/v1/auth/${operation}${query}`,
      {
        method,
        headers,
        cache: "no-store",
        redirect: "manual",
      },
      15_000,
    );
    const location = URL.parse(response.headers.get("location") ?? "");
    if (response.status !== 303 || !location) {
      return result(
        [401, 403, 422].includes(response.status) ? response.status : 503,
      );
    }
    const url = location.origin + location.pathname;
    if (
      location.username ||
      location.password ||
      !(
        location.origin === config.browser ||
        (operation === "sign-in" && url === googleAuthorization)
      )
    )
      return result(503);
    const reply = new Headers(previewCacheHeaders);
    reply.set("Location", location.href);
    for (const cookie of response.headers.getSetCookie()) {
      if (/^__Host-careerradar_(session|signin)=/.test(cookie))
        reply.append("Set-Cookie", cookie);
    }
    return new Response(null, { status: 303, headers: reply });
  } catch {
    return result(503);
  }
}

export { forward as GET, forward as POST };
