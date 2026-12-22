// @vitest-environment node
import { afterEach, describe, expect, it, vi } from "vitest";
import { backendFetch } from "../lib/request-diagnostics";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("sanitized backend request diagnostics", () => {
  it("records only a path and bounded request metadata for failed responses", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(null, { status: 503 })),
    );
    const response = await backendFetch(
      "https://backend.example.test/api/v1/jobs?email=private@example.test&code=oauth-secret",
      { method: "GET" },
      1000,
    );
    expect(response.status).toBe(503);
    const record = JSON.parse(warn.mock.calls[0][0] as string);
    expect(record).toMatchObject({
      event: "backend_request_failed",
      request_path: "/api/v1/jobs",
      http_status: 503,
      exception_category: "http_error",
    });
    expect(record.correlation_id).toMatch(/^[0-9a-f-]{36}$/);
    expect(record.timestamp).toBeTruthy();
    expect(record.duration_ms).toBeGreaterThanOrEqual(0);
    expect(JSON.stringify(record)).not.toContain("private@example.test");
    expect(JSON.stringify(record)).not.toContain("oauth-secret");
  });

  it("records timeout categories without exception messages or request data", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockRejectedValue(new DOMException("cookie=secret", "TimeoutError")),
    );
    await expect(
      backendFetch("https://backend.example.test/api/v1/auth/session", {}, 10),
    ).rejects.toThrow();
    const record = JSON.parse(warn.mock.calls[0][0] as string);
    expect(record.exception_category).toBe("timeout");
    expect(record.http_status).toBe(0);
    expect(JSON.stringify(record)).not.toContain("cookie=secret");
  });

  it("does not retry a failed state-changing request", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    const fetchMock = vi
      .fn()
      .mockRejectedValue(new TypeError("request body contains private data"));
    vi.stubGlobal("fetch", fetchMock);
    await expect(
      backendFetch(
        "https://backend.example.test/api/v1/workspace/applications",
        { method: "POST", body: "private data" },
        1000,
      ),
    ).rejects.toThrow();
    expect(fetchMock).toHaveBeenCalledOnce();
    const record = JSON.parse(warn.mock.calls[0][0] as string);
    expect(record.exception_category).toBe("network_error");
    expect(JSON.stringify(record)).not.toContain("private data");
  });
});
