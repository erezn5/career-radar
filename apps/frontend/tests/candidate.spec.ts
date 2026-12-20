import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Locator, type Page } from "@playwright/test";
import {
  accountSession,
  adminAnomalies,
  adminCompanies,
  adminHealth,
  adminOverview,
  adminQuality,
  adminRuns,
  adminSources,
  companyList,
  overview,
  posting,
  resultPage,
} from "../lib/contracts";

const backend = "http://127.0.0.1:3102";
const api = `http://127.0.0.1:${process.env.CAREERRADAR_TEST_API_PORT ?? "8181"}/api/v1/intelligence`;

const authApi = `http://127.0.0.1:${process.env.CAREERRADAR_TEST_API_PORT ?? "8181"}/api/v1/auth`;

async function chooseMockIdentity(page: Page, choice: string) {
  const port = process.env.CAREERRADAR_TEST_API_PORT ?? "8181";
  await expect(page).toHaveURL(
    (url) =>
      url.origin === `http://localhost:${port}` &&
      url.pathname === "/test-oidc/authorize",
  );
  await page.getByRole("link", { name: choice }).click();
}

async function goToDestination(page: Page, label: string, locale = "en") {
  const link = page
    .locator(".product-sidebar, .product-dock")
    .getByRole("link", { name: label, exact: true });
  if (await link.isVisible()) {
    await link.click();
    return;
  }
  await page
    .getByRole("button", {
      name: locale === "he" ? "פתיחת תפריט" : "Open navigation",
    })
    .click();
  await page
    .getByRole("dialog")
    .getByRole("link", { name: label, exact: true })
    .click();
}

async function dragCard(
  page: Page,
  card: Locator,
  target: Locator,
  touch = false,
) {
  await card.scrollIntoViewIfNeeded();
  const from = await card.locator(".pipeline-card-date").boundingBox();
  const to = await target.locator("header").boundingBox();
  if (!from || !to) throw new Error("Card and drop target must be visible");
  const x = from.x + Math.min(from.width / 2, 35);
  const y = from.y + from.height / 2;
  const endX = Math.min(
    page.viewportSize()!.width - 14,
    Math.max(14, to.x + to.width / 2),
  );
  const endY = to.y + to.height / 2;
  if (!touch) {
    await page.mouse.move(x, y);
    await page.mouse.down();
    await page.mouse.move(endX, endY, { steps: 13 });
    await expect(page.locator(".pipeline-drag-preview")).toBeVisible();
    await page.mouse.up();
    return;
  }
  const dispatchTouch = async (
    type: "start" | "move" | "end",
    px: number,
    py: number,
  ) =>
    page.evaluate(
      ({ type, x: pointX, y: pointY, postingId }) => {
        const state = window as typeof window & {
          __pipelineTouchTarget?: Element;
        };
        const target =
          type === "start"
            ? (document.querySelector(
                `[data-posting="${postingId}"] .pipeline-card-date`,
              ) ?? document.body)
            : (state.__pipelineTouchTarget ?? document.body);
        if (type === "start" && !target.closest(".pipeline-card")) {
          throw new Error("Touch drag must start on the card surface");
        }
        state.__pipelineTouchTarget = target;
        const touch = new Touch({
          identifier: 1,
          target,
          clientX: pointX,
          clientY: pointY,
          pageX: pointX + window.scrollX,
          pageY: pointY + window.scrollY,
          radiusX: 1,
          radiusY: 1,
          force: 1,
        });
        target.dispatchEvent(
          new TouchEvent(`touch${type}`, {
            bubbles: true,
            cancelable: true,
            touches: type === "end" ? [] : [touch],
            targetTouches: type === "end" ? [] : [touch],
            changedTouches: [touch],
          }),
        );
      },
      {
        type,
        x: px,
        y: py,
        postingId: await card.getAttribute("data-posting"),
      },
    );
  await dispatchTouch("start", x, y);
  await expect(card).toHaveAttribute("data-dragging", "true");
  await expect(page.locator(".pipeline-drag-preview")).toBeVisible();
  for (let step = 1; step <= 10; step += 1) {
    await dispatchTouch(
      "move",
      x + ((endX - x) * step) / 10,
      y + ((endY - y) * step) / 10,
    );
  }
  await dispatchTouch("end", endX, endY);
}

async function capture(page: Page, name: string) {
  const directory = process.env.CAREERRADAR_SCREENSHOTS_DIR;
  if (!directory) return;
  await mkdir(directory, { recursive: true });
  await page.locator(".spinner").waitFor({ state: "hidden", timeout: 10_000 });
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
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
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

async function expectPipelineEdgeScroll(
  page: Page,
  card: Locator,
  rtl = false,
) {
  const original = page.viewportSize()!;
  await page.setViewportSize({ width: 1060, height: original.height });
  const board = page.locator(".pipeline-board");
  await card.scrollIntoViewIfNeeded();
  const cardBox = await card.locator(".pipeline-card-date").boundingBox();
  const boardBox = await board.boundingBox();
  if (!cardBox || !boardBox)
    throw new Error("Expected a scrollable board and a visible card");
  const x = cardBox.x + cardBox.width / 2;
  const y = cardBox.y + cardBox.height / 2;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(
    rtl ? boardBox.x + 5 : boardBox.x + boardBox.width - 5,
    y,
    { steps: 14 },
  );
  await expect
    .poll(() => board.evaluate((el) => Math.abs(el.scrollLeft)))
    .toBeGreaterThan(30);
  await page.keyboard.press("Escape");
  await page.mouse.up();
  await expect(page.locator(".pipeline-drag-preview")).toBeHidden();
  await page.setViewportSize(original);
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
  await goToDestination(page, "Discover Jobs");
  await expect(
    page.getByRole("link", { name: "Senior Backend Engineer" }),
  ).toBeVisible();
  await accessible(page);
  await capture(page, "en-search-light");
  expect(errors).toEqual([]);
});

