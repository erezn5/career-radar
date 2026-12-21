import { NextResponse, type NextRequest } from "next/server";
import { accountSession } from "./lib/contracts";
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
  if (!matchesPreviewHost(request, config.browser)) return error(404);
  if (request.nextUrl.pathname === `/${locale}/sign-in`)
    return NextResponse.next();

  const cookie = previewCookie(
    "session",
    request.cookies.get("__Host-careerradar_session")?.value,
  );
  if (cookie) {
    try {
      const response = await fetch(`${config.upstream}/api/v1/auth/session`, {
        headers: { ...previewServiceHeaders(config), Cookie: cookie },
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(2000),
      });
      if (!response.ok) return error(503);
      const account = accountSession.parse(await response.json());
      if (account.enabled && account.user?.role === "candidate") {
        return NextResponse.next({ headers: previewCacheHeaders });
      }
    } catch {
      return error(503);
    }
  }
  if (request.method !== "GET" && request.method !== "HEAD") return error(401);
  const signIn = new URL(`/${locale}/sign-in`, config.browser);
  signIn.searchParams.set("destination", "jobs");
  const response = NextResponse.redirect(signIn);
  for (const [name, value] of Object.entries(previewCacheHeaders))
    response.headers.set(name, value);
  return response;
}

export const config = { matcher: ["/en/:path*", "/he/:path*"] };
