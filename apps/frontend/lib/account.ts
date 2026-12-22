import { cookies } from "next/headers";
import { cache } from "react";
import { accountSession } from "./contracts";
import { backendFetch } from "./request-diagnostics";
import {
  privatePreviewConfig,
  privatePreviewEnabled,
  previewCookie,
  previewServiceHeaders,
} from "./private-preview";

export function localApiOrigin() {
  const base = URL.parse(
    process.env.CAREERRADAR_API_BASE_URL ?? "http://127.0.0.1:8000",
  );
  if (
    process.env.CAREERRADAR_DATA_MODE !== "backend" ||
    !base ||
    !["http:", "https:"].includes(base.protocol) ||
    !["localhost", "127.0.0.1", "[::1]"].includes(base.hostname) ||
    base.username ||
    base.password
  )
    return null;
  return base.origin;
}

export function apiOrigin() {
  return privatePreviewEnabled()
    ? (privatePreviewConfig()?.upstream ?? null)
    : localApiOrigin();
}

export async function apiHeaders(
  origin: string,
  includeSession = true,
): Promise<HeadersInit> {
  const preview = privatePreviewConfig();
  const name = origin.startsWith("https:")
    ? "__Host-careerradar_session"
    : "careerradar_session";
  const value = includeSession ? (await cookies()).get(name)?.value : undefined;
  if (preview && origin === preview.upstream) {
    const cookie = previewCookie("session", value);
    return {
      ...previewServiceHeaders(preview),
      ...(cookie ? { Cookie: cookie } : {}),
    };
  }
  return value && /^[A-Za-z0-9_-]{43}$/.test(value)
    ? { Cookie: `${name}=${value}` }
    : {};
}

export const loadAccount = cache(async () => {
  const upstream = apiOrigin();
  if (!upstream)
    return {
      origin: null,
      enabled: false,
      user: null,
      failed: privatePreviewEnabled(),
    };
  const origin = privatePreviewConfig()?.browser ?? upstream;
  try {
    const response = await backendFetch(
      `${upstream}/api/v1/auth/session`,
      {
        headers: await apiHeaders(upstream),
        cache: "no-store",
        redirect: "error",
      },
      3500,
    );
    if (!response.ok)
      return { origin, enabled: false, user: null, failed: true };
    return {
      origin,
      ...accountSession.parse(await response.json()),
      failed: false,
    };
  } catch {
    return { origin, enabled: false, user: null, failed: true };
  }
});
