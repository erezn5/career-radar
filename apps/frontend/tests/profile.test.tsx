import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { CareerProfileForm } from "../app/components/career-profile-form";
import { cvDraft, profileData, profileView } from "../lib/contracts";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const facts = {
  roles: [],
  skills: [],
  leadership: [],
  education: [],
  certifications: [],
  languages: [],
  achievements: [],
};

const initial = profileView.parse({
  revision: null,
  profile: { ...facts, labels: { categories: [], seniority: null } },
  max_upload_bytes: 2_097_152,
});

it("preserves separate factual and suggested attributes in the typed draft", () => {
  expect(
    cvDraft.parse({
      facts,
      suggested: { categories: ["software"], seniority: "senior" },
      incomplete: true,
    }).facts,
  ).toEqual(facts);
  expect(
    profileData.safeParse({
      ...initial.profile,
      roles: [
        { title: "Developer", employer: null, start: "2024-99", end: null },
      ],
    }).success,
  ).toBe(false);
});

it("keeps CV upload optional and exposes editable Hebrew role controls", () => {
  render(<CareerProfileForm locale="he" initial={initial} />);
  fireEvent.click(screen.getByRole("button", { name: "הוספת תפקיד" }));
  expect(screen.getByLabelText("שם התפקיד").getAttribute("dir")).toBe("auto");
  expect(screen.getByRole("button", { name: "שמירת פרופיל" })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "הסרת תפקיד" }));
  expect(screen.queryByLabelText("שם התפקיד")).toBeNull();
});

it("shows a private save failure without discarding manually entered details", async () => {
  const request = vi
    .fn()
    .mockResolvedValue(new Response(null, { status: 503 }));
  vi.stubGlobal("fetch", request);
  render(<CareerProfileForm locale="en" initial={initial} />);
  fireEvent.change(screen.getByLabelText("Technical skills"), {
    target: { value: "Fixture technique" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save profile" }));
  expect((await screen.findByRole("alert")).textContent).toContain(
    "Try again.",
  );
  expect(
    (screen.getByLabelText("Technical skills") as HTMLTextAreaElement).value,
  ).toBe("Fixture technique");
  expect(request).toHaveBeenCalledWith(
    "/api/career-profile",
    expect.objectContaining({ method: "PUT", cache: "no-store" }),
  );
});
