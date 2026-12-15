import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { JobMatchPreview } from "../app/components/job-match-preview";
import { matchPreview } from "../lib/contracts";

const posting = "2cdaa8fc-993e-4e21-97b9-1ed5920638bc";
const blocked = {
  version: "1+fixture",
  state: "mandatory_mismatch",
  score: null,
  posting_id: posting,
  canonical_id: "9c83c6b8-cc9d-4f8f-8939-7808980c2642",
  evaluated_on: "2026-12-01",
  evidence: [
    {
      kind: "availability",
      scope: "required",
      status: "mismatch",
      value: "onsite",
      references: ["posting.description.1", "profile.work_availability.onsite"],
    },
  ],
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("rejects a score on a mandatory mismatch", () => {
  expect(matchPreview.safeParse(blocked).success).toBe(true);
  expect(matchPreview.safeParse({ ...blocked, score: 100 }).success).toBe(
    false,
  );
});

it("loads only on demand and shows the mandatory mismatch without a score", async () => {
  const request = vi.fn().mockResolvedValue(Response.json(blocked));
  vi.stubGlobal("fetch", request);
  render(<JobMatchPreview postingId={posting} locale="en" />);
  expect(request).not.toHaveBeenCalled();
  fireEvent.click(
    screen.getByRole("button", { name: "Compare with my profile" }),
  );
  expect(
    await screen.findByText(
      "A mandatory requirement conflicts with your confirmed availability.",
    ),
  ).toBeTruthy();
  expect(screen.getByText("On-site")).toBeTruthy();
  expect(screen.queryByText(/\/100/)).toBeNull();
  expect(request).toHaveBeenCalledWith(
    `/api/job-match?posting=${posting}`,
    expect.objectContaining({ cache: "no-store" }),
  );
});
