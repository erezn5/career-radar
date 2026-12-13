import { cookies } from "next/headers";
import { cache } from "react";
import { accountSession } from "./contracts";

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

export async function sessionHeaders(origin: string): Promise<HeadersInit> {
  const name = origin.startsWith("https:")
    ? "__Host-careerradar_session"
    : "careerradar_session";
  const value = (await cookies()).get(name)?.value;
  return value && /^[A-Za-z0-9_-]{43}$/.test(value)
    ? { Cookie: `${name}=${value}` }
    : {};
}

export const loadAccount = cache(async () => {
  const origin = localApiOrigin();
  if (!origin)
    return { origin: null, enabled: false, user: null, failed: false };
  try {
    const response = await fetch(`${origin}/api/v1/auth/session`, {
      headers: await sessionHeaders(origin),
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(2000),
    });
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