test("responsive layouts and keyboard entry work at phone, tablet and desktop widths", async ({
  page,
}) => {
  await page.goto("/en/jobs");
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("link", { name: "Skip to content" }),
  ).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/#content$/);

  for (const width of [390, 768, 1440]) {
    await page.setViewportSize({ width, height: width === 390 ? 844 : 900 });
    await page.goto("/en/jobs");
    await expect(
      page.getByRole("heading", { name: "Job explorer", level: 1 }),
    ).toBeVisible();
    await expect(
      page.getByRole("link", { name: "Senior Backend Engineer" }),
    ).toBeVisible();
    await accessible(page);
    await page.goto("/he/jobs");
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    await expect(
      page.getByRole("heading", { name: "חיפוש משרות", level: 1 }),
    ).toBeVisible();
    await accessible(page);
  }
});

test("filters, cursor pagination and job detail navigation", async ({
  page,
  isMobile,
}) => {
  await page.goto("/en/jobs");
  await page.getByRole("link", { name: "Next page" }).click();
  await expect(page.getByRole("link", { name: "מהנדסת נתונים" })).toBeVisible();
  await page.getByRole("link", { name: "First page" }).click();
  await page.locator(".explorer-filters summary").click();
  await page.getByLabel("Category", { exact: true }).selectOption("data");
  await page.getByLabel("Company", { exact: true }).selectOption("carmel-labs");
  await page.getByLabel("Sort by").selectOption("newest");
  await expect(page).toHaveURL(/sort=newest/);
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
  isMobile,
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
  await expect(
    page
      .getByRole("complementary", { name: "פרטי המשרה" })
      .locator(".description[dir=auto]"),
  ).toContainText("Python");
  await accessible(page);
  await capture(page, "he-job-details-dark");
  await goToDestination(page, "חיפוש משרות", "he");
  await expect(page).toHaveURL(/\/he\/jobs$/);
  await expect(page.locator(".explorer-filters summary")).toBeVisible();
  if (isMobile) {
    await expect(page.getByLabel("תחום עיסוק")).toBeHidden();
    await capture(page, "he-search-collapsed-dark");
    await page.locator(".explorer-filters summary").click();
  }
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
  await page.goto("http://127.0.0.1:3103/en/admin");
  await expect(page.locator("section[role=alert]")).toContainText(
    "Operations data unavailable",
  );
  await expect(page.locator(".metric-grid")).toHaveCount(0);
});

test("synthetic operations shell has no internal controls", async ({
  page,
}) => {
  await page.goto("/en/admin");
  await expect(
    page.getByRole("heading", { name: "Operations workspace" }),
  ).toBeVisible();
  await expect(page.locator("section[role=alert]")).toContainText(
    "Local admin data is unavailable",
  );
  await expect(page.getByRole("table")).toHaveCount(0);
  await expect(
    page.locator(".admin-workspace #content").getByRole("button"),
  ).toHaveCount(0);
  await accessible(page);
  await capture(page, "admin");
});

