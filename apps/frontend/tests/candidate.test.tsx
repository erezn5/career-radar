import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { JobDetail, JobRow } from "../app/components/job-row";
import { Empty, Failure } from "../app/components/states";
import {
  accountSession,
  overview,
  posting,
  resultPage,
} from "../lib/contracts";
import { fixtureOverview, fixturePosting, fixtures } from "../lib/fixtures";
import { jobsLink, parseQuery, safeApplicationUrl } from "../lib/search";

const data = fixtureOverview();
const first = data.recent[0];
const detail = fixturePosting(first.posting_id)!;
afterEach(cleanup);

describe("candidate components", () => {
  it("keeps the selected posting link and canonical card identity", () => {
    const href = jobsLink("en", { q: "backend" }, first.posting_id);
    render(<JobRow job={first} selected locale="en" href={href} />);
    const link = screen.getByRole("link", { name: first.title });
    expect(link.getAttribute("href")).toBe(href);
    expect(link.getAttribute("aria-current")).toBe("true");
  });
  it("labels both timestamps separately and preserves the original link", () => {
    render(<JobDetail posting={detail} locale="en" />);
    expect(screen.getByText("First discovered")).toBeTruthy();
    expect(screen.getByText("Source publication")).toBeTruthy();
    expect(screen.getByRole("link").getAttribute("href")).toBe(
      detail.posting_url,
    );
  });
  it("does not render an invalid original link or interpret markup", () => {
    render(
      <JobDetail
        posting={{
          ...detail,
          description: "<b>text</b>",
          posting_url: "javascript:alert(1)",
        }}
        locale="en"
      />,
    );
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.getByText("<b>text</b>")).toBeTruthy();
  });
  it("localizes empty state", () => {
    render(<Empty locale="he" />);
    expect(
      screen.getByRole("heading", { name: "לא נמצאו משרות מתאימות" }),
    ).toBeTruthy();
  });
  it("shows a real retry link for a service error", () => {
    render(<Failure locale="en" href="/en/jobs?category=data" />);
    expect(screen.getByRole("alert").textContent).toContain(
      "Couldn’t load the jobs",
    );
    expect(
      screen.getByRole("link", { name: "Try again" }).getAttribute("href"),
    ).toBe("/en/jobs?category=data");
  });
});

describe("v1 contracts and query boundaries", () => {
  it("validates search, overview and detail payloads", () => {
    expect(resultPage.safeParse(fixtures({})).success).toBe(true);
    expect(overview.safeParse(data).success).toBe(true);
    expect(posting.safeParse(detail).success).toBe(true);
    expect(
      posting.safeParse({ ...detail, discovered_at: "invalid" }).success,
    ).toBe(false);
  });
  it("filters synthetic results by company and discovery date", () => {
    const page = fixtures({
      company: first.company_slug,
      discovered_from: first.canonical_discovered_at.slice(0, 10),
    });
    expect(page?.items.map(({ canonical_id }) => canonical_id)).toEqual([
      first.canonical_id,
    ]);
  });
  it("rejects a cursor issued for another query", () => {
    const cursor = fixtures({})?.next_cursor;
    expect(cursor).toBeTruthy();
    expect(fixtures({ cursor: cursor!, category: "data" })).toBeNull();
  });
  it("validates browser query input and HTTPS application links", () => {
    expect(
      parseQuery({
        category: "data",
        company: "bad/name",
        discovered_from: "2026-02-30",
      }),
    ).toEqual({ category: "data" });
    expect(safeApplicationUrl("https://user@example.com/jobs/1")).toBeNull();
    expect(safeApplicationUrl("https://example.com/jobs/1")).toBe(
      "https://example.com/jobs/1",
    );
  });
});

describe("account session contract", () => {
  it("accepts guest and candidate responses", () => {
    expect(
      accountSession.safeParse({ enabled: false, user: null }).success,
    ).toBe(true);
    expect(
      accountSession.safeParse({
        enabled: true,
        user: {
          id: "b7b6b4d5-5e21-433c-a866-fdcbe78de1ac",
          display_name: "דמו",
          role: "candidate",
        },
      }).success,
    ).toBe(true);
  });

  it("rejects unknown roles and excludes provider identifiers and tokens", () => {
    const user = {
      id: "b7b6b4d5-5e21-433c-a866-fdcbe78de1ac",
      display_name: null,
    };
    expect(
      accountSession.safeParse({
        enabled: true,
        user: { ...user, role: "owner" },
      }).success,
    ).toBe(false);
    const account = accountSession.parse({
      enabled: true,
      user: {
        ...user,
        role: "administrator",
        sub: "private",
        access_token: "private",
      },
    });
    expect(account.user).toEqual({ ...user, role: "administrator" });
  });
});
