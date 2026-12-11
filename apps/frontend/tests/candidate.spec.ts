import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { companyList, overview, posting, resultPage } from "../lib/contracts";

const backend = "http://127.0.0.1:3102";
const api = `http://127.0.0.1:${process.env.CAREERRADAR_TEST_API_PORT ?? "8181"}/api/v1/intelligence`;

async function capture(page: Page, name: string) {
  const directory = process.env.CAREERRADAR_SCREENSHOTS_DIR;
  if (!directory) return;
  await mkdir(directory, { recursive: true });
  await page.screenshot({
    path: join(directory, `${test.info().project.name}-${name}.png`),
    animations: "disabled",
  });
}

async function expectNoOverflow(page: Page) {
  await expect
    .poll(() =>
      page.evaluate(() => ({
        viewport: document.documentElement.clientWidth,
        content: document.documentElement.scrollWidth,
      })),
    )
    .toEqual({
      viewport: page.viewportSize()!.width,
      content: page.viewportSize()!.width,
    });
}

async function accessible(page: Page) {
  const violations = (
    await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze()
  ).violations;
  expect(
    violations.map(({ id, nodes }) => ({
      id,
      targets: nodes.map(({ target }) => target),
    })),
  ).toEqual([]);
  await expectNoOverflow(page);
}

test("English dashboard, search results and browser health", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("requestfailed", (request) => {
    if (request.failure()?.errorText !== "net::ERR_ABORTED")
      errors.push(request.url());
  });
  page.on("response", (response) => {
    if (response.status() >= 400)
      errors.push(`${response.status()} ${response.url()}`);
  });
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "See what’s hiring." }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Recently discovered" }),
  ).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
  await accessible(page);
  await capture(page, "en-dashboard-light");
  await page.getByRole("link", { name: "Job explorer" }).click();
  await expect(
    page.getByRole("link", { name: "Senior Backend Engineer" }),
  ).toBeVisible();
  await accessible(page);
  await capture(page, "en-search-light");
  expect(errors).toEqual([]);
});

test("filters, cursor pagination and job detail navigation", async ({
  page,
  isMobile,
}) => {
  await page.goto("/en/jobs");
  await page.getByRole("link", { name: "Next page" }).click();
  await expect(page.getByRole("link", { name: "מהנדסת נתונים" })).toBeVisible();
  await page.getByRole("link", { name: "First page" }).click();
  await page.getByLabel("Category", { exact: true }).selectOption("data");
  await page.getByLabel("Company", { exact: true }).selectOption("carmel-labs");
  await page.getByLabel("Sort by").selectOption("newest");
  await page.getByRole("button", { name: "Apply filters" }).click();
  const dataJob = page.getByRole("link", {
    name: "Data Engineer",
    exact: true,
  });
  await expect(dataJob).toBeVisible();
  await dataJob.click();
  const detail = page.getByRole("complementary", { name: "Job details" });
  await expect(
    detail.getByRole("heading", { name: "Data Engineer" }),
  ).toBeVisible();
  await expect(detail.getByText("First discovered")).toBeVisible();
  await expect(detail.getByText("Source publication")).toBeVisible();
  await expect(
    detail.getByRole("link", { name: "Open original posting" }),
  ).toHaveAttribute("href", /^https:\/\/carmel-labs\.example\//);
  await accessible(page);
  await capture(page, "en-job-details");
  if (isMobile) {
    await detail.getByRole("link", { name: "Back to results" }).click();
    await expect(dataJob).toBeVisible();
  }
});

test("Hebrew RTL workspace and mixed-language content in dark mode", async ({
  page,
}) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/en/jobs?q=" + encodeURIComponent("מהנדסת נתונים"));
  await page.getByRole("link", { name: "עברית" }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "he");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(
    page.getByRole("heading", { name: "חיפוש משרות", level: 1 }),
  ).toBeVisible();
  await page.getByRole("link", { name: "מהנדסת נתונים" }).click();
  await expect(page.locator(".description[dir=auto]")).toContainText("Python");
  await accessible(page);
  await capture(page, "he-job-details-dark");
  await page
    .locator(".main-nav")
    .getByRole("link", { name: "חיפוש משרות" })
    .click();
  await expect(page.getByLabel("תחום עיסוק")).toBeVisible();
  await capture(page, "he-search-dark");
});