test("@stack local admin reports only persisted synthetic operations", async ({
  page,
}) => {
  const request = page.request;
  const adminApi = `http://127.0.0.1:${process.env.CAREERRADAR_TEST_API_PORT ?? "8181"}/api/v1/admin`;
  expect((await request.get(`${adminApi}/overview`)).status()).toBe(401);
  await page.goto(`${backend}/en/sign-in?destination=admin`);
  await page.getByRole("button", { name: "Continue with Google" }).click();
  await chooseMockIdentity(page, "Fixture administrator");
  await expect(
    page.getByRole("heading", { name: "Data quality" }),
  ).toBeVisible();
  await goToDestination(page, "Data quality");
  await expect(page).toHaveURL(/#quality$/);
  await expect(page.locator(".operations-kpi")).toHaveCount(4);
  await expect(page.locator(".admin-sections")).toHaveCount(0);
  const overviewData = adminOverview.parse(
    await (await request.get(`${adminApi}/overview`)).json(),
  );
  const companyPage = adminCompanies.parse(
    await (await request.get(`${adminApi}/companies?limit=1&offset=0`)).json(),
  );
  const companyPageTwo = adminCompanies.parse(
    await (await request.get(`${adminApi}/companies?limit=1&offset=1`)).json(),
  );
  expect(companyPage.items).toHaveLength(1);
  expect(companyPageTwo.items).toHaveLength(1);
  expect(companyPage.items[0].id).not.toBe(companyPageTwo.items[0].id);
  const sources = adminSources.parse(
    await (await request.get(`${adminApi}/sources`)).json(),
  );
  const leverSources = adminSources.parse(
    await (await request.get(`${adminApi}/sources?provider=lever`)).json(),
  );
  const runs = adminRuns.parse(
    await (await request.get(`${adminApi}/collection-runs`)).json(),
  );
  const quality = adminQuality.parse(
    await (await request.get(`${adminApi}/data-quality`)).json(),
  );
  const anomalies = adminAnomalies.parse(
    await (await request.get(`${adminApi}/anomalies`)).json(),
  );
  const health = adminHealth.parse(
    await (await request.get(`${adminApi}/health`)).json(),
  );
  expect(overviewData.registered_companies).toBeGreaterThan(0);
  expect(overviewData.window_discoveries).toBeGreaterThan(0);
  expect(companyPage.items[0].authorization_status).toBe("reference_recorded");
  expect(sources.items.every(({ synthetic }) => synthetic)).toBe(true);
  expect(leverSources.items.length).toBeGreaterThan(0);
  expect(leverSources.items.every(({ provider }) => provider === "lever")).toBe(
    true,
  );
  expect(
    runs.items.every(({ diagnostics }) =>
      diagnostics.every((item) => /^[a-z_]+$/.test(item)),
    ),
  ).toBe(true);
  expect(quality.search_evaluation).toBe("not_recorded");
  expect(anomalies.items.length).toBeGreaterThanOrEqual(0);
  expect(health.database).toBe("ready");

  await page.goto(`${backend}/en/admin`);
  await expect(
    page.getByRole("heading", { name: "Operations workspace" }),
  ).toBeVisible();
  const companyRegion = page.getByRole("region", { name: "Company registry" });
  await expect(
    companyRegion.getByText("fixture-cedar", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "System readiness" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Recent source issues" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Data quality" }),
  ).toBeVisible();
  await accessible(page);
  await capture(page, "admin-en-desktop");
  await page.locator("#company-filter").fill("fixture-cedar");
  await page.locator("#companies form button").click();
  await expect(
    companyRegion.getByText("fixture-cedar", { exact: true }),
  ).toBeVisible();
  await page.locator("#source-provider-filter").selectOption("lever");
  await page.locator("#sources form button").click();
  const sourceRegion = page.getByRole("region", { name: "ATS sources" });
  const filteredSourceRow = sourceRegion.getByRole("row").nth(1);
  await expect(filteredSourceRow).toContainText("lever");
  await expect(filteredSourceRow).not.toContainText("greenhouse");
  await page.locator("#run-status-filter").selectOption("failed");
  await page.locator("#runs form button").click();
  await expect(page.locator("#run-status-filter")).toHaveValue("failed");
  await page.goto(`${backend}/he/admin`);
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(
    page.getByRole("heading", { name: "סביבת תפעול", level: 1 }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "איכות נתונים" }),
  ).toBeVisible();
  await accessible(page);
  await capture(page, "admin-he-mobile");
});

