import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BackendRecovery } from "../app/components/backend-recovery";

const { refresh } = vi.hoisted(() => ({ refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  refresh.mockReset();
});

describe("private preview backend recovery", () => {
  it("refreshes once when readiness returns", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(Response.json({ status: "ready" })),
    );
    render(<BackendRecovery locale="en" href="/en/jobs" />);
    await waitFor(() => {
      expect(refresh).toHaveBeenCalledOnce();
      expect(screen.getByRole("status").textContent).toContain(
        "backend is responding",
      );
    });
  });

  it("stops automatic checks after a fixed attempt limit and leaves a manual retry", async () => {
    vi.useFakeTimers();
    const fetchMock = vi
      .fn()
      .mockResolvedValue(Response.json({ status: "starting" }));
    vi.stubGlobal("fetch", fetchMock);
    render(<BackendRecovery locale="he" href="/he/sign-in?destination=jobs" />);
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(55_000);
    });
    expect(fetchMock).toHaveBeenCalledTimes(12);
    expect(screen.getByRole("alert").textContent).toContain(
      "השרת עדיין אינו זמין",
    );
    expect(screen.getByRole("button", { name: "בדיקה חוזרת" })).toBeTruthy();
    expect(
      screen.getByRole("link", { name: "ניסיון חוזר" }).getAttribute("href"),
    ).toBe("/he/sign-in?destination=jobs");
  });
});
