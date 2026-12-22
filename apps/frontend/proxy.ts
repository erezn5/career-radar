import { NextResponse, type NextRequest } from "next/server";
import { accountSession } from "./lib/contracts";
import { backendFetch } from "./lib/request-diagnostics";
import {
  matchesPreviewHost,
  privatePreviewConfig,
  privatePreviewEnabled,
  previewCacheHeaders,
  previewCookie,
  previewServiceHeaders,
} from "./lib/private-preview";

export async function proxy(request: NextRequest) {
  if (!privatePreviewEnabled()) return NextResponse.next();
  const config = privatePreviewConfig();
  const locale = request.nextUrl.pathname.startsWith("/he") ? "he" : "en";
  const error = (status: number) =>
    new NextResponse(null, { status, headers: previewCacheHeaders });
  if (!config) return error(503);
  const signIn = (status: "unavailable" | "expired") => {
    const destination = destinationFor(request.nextUrl.pathname, locale);
    const target = new URL(`/${locale}/sign-in`, config.browser);
    target.searchParams.set("destination", destination);
    if (status === "unavailable") target.searchParams.set("status", status);
    const response = NextResponse.redirect(target);
    for (const [name, value] of Object.entries(previewCacheHeaders))
      response.headers.set(name, value);
    return response;
  };
  if (!matchesPreviewHost(request, config.browser)) return error(404);
  if (request.nextUrl.pathname === `/${locale}/sign-in`)
    return NextResponse.next();

  const cookie = previewCookie(
    "session",
    request.cookies.get("__Host-careerradar_session")?.value,
  );
  if (cookie) {
    try {
      const response = await backendFetch(
        `${config.upstream}/api/v1/auth/session`,
        {
          headers: { ...previewServiceHeaders(config), Cookie: cookie },
          cache: "no-store",
          redirect: "error",
        },
        3500,
      );
      if (!response.ok)
        return request.method === "GET" || request.method === "HEAD"
          ? signIn("unavailable")
          : error(503);
      const account = accountSession.parse(await response.json());
      if (account.enabled && account.user?.role === "candidate") {
        return NextResponse.next({ headers: previewCacheHeaders });
      }
      if (request.method === "GET" || request.method === "HEAD")
        return signIn("expired");
      return error(401);
    } catch {
      return request.method === "GET" || request.method === "HEAD"
        ? signIn("unavailable")
        : error(503);
    }
  }
  if (request.method !== "GET" && request.method !== "HEAD") return error(401);
  return signIn("expired");
}

function destinationFor(pathname: string, locale: string) {
  const path = pathname.slice(`/${locale}/`.length).split("/")[0];
  const allowed = new Set([
    "jobs",
    "pipeline",
    "saved",
    "applications",
    "preferences",
    "career-profile",
    "recommended",
    "admin",
    "profile",
  ]);
  return allowed.has(path) ? path : "profile";
}

export const config = { matcher: ["/en/:path*", "/he/:path*"] };