test("@stack guests browse and candidates sign in, view their account and sign out", async ({
  page,
}) => {
  await page.goto(`${backend}/en/jobs`);
  await expect(
    page.getByRole("heading", { name: "Job explorer", exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await accessible(page);
  await capture(page, "sign-in-en");
  await page.getByRole("button", { name: "Continue with Google" }).click();
  await chooseMockIdentity(page, "Fixture candidate");
  await expect(page.getByRole("heading", { name: "Account" })).toBeVisible();
  await expect(
    page.locator("#content").getByText("Demo Candidate", { exact: true }),
  ).toBeVisible();
  const account = accountSession.parse(
    await (await page.request.get(`${authApi}/session`)).json(),
  );
  expect(account.user?.role).toBe("candidate");
  await page.getByRole("link", { name: "עברית" }).click();
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(page.getByRole("heading", { name: "חשבון" })).toBeVisible();
  await accessible(page);
  await capture(page, "account-he");
  await page.goto(`${backend}/he/admin`);
  await expect(page.locator("section[role=alert]")).toContainText(
    "נדרשת הרשאת מנהל מערכת",
  );
  await page.locator(".product-account summary").click();
  await page.getByRole("link", { name: "חשבון" }).click();
  await page.getByRole("button", { name: "יציאה" }).click();
  await expect(
    page.getByRole("link", { name: "כניסה", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "כניסה למעקב אחר משרות", exact: true }),
  ).toHaveAttribute("href", "/he/sign-in?destination=pipeline");
  expect(await (await page.request.get(`${authApi}/session`)).json()).toEqual({
    enabled: true,
    user: null,
  });
});

test("@stack Hebrew sign-in failure preserves guest access and safe navigation", async ({
  page,
}) => {
  await page.goto(`${backend}/he/admin`);
  const access = page.locator("section[role=alert]");
  await expect(access).toContainText("יש להיכנס כדי לצפות בסביבת התפעול");
  await access.getByRole("link", { name: "כניסה" }).click();
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await accessible(page);
  await capture(page, "sign-in-he");
  await page.getByRole("button", { name: "המשך עם Google" }).click();
  await chooseMockIdentity(page, "Deny sign-in");
  await expect(page.locator("p[role=alert]")).toContainText(
    "לא ניתן להשלים את הכניסה",
  );
  await page.getByRole("link", { name: "חיפוש משרות כאורח" }).click();
  await expect(page).toHaveURL(`${backend}/he/jobs`);
});

test("@stack PostgreSQL and FastAPI search, details and candidate contracts", async ({
  page,
  request,
  isMobile,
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
  if (isMobile) {
    await page.getByRole("button", { name: "Open navigation" }).click();
    await expect(
      page
        .getByRole("dialog")
        .getByText("Local backend · synthetic data", { exact: true }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Close navigation" }).click();
  } else {
    await expect(
      page
        .locator(".product-sidebar .product-environment")
        .getByText("Local backend · synthetic data", { exact: true }),
    ).toBeVisible();
  }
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

test("@stack personal workspace saves, tracks and remembers candidate choices", async ({
  page,
}, info) => {
  await page.goto(`${backend}/en/jobs?q=backend`);
  const row = page.locator(".job-row").first();
  const title = await row.getByRole("heading").innerText();
  await row.getByRole("link", { name: "Save job" }).click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await page.getByRole("button", { name: "Continue with Google" }).click();
  await chooseMockIdentity(page, `Fixture workspace ${info.project.name}`);
  const detail = page.getByRole("complementary", { name: "Job details" });
  await expect(detail.getByRole("heading", { name: title })).toBeVisible();
  await detail.getByRole("button", { name: "Save job", exact: true }).click();
  await expect(
    detail.getByRole("button", { name: "Remove saved job" }),
  ).toBeVisible();

  await page.getByRole("link", { name: "My Career Pipeline" }).click();
  await goToDestination(page, "Saved jobs");
  await expect(
    page.getByRole("heading", { name: "Saved jobs", level: 1 }),
  ).toBeVisible();
  const saved = page.locator(".workspace-card");
  await expect(saved).toHaveCount(1);
  await expect(saved.getByRole("heading", { name: title })).toBeVisible();
  await accessible(page);
  await capture(page, "workspace-saved-en");
  await saved.getByRole("link", { name: title }).click();
  await detail.getByRole("button", { name: "Remove saved job" }).click();
  await expect(
    detail.getByRole("button", { name: "Save job", exact: true }),
  ).toBeVisible();
  await page.goto(`${backend}/en/jobs?q=backend`);
  await row.getByRole("button", { name: "Save job", exact: true }).click();
  await row.getByRole("button", { name: "Remove saved job" }).click();
  await expect(
    row.getByRole("button", { name: "Save job", exact: true }),
  ).toBeVisible();
  await row.getByRole("link", { name: title }).click();
  await detail.getByRole("link", { name: "Track application" }).click();
  await expect(
    page.getByText("No applications to show.", { exact: false }),
  ).toBeVisible();
  await page.getByLabel("Application date").fill("2026-12-11");
  await page.getByLabel("Notes (optional)").fill("Synthetic application note");
  await page.getByRole("button", { name: "Track application" }).click();
  const application = page.locator(".workspace-list li");
  await expect(application).toContainText("Applied");
  await application.getByText("Edit application").click();
  await application.getByLabel("Application status").selectOption("interview");
  await application.getByRole("button", { name: "Save changes" }).click();
  await expect(application.locator(".tag")).toHaveText("Interview");

  const filter = page.locator(".workspace-filters");
  await filter.getByLabel("Application status").selectOption("offer");
  await filter.getByRole("button", { name: "Apply filters" }).click();
  await expect(
    page.getByText("No applications to show.", { exact: false }),
  ).toBeVisible();
  await filter.getByLabel("Application status").selectOption("interview");
  await filter.getByRole("button", { name: "Apply filters" }).click();
  await expect(application).toContainText("Synthetic application note");
  await accessible(page);
  await capture(page, "workspace-applications-en");

  await goToDestination(page, "Preferences");
  await page
    .getByLabel("Preferred titles, separated by commas")
    .fill("Backend Engineer, מהנדסת תוכנה");
  await page
    .getByRole("checkbox", { name: "Software engineering", exact: true })
    .check();
  await page.getByRole("checkbox", { name: "Senior", exact: true }).check();
  await page.getByRole("checkbox", { name: "Haifa", exact: true }).check();
  await page.getByRole("checkbox", { name: "Hybrid", exact: true }).check();
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Changes saved.", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "עברית" }).click();
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(
    page.getByRole("heading", { name: "העדפות", level: 1 }),
  ).toBeVisible();
  await expect(page.locator("textarea[name=titles]")).toHaveValue(
    "Backend Engineer, מהנדסת תוכנה",
  );
  await expect(
    page.getByRole("checkbox", { name: "חיפה", exact: true }),
  ).toBeChecked();
  await accessible(page);
  await capture(page, "workspace-preferences-he");
  await goToDestination(page, "משרות שמורות", "he");
  await expect(page.getByText("משרות שתשמרו בחיפוש יופיעו כאן.")).toBeVisible();
});

test("personal workspace shows a retry when the backend is unavailable", async ({
  page,
}) => {
  await page.goto("http://127.0.0.1:3103/en/saved");
  const failure = page.locator("section[role=alert]");
  await expect(failure).toContainText("The workspace is unavailable.");
  await expect(
    failure.getByRole("link", { name: "Try again" }),
  ).toHaveAttribute("href", "/en/saved");
  await expect(page.locator(".workspace-list")).toHaveCount(0);
});

test("@stack candidate reviews a CV, saves corrections, replaces a draft and deletes it", async ({
  page,
}, info) => {
  await page.goto(`${backend}/en/career-profile`);
  await expect(page).toHaveURL(/destination=career-profile$/);
  await page.getByRole("button", { name: "Continue with Google" }).click();
  await chooseMockIdentity(page, `Fixture workspace ${info.project.name}`);
  await expect(
    page.getByRole("heading", { name: "Career profile", level: 1 }),
  ).toBeVisible();

  await expect(page.locator(".cv-file-field")).toHaveCount(1);
  await page.getByRole("button", { name: "Add role" }).click();
  await page.getByRole("button", { name: "Remove role" }).click();
  const file = page.locator(".cv-file-input");
  await file.setInputFiles({
    name: "malformed.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("%PDF-1.4\nsynthetic invalid body"),
  });
  await expect
    .poll(() =>
      file.evaluate((input: HTMLInputElement) => input.files?.[0]?.name),
    )
    .toBe("malformed.pdf");
  await expect(page.locator(".cv-file-name")).toHaveText("malformed.pdf");
  await page.getByRole("button", { name: "Extract profile" }).click();
  const upload = page.getByRole("region", { name: "Upload a CV" });
  await expect(upload.getByRole("alert")).toHaveText(
    "The file could not be read as a PDF or DOCX.",
  );
  await expect(page.locator(".cv-file-name")).toHaveText("No file selected");

  await file.setInputFiles("../../tests/fixtures/cv/english-pdf.pdf");
  await page.getByRole("button", { name: "Extract profile" }).click();
  await expect(page.getByRole("status")).toContainText(
    "Review the extracted details",
  );
  const titles = page.getByLabel("Job title", { exact: true });
  await expect(titles.first()).toHaveValue("Senior Backend Engineer");
  await expect(
    page.getByRole("combobox", { name: "Seniority", exact: true }),
  ).toHaveValue("");
  await page.getByRole("button", { name: "Use suggestions" }).click();
  await expect(
    page.getByRole("combobox", { name: "Seniority", exact: true }),
  ).toHaveValue("senior");
  await titles.first().fill("Synthetic Staff Backend Engineer");
  await accessible(page);
  await page.evaluate(() => window.scrollTo(0, 0));
  await capture(page, "career-profile-cv-review-en");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByRole("status")).toHaveText("Profile saved.");
  await page.reload();
  await expect(titles.first()).toHaveValue("Synthetic Staff Backend Engineer");

  await page.getByRole("link", { name: "עברית" }).click();
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(page.locator(".cv-file-field")).toHaveCount(1);
  await expect(page.getByLabel("שם התפקיד").first()).toHaveValue(
    "Synthetic Staff Backend Engineer",
  );
  await file.setInputFiles("../../tests/fixtures/cv/hebrew-docx.docx");
  await expect(page.locator(".cv-file-name")).toHaveText("hebrew-docx.docx");
  await page.getByRole("button", { name: "חילוץ פרטים לפרופיל" }).click();
  await expect(page.getByLabel("שם התפקיד").first()).toHaveValue("מנהלת מוצר");
  await accessible(page);
  await page.evaluate(() => window.scrollTo(0, 0));
  await capture(page, "career-profile-cv-review-he");
  await page.getByRole("button", { name: "ביטול הטיוטה" }).click();
  await expect(page.getByLabel("שם התפקיד").first()).toHaveValue(
    "Synthetic Staff Backend Engineer",
  );

  await page.getByRole("button", { name: "מחיקת פרופיל" }).click();
  await expect(
    page.getByText("למחוק את הפרטים המקצועיים השמורים?"),
  ).toBeVisible();
  await page.getByRole("button", { name: "מחיקת פרופיל" }).click();
  await expect(page.getByRole("status")).toHaveText("הפרופיל נמחק.");
  await page.reload();
  await expect(page.getByLabel("שם התפקיד")).toHaveCount(0);
  await expect(page.getByLabel("כישורים טכניים")).toHaveValue("");
  await page.getByRole("button", { name: "הוספת תפקיד" }).click();
  await page.getByLabel("שם התפקיד").fill("מהנדסת תוכנה");
  await page.getByRole("button", { name: "שמירת פרופיל" }).click();
  await expect(page.getByRole("status")).toHaveText("הפרופיל נשמר.");
  await page.reload();
  await expect(page.getByLabel("שם התפקיד")).toHaveValue("מהנדסת תוכנה");
});

test("private career profile remains disabled in guest synthetic preview", async ({
  page,
}) => {
  const response = await page.goto("/en/career-profile");
  expect(response?.status()).toBe(404);
  await expect(
    page.getByRole("button", { name: "Extract profile" }),
  ).toHaveCount(0);
  await page.goto("/en/jobs");
  await expect(
    page.getByRole("heading", { name: "Job explorer" }),
  ).toBeVisible();
});

test("@stack job matching explains strengths, unknowns, and mandatory incompatibility", async ({
  page,
}, info) => {
  await page.goto(`${backend}/en/jobs?q=${encodeURIComponent("נתונים")}`);
  await expect(
    page.getByRole("link", { name: "מהנדסת נתונים בכירה" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Compare with my profile" }),
  ).toHaveCount(0);
  await page.goto(`${backend}/en/career-profile`);
  await page.getByRole("button", { name: "Continue with Google" }).click();
  await chooseMockIdentity(page, `Fixture matching ${info.project.name}`);
  await page.getByRole("button", { name: "Add role" }).click();
  await page
    .getByRole("textbox", { name: "Job title" })
    .fill("Senior Data Engineer");
  await page.getByRole("textbox", { name: /^Start/ }).fill("2017");
  await page.getByRole("checkbox", { name: "Current role" }).check();
  await page
    .getByRole("textbox", { name: "Technical skills" })
    .fill("Python\nSQL");
  await page
    .getByRole("combobox", { name: "Seniority" })
    .selectOption("senior");
  await page.getByText("Work availability", { exact: true }).click();
  await page
    .getByRole("combobox", { name: "Remote", exact: true })
    .selectOption("unavailable");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByRole("status")).toHaveText("Profile saved.");

  await page.goto(`${backend}/en/jobs?q=${encodeURIComponent("נתונים")}`);
  const posting = page.getByRole("link", { name: "מהנדסת נתונים בכירה" });
  await posting.click();
  await expect(page).toHaveURL((url) => url.searchParams.has("job"));
  const selectedUrl = page.url();
  const english = page.getByRole("region", { name: "Match preview" });
  await english
    .getByRole("button", { name: "Compare with my profile" })
    .click();
  await expect(english.getByRole("status")).toHaveText(
    "A mandatory requirement conflicts with your confirmed availability.",
  );
  await expect(
    english.getByText("Work availability Remote · Required · Differs"),
  ).toBeVisible();
  await expect(english).not.toContainText("/100");
  await accessible(page);
  await english
    .getByRole("heading", { name: "Match preview" })
    .evaluate((title) => title.scrollIntoView({ block: "start" }));
  await capture(page, "matching-blocked-en");

  await english
    .getByRole("link", { name: "Review your career profile" })
    .click();
  await page.getByText("Work availability", { exact: true }).click();
  await page
    .getByRole("combobox", { name: "Remote", exact: true })
    .selectOption("");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByRole("status")).toHaveText("Profile saved.");
  await page.goto(selectedUrl.replace("/en/jobs", "/he/jobs"));
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  const hebrew = page.getByRole("region", { name: "תצוגת התאמה" });
  await hebrew.getByRole("button", { name: "השוואה לפרופיל שלי" }).click();
  await expect(hebrew.getByRole("status")).toHaveText("התאמה 75/100");
  await expect(
    hebrew.getByRole("heading", { name: "נקודות התאמה" }),
  ).toBeVisible();
  await expect(
    hebrew.getByRole("heading", { name: "פרטים לבירור" }),
  ).toBeVisible();
  await expect(
    hebrew.getByText("כישור טכני Python · חובה · מתאים"),
  ).toBeVisible();
  await accessible(page);
  await hebrew
    .getByRole("heading", { name: "תצוגת התאמה" })
    .evaluate((title) => title.scrollIntoView({ block: "start" }));
  await capture(page, "matching-evidence-he");
});

test("@stack recommends current profile matches with localized evidence and existing job actions", async ({
  page,
}, info) => {
  await page.goto(`${backend}/en/recommended`);
  await expect(page).toHaveURL(/destination=recommended$/);
  await page.getByRole("button", { name: "Continue with Google" }).click();
  await chooseMockIdentity(
    page,
    `Fixture recommendations ${info.project.name}`,
  );
  await expect(
    page.getByRole("heading", { name: "Recommended for you", level: 1 }),
  ).toBeVisible();
  await expect(
    page.getByText("Tell us about a role", { exact: false }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Edit career profile" }).click();
  await page.getByRole("button", { name: "Add role" }).click();
  await page
    .getByRole("textbox", { name: "Job title" })
    .fill("Senior Data Engineer");
  await page.getByRole("textbox", { name: /^Start/ }).fill("2017");
  await page.getByRole("checkbox", { name: "Current role" }).check();
  await page
    .getByRole("textbox", { name: "Technical skills" })
    .fill("Python\nSQL");
  await page
    .getByRole("combobox", { name: "Seniority" })
    .selectOption("senior");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByRole("status")).toHaveText("Profile saved.");

  await goToDestination(page, "Recommended for you");
  const opportunity = page.locator(".workspace-list > li");
  await expect(opportunity).toHaveCount(1);
  await expect(opportunity).toContainText("Compatibility 75/100");
  await expect(opportunity.locator(".recommendation-ring")).toHaveCSS(
    "background-image",
    /conic-gradient/,
  );
  await expect(
    opportunity.getByRole("link", { name: "View job details" }),
  ).toHaveAttribute("href", /#details$/);
  await expect(opportunity).toContainText("Check this requirement");
  await opportunity.getByText("Why this matches").click();
  await expect(
    opportunity.getByText("Technical skill SQL", { exact: false }),
  ).toBeVisible();
  await accessible(page);
  await capture(page, "recommendations-en");
  await opportunity.getByRole("button", { name: "Save job" }).click();
  await expect(
    opportunity.getByRole("button", { name: "Remove saved job" }),
  ).toBeVisible();
  await expect(
    opportunity.getByRole("link", { name: "Track application" }),
  ).toHaveAttribute("href", /applications\?job=/);

  await page.getByRole("link", { name: "Recently discovered" }).click();
  await expect(page).toHaveURL(/sort=newest$/);
  await expect(opportunity).toHaveCount(1);
  const job = opportunity.getByRole("link", { name: "מהנדסת נתונים בכירה" });
  await expect(job).toHaveAttribute("href", /\/en\/jobs\?job=.*#details$/);
  await job.click();
  await expect(
    page.getByRole("complementary", { name: "Job details" }),
  ).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`${backend}/he/recommended?sort=newest`);
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(
    page.getByRole("heading", { name: "מומלץ בשבילך", level: 1 }),
  ).toBeVisible();
  await expect(opportunity).toContainText("75/100");
  await expect(
    opportunity.locator(".recommendation-unknown > span"),
  ).toBeVisible();
  await expectNoOverflow(page);
  await accessible(page);
  await capture(page, "recommendations-he");
});

test("@stack career pipeline moves and persists owner-scoped applications", async ({
  page,
  isMobile,
}, info) => {
  const workspace = api.replace("/intelligence", "/workspace");
  const safeHeaders = { Origin: backend };
  const listings = resultPage.parse(
    await (await page.request.get(`${api}/jobs?limit=7`)).json(),
  );
  const [first, second, third, fourth, fifth] = listings.items;
  expect(fifth).toBeDefined();

  await page.goto(`${backend}/en`);
  await goToDestination(page, "My Career Pipeline");
  await expect(page).toHaveURL(/sign-in\?destination=pipeline/);
  await page.getByRole("button", { name: "Continue with Google" }).click();
  await chooseMockIdentity(page, `Fixture pipeline ${info.project.name}`);
  await expect(
    page.getByRole("heading", { name: "My Career Pipeline", level: 1 }),
  ).toBeVisible();
  const initial = await page.request.get(`${workspace}/applications`);
  expect((await initial.json()).items).toEqual([]);
  for (const job of [first, second]) {
    const saved = await page.request.put(
      `${workspace}/saved/${job.posting_id}`,
      { headers: safeHeaders },
    );
    expect(saved.ok()).toBeTruthy();
  }
  for (const [job, status] of [
    [third, "interview"],
    [fourth, "offer"],
    [fifth, "withdrawn"],
  ] as const) {
    const created = await page.request.post(
      `${workspace}/applications/${job.posting_id}`,
      {
        headers: safeHeaders,
        data: {
          status,
          applied_on: "2026-12-11",
          notes: "Synthetic pipeline note",
        },
      },
    );
    expect(created.status()).toBe(201);
  }

  const card = page.locator(`[data-posting="${first.posting_id}"]`);
  const lane = (name: string) =>
    page.getByRole("region", { name, exact: true });
  await page.reload();
  await expect(lane("Saved")).toContainText(first.title);
  const menuTrigger = card.locator("[data-card-menu] > summary");
  const notice = page.locator(".pipeline-feedback").getByRole("status");
  if (!isMobile) {
    await expectPipelineEdgeScroll(page, card);
    await expect(lane("Saved")).toContainText(first.title);
    await dragCard(page, card, lane("Interview"));
    await expect(notice).toContainText("can’t move");
    await expect(lane("Saved")).toContainText(first.title);
  }
  await dragCard(page, card, lane("Applied"), isMobile);
  const confirm = page.getByRole("dialog", {
    name: "Record a submitted application",
  });
  await expect(confirm).toBeVisible();
  await expect(confirm.getByText(/already submitted/)).toBeVisible();
  await confirm.getByRole("button", { name: "Cancel" }).click();
  await expect(confirm).toHaveCount(0);
  await expect(lane("Saved")).toContainText(first.title);
  expect(
    (await (await page.request.get(`${workspace}/applications`)).json()).items,
  ).toHaveLength(3);
  await menuTrigger.click();
  await card.getByRole("button", { name: "Move to stage" }).click();
  await confirm.getByLabel("Application date").fill("2026-12-12");
  await confirm.getByRole("button", { name: "Confirm and track" }).click();
  await expect(notice).toContainText("Pipeline updated.");
  await expect(notice).toBeFocused();
  await expect(lane("Applied")).toContainText(first.title);
  await expect(lane("Saved")).not.toContainText(first.title);
  await expect(lane("Saved")).toContainText(second.title);
  const duplicate = await page.request.post(
    `${workspace}/applications/${first.posting_id}`,
    {
      headers: safeHeaders,
      data: { applied_on: "2026-12-12", status: "applied", notes: "" },
    },
  );
  expect(duplicate.status()).toBe(409);

  await accessible(page);
  if (isMobile) {
    await page.getByRole("link", { name: "Search and filter pipeline" }).tap();
    await expect(
      page.getByRole("searchbox", {
        name: "Find a role, company, or location",
      }),
    ).toBeFocused();
    await page.locator("#pipeline-filters > summary").tap();
    await expect(page.locator("#pipeline-filters")).toBeHidden();
    const shortcuts = page.getByRole("navigation", { name: "Jump to stage" });
    const interview = shortcuts.getByRole("button", { name: "Interview" });
    await interview.tap();
    await expect(interview).toHaveAttribute("aria-current", "true");
    await expect(lane("Interview")).toBeInViewport({ ratio: 0.65 });
    await expect
      .poll(() =>
        lane("Interview").evaluate((el) => {
          const { left, width } = el.getBoundingClientRect();
          return Math.abs(left + width / 2 - innerWidth / 2);
        }),
      )
      .toBeLessThan(4);
    const board = page.locator(".pipeline-board");
    expect(
      await lane("Interview").evaluate((el) => el.clientWidth),
    ).toBeGreaterThan(260);
    await expectNoOverflow(page);
    await shortcuts.getByRole("button", { name: "Saved" }).tap();
    await expect
      .poll(() => board.evaluate((el) => el.scrollLeft))
      .toBeLessThan(10);
  }
  await capture(page, "pipeline-board-en");
  await page.getByRole("link", { name: "List", exact: true }).click();
  await expect(
    page.getByRole("link", { name: "List", exact: true }),
  ).toHaveAttribute("aria-current", "page");
  await expect(card).toContainText("Applied");
  await expect(card).toContainText("Dec 12, 2026");
  await capture(page, "pipeline-list-en");
  await page.getByRole("link", { name: "Board", exact: true }).click();
  await expect(lane("Applied")).toContainText(first.title);

  const conflicting = await page.request.patch(
    `${workspace}/applications/${first.posting_id}`,
    {
      headers: safeHeaders,
      data: { previous_status: "applied", status: "offer" },
    },
  );
  expect(conflicting.status()).toBe(204);
  const actionUrl = (url: URL) => url.pathname === "/en/pipeline";
  let release!: () => void;
  const delayed = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route(actionUrl, async (route) => {
    if (route.request().method() === "POST") await delayed;
    await route.continue();
  });
  try {
    await menuTrigger.click();
    await card.getByLabel("New stage").selectOption("interview");
    await card.getByRole("button", { name: "Move to stage" }).click();
    await expect(
      lane("Interview").locator(`[data-posting="${first.posting_id}"]`),
    ).toBeVisible();
  } finally {
    release();
  }
  await expect(notice).toContainText("changed in another tab");
  await page.unroute(actionUrl);
  await expect(lane("Applied")).toContainText(first.title);
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(lane("Offer")).toContainText(first.title);

  await page.emulateMedia({ colorScheme: "dark", reducedMotion: "reduce" });
  await page.getByRole("link", { name: "עברית" }).click();
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(lane("הצעה")).toContainText(first.title);
  if (isMobile) {
    const shortcuts = page.getByRole("navigation", { name: "מעבר לשלב" });
    const offer = shortcuts.getByRole("button", { name: "הצעה" });
    await offer.tap();
    await expect(offer).toHaveAttribute("aria-current", "true");
    await expect
      .poll(() =>
        page.locator(".pipeline-board").evaluate((el) => el.scrollLeft),
      )
      .toBeLessThan(-100);
    await menuTrigger.tap();
    await card.getByLabel("שלב חדש").selectOption("interview");
    await card.getByRole("button", { name: "העברה לשלב" }).tap();
  } else {
    const savedCard = lane("נשמרו").locator(".pipeline-card").first();
    await expectPipelineEdgeScroll(page, savedCard, true);
    await dragCard(page, card, lane("ראיון"));
  }
  await expect(lane("ראיון")).toContainText(first.title);
  // The card can move optimistically. Wait for the saved state before reloading.
  await expect(notice).toHaveText("המעקב עודכן.");
  await page.reload();
  await expect(lane("ראיון")).toContainText(first.title);
  await expect(lane("נסגרו")).toContainText("נמשכה");
  await accessible(page);
  await capture(page, "pipeline-board-he-dark");
  await page.getByRole("link", { name: "רשימה", exact: true }).click();
  await expect(card).toContainText("ראיון");
  await capture(page, "pipeline-list-he-dark");
  await page.goto(`${backend}/en/pipeline?view=list`);
  await page
    .getByRole("searchbox", { name: "Find a role, company, or location" })
    .fill(first.title);
  await page
    .getByRole("combobox", { name: "Stage", exact: true })
    .selectOption("interview");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(page.locator(".pipeline-card")).toHaveCount(1);
  await expect(card).toContainText(first.title);
  await menuTrigger.click();
  await card.getByLabel("New stage").selectOption("closed");
  await card.getByRole("button", { name: "Move to stage" }).click();
  const close = page.getByRole("dialog", { name: "Close application" });
  await expect(close).toBeVisible();
  await close.getByLabel("Outcome").selectOption("rejected");
  await close.getByRole("button", { name: "Close application" }).click();
  await expect(notice).toContainText("Pipeline updated.");
  await expect(card).toHaveCount(0);
  await page.goto(`${backend}/en/pipeline?view=list&stage=closed`);
  await expect(card).toContainText("Rejected");
  await expect(card).toContainText("Dec 12, 2026");
  await page.goto(`${backend}/he`);
  await expect(
    page.getByRole("heading", { name: "ההתקדמות שלכם" }),
  ).toBeVisible();
  await accessible(page);
  await capture(page, "dashboard-signed-in-he-dark");
  await page.context().clearCookies();
  await page.goto(`${backend}/en/pipeline`);
  await page.getByRole("button", { name: "Continue with Google" }).click();
  await chooseMockIdentity(page, "Fixture pipeline observer");
  await expect(
    page.getByRole("heading", { name: "My Career Pipeline", level: 1 }),
  ).toBeVisible();
  await expect(page.locator(".pipeline-card")).toHaveCount(0);
  expect(
    (
      await page.request.patch(
        `${workspace}/applications/${first.posting_id}`,
        {
          headers: safeHeaders,
          data: { previous_status: "rejected", status: "offer" },
        },
      )
    ).status(),
  ).toBe(404);
});

test("product navigation adapts to the viewport and retains the chosen theme", async ({
  page,
  isMobile,
}) => {
  await page.goto("/en");
  const shell = page.locator(".product-shell");
  if (isMobile) {
    const open = page.getByRole("button", { name: "Open navigation" });
    await open.click();
    const drawer = page.getByRole("dialog", { name: "Primary navigation" });
    await expect(
      drawer.getByRole("link", { name: "Discover Jobs" }),
    ).toBeVisible();
    await expect(
      drawer.getByRole("link", { name: "My Career Pipeline" }),
    ).toHaveCount(0);
    await page.keyboard.press("Escape");
    await expect(drawer).toBeHidden();
    await expect(open).toBeFocused();
  } else {
    await page.getByRole("button", { name: "Collapse sidebar" }).click();
    await expect(shell).toHaveAttribute("data-collapsed", "true");
    await page.reload();
    await expect(shell).toHaveAttribute("data-collapsed", "true");
    await page.getByRole("button", { name: "Expand sidebar" }).click();
    await expect(shell).toHaveAttribute("data-collapsed", "false");
    const search = page.getByRole("searchbox", {
      name: "Search jobs, companies, or skills",
    });
    await page.keyboard.press("Control+k");
    await expect(search).toBeFocused();
    await search.fill("backend");
    await search.press("Enter");
    await expect(page).toHaveURL(/\/en\/jobs\?q=backend/);
    await page.goto("/en");
  }
  await page.getByRole("button", { name: "Dark theme" }).click();
  await expect(shell).toHaveAttribute("data-theme", "dark");
  await page.getByRole("link", { name: "עברית" }).click();
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(shell).toHaveAttribute("data-theme", "dark");
  await accessible(page);
});
