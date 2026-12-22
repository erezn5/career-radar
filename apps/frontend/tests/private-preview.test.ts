// @vitest-environment node
import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GET, POST } from "../app/api/v1/auth/[operation]/route";
import { GET as readiness } from "../app/api/preview/readiness/route";
import { proxy } from "../proxy";

const web = "https://preview.example.test";
const api = "https://upstream.example.test";
const credential = "s".repeat(43);
const session = "a".repeat(43);
const attempt = "b".repeat(43);
const operation = (name: string) => ({
  params: Promise.resolve({ operation: name }),
});

beforeEach(() => {
  vi.stubEnv("CAREERRADAR_PRIVATE_PREVIEW_ENABLED", "true");
  vi.stubEnv("CAREERRADAR_API_BASE_URL", api);
  vi.stubEnv("CAREERRADAR_PREVIEW_ORIGIN", web);
  vi.stubEnv("CAREERRADAR_PREVIEW_SERVICE_TOKEN", credential);
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("private preview frontend boundary", () => {
  it("redirects uninvited visitors and denies spoofed sessions before rendering", async () => {
    const mockedFetch = vi
      .fn()
      .mockResolvedValue(Response.json({ enabled: true, user: null }));
    vi.stubGlobal("fetch", mockedFetch);
    const anonymous = await proxy(new NextRequest(`${web}/he/jobs`));
    expect(anonymous.headers.get("location")).toBe(
      `${web}/he/sign-in?destination=jobs`,
    );
    expect(anonymous.headers.get("x-robots-tag")).toContain("noindex");
    expect(mockedFetch).not.toHaveBeenCalled();
    const forged = await proxy(
      new NextRequest(`${web}/en/pipeline`, {
        headers: { Cookie: `__Host-careerradar_session=${session}` },
      }),
    );
    expect(forged.headers.get("location")).toBe(
      `${web}/en/sign-in?destination=pipeline`,
    );
    expect(mockedFetch).toHaveBeenCalledOnce();
    expect(
      (await proxy(new NextRequest("https://alias.example.test/en/jobs")))
        .status,
    ).toBe(404);
  });

  it("keeps temporary backend failures separate from expired sessions", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(null, { status: 503 })),
    );
    const cookieRequest = () =>
      new NextRequest(`${web}/he/pipeline`, {
        headers: { Cookie: `__Host-careerradar_session=${session}` },
      });
    const unavailable = await proxy(cookieRequest());
    expect(unavailable.headers.get("location")).toBe(
      `${web}/he/sign-in?destination=pipeline&status=unavailable`,
    );

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(Response.json({ enabled: true, user: null })),
    );
    const expired = await proxy(cookieRequest());
    expect(expired.headers.get("location")).toBe(
      `${web}/he/sign-in?destination=pipeline`,
    );
  });

  it("recovers a valid session on the next request after backend readiness returns", async () => {
    const mockedFetch = vi
      .fn()
      .mockRejectedValueOnce(new DOMException("timeout", "TimeoutError"))
      .mockResolvedValueOnce(
        Response.json({
          enabled: true,
          user: {
            id: "123e4567-e89b-42d3-a456-426614174000",
            display_name: "Synthetic Candidate",
            role: "candidate",
          },
        }),
      );
    vi.stubGlobal("fetch", mockedFetch);
    const request = () =>
      new NextRequest(`${web}/en/jobs`, {
        headers: { Cookie: `__Host-careerradar_session=${session}` },
      });
    const temporarilyUnavailable = await proxy(request());
    expect(temporarilyUnavailable.headers.get("location")).toContain(
      "status=unavailable",
    );
    expect((await proxy(request())).status).toBe(200);
    expect(mockedFetch).toHaveBeenCalledTimes(2);
  });

  it("reports readiness without exposing backend details and bounds cold-start failures", async () => {
    const fetchMock = vi
      .fn()
      .mockRejectedValue(
        new DOMException("private request data", "TimeoutError"),
      );
    vi.stubGlobal("fetch", fetchMock);
    const response = await readiness(
      new NextRequest(`${web}/api/preview/readiness`),
    );
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ status: "starting" });
    expect(fetchMock).toHaveBeenCalledOnce();
    const [, options] = fetchMock.mock.calls[0];
    expect(options.signal).toBeInstanceOf(AbortSignal);
  });

  it("forwards only the allowed cookies and keeps response Set-Cookie headers separate", async () => {
    const headers = new Headers({ Location: `${web}/he/jobs` });
    headers.append(
      "Set-Cookie",
      "__Host-careerradar_signin=; Path=/; Secure; Max-Age=0",
    );
    headers.append(
      "Set-Cookie",
      `__Host-careerradar_session=${session}; Path=/; Secure; HttpOnly`,
    );
    headers.append("Set-Cookie", "unrelated=data");
    const mockedFetch = vi
      .fn()
      .mockResolvedValue(new Response(null, { status: 303, headers }));
    vi.stubGlobal("fetch", mockedFetch);
    const request = new NextRequest(
      `${web}/api/v1/auth/callback?state=fixture&code=fixture`,
      {
        headers: {
          Cookie: `__Host-careerradar_signin=${attempt}; unrelated=data`,
          "X-CareerRadar-Service": "forged",
        },
      },
    );
    const response = await GET(request, operation("callback"));
    expect(response.headers.getSetCookie()).toHaveLength(2);
    expect(response.headers.get("cache-control")).toBe("private, no-store");
    expect(response.headers.get("location")).toBe(`${web}/he/jobs`);
    const [destination, options] = mockedFetch.mock.calls[0];
    expect(destination).toBe(
      `${api}/api/v1/auth/callback?state=fixture&code=fixture`,
    );
    expect(options.redirect).toBe("manual");
    expect(options.headers.get("Cookie")).toBe(
      `__Host-careerradar_signin=${attempt}`,
    );
    expect(options.headers.get("X-CareerRadar-Service")).toBe(credential);
  });

  it("rejects cross-origin form posts and never follows unapproved upstream redirects", async () => {
    const mockedFetch = vi.fn().mockResolvedValue(
      new Response(null, {
        status: 303,
        headers: {
          Location: "https://accounts.google.com.example.test/o/oauth2/v2/auth",
        },
      }),
    );
    vi.stubGlobal("fetch", mockedFetch);
    const form = (origin: string) =>
      new NextRequest(`${web}/api/v1/auth/sign-in`, {
        method: "POST",
        headers: { Origin: origin },
      });
    expect((await POST(form(api), operation("sign-in"))).status).toBe(403);
    expect((await POST(form(web), operation("session"))).status).toBe(404);
    expect(mockedFetch).not.toHaveBeenCalled();
    expect((await POST(form(web), operation("sign-in"))).status).toBe(503);
    expect(mockedFetch).toHaveBeenCalledOnce();
  });
});