test("empty results and explicit backend failure", async ({ page }) => {
  await page.goto("/en/jobs?q=unanswerable-zzzz");
  await expect(
    page.getByRole("heading", { name: "No matching jobs" }),
  ).toBeVisible();
  await capture(page, "empty");
  await page.goto("http://127.0.0.1:3103/en/jobs?q=backend");
  await expect(
    page.getByRole("alert").filter({ hasText: "Couldn’t load the jobs" }),
  ).toContainText("Couldn’t load the jobs");
  await expect(page.getByRole("link", { name: "Try again" })).toBeVisible();
  await expect(page.getByText("Senior Backend Engineer")).toHaveCount(0);
  await capture(page, "backend-error");
});

test("synthetic operations shell has no internal controls", async ({
  page,
}) => {
  await page.goto("/en/admin");
  await expect(
    page.getByRole("heading", { name: "Operations workspace" }),
  ).toBeVisible();
  await expect(page.getByRole("table")).toBeVisible();
  await expect(page.getByRole("button")).toHaveCount(0);
  await accessible(page);
  await capture(page, "admin");
});

test("@stack PostgreSQL and FastAPI search, details and candidate contracts", async ({
  page,
  request,
}) => {
  const search = resultPage.parse(
    await (await request.get(`${api}/jobs?q=C%2B%2B`)).json(),
  );
  expect(search.items).toHaveLength(1);
  const original = search.items[0];
  const detail = posting.parse(
    await (await request.get(`${api}/jobs/${original.posting_id}`)).json(),
  );
  expect(detail.canonical_id).toBe(original.canonical_id);
  expect(detail.description).toContain("C++ storage engine");
  const counts = overview.parse(
    await (await request.get(`${api}/overview`)).json(),
  );
  expect(counts.open_jobs).toBe(7);
  expect(
    companyList
      .parse(await (await request.get(`${api}/companies`)).json())
      .map(({ slug }) => slug),
  ).toContain("fixture-cedar");
  await page.goto(`${backend}/en/jobs?q=C%2B%2B`);
  await expect(
    page.getByText("Local backend · synthetic data", { exact: true }),
  ).toBeVisible();
  const postingLink = page.getByRole("link", {
    name: "Senior Backend Software Engineer",
  });
  await expect(postingLink).toBeVisible();
  await expectNoOverflow(page);
  await postingLink.click();
  await expect(page).toHaveURL(
    (url) =>
      url.searchParams.get("job") === original.posting_id &&
      url.hash === "#details",
  );
  const detailPanel = page.getByRole("complementary", { name: "Job details" });
  await expect(
    detailPanel.getByRole("heading", { name: original.title }),
  ).toBeVisible();
  await expect(
    detailPanel.getByText("Build a C++ storage engine.", { exact: true }),
  ).toBeVisible();
  await expect(
    page
      .getByText("Build a C++ storage engine.", { exact: true })
      .filter({ visible: true }),
  ).toHaveCount(1);
  await expectNoOverflow(page);
  await capture(page, "backend-job-details");

  await page.goto(`${backend}/en/jobs`);
  const pager = page.getByRole("navigation", { name: "Results pages" });
  const next = pager.getByRole("link", { name: "Next page" });
  await expect(next).toBeVisible();
  await expectNoOverflow(page);
  const nextHref = await next.getAttribute("href");
  expect(nextHref).toContain("cursor=");
  await next.click();
  await expect(page).toHaveURL(new URL(nextHref!, backend).href);
  await expect(pager.getByRole("link", { name: "First page" })).toBeVisible();
  await expectNoOverflow(page);
});

test("@stack combined backend filters, locale and canonical pagination", async ({
  page,
  request,
}) => {
  const filters =
    "category=data&company=fixture-carmel&locality_id=4000&seniority=senior&sort=newest";
  const data = resultPage.parse(
    await (await request.get(`${api}/jobs?${filters}`)).json(),
  );
  expect(data.items).toHaveLength(1);
  const current = data.items[0].canonical_discovered_at.slice(0, 10);
  await page.goto(
    `${backend}/he/jobs?${filters}&discovered_from=${current}&discovered_through=${current}`,
  );
  await expect(
    page.getByRole("link", { name: "מהנדסת נתונים בכירה" }),
  ).toBeVisible();
  await expect(page.getByLabel("מיקום")).toHaveValue("4000");
  await accessible(page);
  const first = resultPage.parse(
    await (await request.get(`${api}/jobs?limit=6`)).json(),
  );
  const second = resultPage.parse(
    await (
      await request.get(`${api}/jobs`, {
        params: { limit: "6", cursor: first.next_cursor! },
      })
    ).json(),
  );
  expect(
    new Set(
      [...first.items, ...second.items].map(({ canonical_id }) => canonical_id),
    ).size,
  ).toBe(7);
});
