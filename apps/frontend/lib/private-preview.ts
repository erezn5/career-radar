export function privatePreviewEnabled() {
  return process.env.CAREERRADAR_PRIVATE_PREVIEW_ENABLED === "true";
}

function httpsOrigin(value: string | undefined) {
  if (!value) return null;
  const url = URL.parse(value);
  return url?.protocol === "https:" && url.origin === value ? value : null;
}

export function privatePreviewConfig() {
  if (!privatePreviewEnabled()) return null;
  const browser = httpsOrigin(process.env.CAREERRADAR_PREVIEW_ORIGIN);
  const upstream = httpsOrigin(process.env.CAREERRADAR_API_BASE_URL);
  const token = process.env.CAREERRADAR_PREVIEW_SERVICE_TOKEN;
  return browser &&
    upstream &&
    browser !== upstream &&
    token &&
    /^[A-Za-z0-9_-]{43,128}$/.test(token)
    ? { browser, upstream, token }
    : null;
}

export const previewCacheHeaders = {
  "Cache-Control": "private, no-store",
  "Referrer-Policy": "no-referrer",
  "X-Robots-Tag": "noindex, nofollow, noarchive",
};

export function matchesPreviewHost(request: Request, browser: string) {
  return (
    (request.headers.get("host") ?? new URL(request.url).host) ===
    new URL(browser).host
  );
}

export function previewServiceHeaders(
  config: NonNullable<ReturnType<typeof privatePreviewConfig>>,
) {
  return {
    "X-CareerRadar-Service": config.token,
    "X-CareerRadar-Origin": config.browser,
  };
}

export function previewCookie(name: "session" | "signin", value?: string) {
  return value && /^[A-Za-z0-9_-]{43}$/.test(value)
    ? `__Host-careerradar_${name}=${value}`
    : null;
}
