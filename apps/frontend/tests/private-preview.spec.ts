import { expect, test } from "@playwright/test";

const web = "https://127.0.0.1:3112";
const api = "https://127.0.0.1:8186";

test.use({ ignoreHTTPSErrors: true });

test("@stack private HTTPS preview rejects unknown identities and retains the career workspace", async ({
  page,
  request,
}, info) => {
  const unauthorized = await request.get(`${api}/api/v1/intelligence/jobs`, {
    headers: { "X-CareerRadar-Origin": web, "X-CareerRadar-Service": "forged" },
  });
  expect(unauthorized.status()).toBe(404);
  expect((await request.get(`${api}/ready`)).ok()).toBeTruthy();
  const robots = await request.get(`${web}/robots.txt`);
  expect(await robots.text()).toContain("Disallow: /");

  let subject = "unknown";
  await page.route(
    (url) => url.origin === web && url.pathname === "/api/v1/auth/sign-in",
    async (route) => {
      // Exercise the real sign-in POST and attempt cookie without following the external redirect.
      const signIn = await route.fetch({ maxRedirects: 0 });
      expect(signIn.status()).toBe(303);
      const location = new URL(signIn.headers().location);
      expect(location.origin + location.pathname).toBe(
        "https://accounts.google.com/o/oauth2/v2/auth",
      );
      const query = location.searchParams;
      const callback = new URL(query.get("redirect_uri")!);
      expect(callback.href).toBe(`${web}/api/v1/auth/callback`);
      callback.searchParams.set("state", query.get("state")!);
      callback.searchParams.set(
        "code",
        new URLSearchParams({
          nonce: query.get("nonce")!,
          challenge: query.get("code_challenge")!,
          redirect_uri: `${web}/api/v1/auth/callback`,
          subject,
        }).toString(),
      );
      await route.fulfill({
        response: signIn,
        headers: { ...signIn.headers(), location: callback.href },
      });
    },
  );

  const gated = await page.goto(`${web}/en/pipeline`);
  expect(gated?.headers()["x-robots-tag"]).toContain("noindex");
  await expect(page).toHaveURL(/\/en\/sign-in/);
  const google = page.getByRole("button", { name: "Continue with Google" });
  await google.click();
  await expect(page).toHaveURL(/status=failed/);
  const cookies = () => page.context().cookies(web);
  expect(
    (await cookies()).some(
      (cookie) => cookie.name === "__Host-careerradar_session",
    ),
  ).toBe(false);

  subject = "owner";
  await google.click();
  await expect(page).toHaveURL(/\/en\/jobs$/);
  await expect(
    page.getByText(/private preview with synthetic data/i),
  ).toBeVisible();
  expect(
    (await cookies()).find(
      (cookie) => cookie.name === "__Host-careerradar_session",
    ),
  ).toMatchObject({
    httpOnly: true,
    secure: true,
    sameSite: "Lax",
  });

  // The two viewports use different postings because preview has one authorized owner.
  const rows = page.locator(".job-list a[href*='job=']");
  const selected = rows.nth(info.project.name === "mobile" ? 1 : 0);
  await expect(selected).toBeVisible();
  const href = (await selected.getAttribute("href"))!;
  const posting = new URL(href, web).searchParams.get("job");
  expect(posting).toBeTruthy();
  await page.goto(`${web}/en/jobs?job=${posting}`);
  const details = page.locator("#details");
  const save = details.getByRole("button", { name: "Save job" });
  const unsave = details.getByRole("button", { name: "Remove saved job" });
  if (await unsave.isVisible()) await unsave.click();
  await expect(save).toBeVisible();
  await save.click();
  await expect(unsave).toBeVisible();
  await page.goto(`${web}/en/pipeline`);
  const savedCard = page.locator(`.pipeline-card[data-posting="${posting}"]`);
  await expect(savedCard).toBeVisible();
  await page.reload();
  await expect(savedCard).toBeVisible();
  await page.goto(`${web}/en/career-profile`);
  await expect(page.locator("input[type=file]")).toHaveCount(0);
  const cv = await page.request.post(`${web}/api/career-profile`, {
    data: "fixture",
    headers: { Origin: web },
  });
  expect(cv.status()).toBe(404);
  await page.goto(`${web}/he/jobs`);
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
});
