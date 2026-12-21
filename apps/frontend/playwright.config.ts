import { defineConfig } from "@playwright/test";

const stack = Boolean(process.env.CAREERRADAR_TEST_DATABASE_URL);
const apiPort = process.env.CAREERRADAR_TEST_API_PORT ?? "8181";
const logs = "playwright-server-logs";
const logged = (name: string, command: string) =>
  `mkdir -p ${logs} && (${command}) > ${logs}/${name}.log 2>&1`;
const frontend = (port: number, mode: string, target?: string) => ({
  command: logged(`next-${port}`, `exec npm run start -- --port ${port}`),
  url: `http://127.0.0.1:${port}/en`,
  env: {
    CAREERRADAR_DATA_MODE: mode,
    ...(mode === "backend"
      ? {
          CAREERRADAR_ADMIN_MODE: "local",
          CAREERRADAR_WORKSPACE_MODE: "local",
          CAREERRADAR_MATCHING_PREVIEW_MODE: "local",
          CAREERRADAR_RECOMMENDATIONS_MODE: "local",
        }
      : {}),
    ...(target ? { CAREERRADAR_API_BASE_URL: target } : {}),
  },
  timeout: 60_000,
});

export default defineConfig({
  testDir: "./tests",
  testMatch: "*.spec.ts",
  grepInvert: stack ? undefined : /@stack/,
  fullyParallel: true,
  workers: 2,
  retries: 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    launchOptions: {
      args: [
        "--no-proxy-server",
        "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1",
      ],
    },
    baseURL: "http://127.0.0.1:3101",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    reducedMotion: "reduce",
  },
  projects: [
    { name: "desktop", use: { viewport: { width: 1440, height: 900 } } },
    {
      name: "mobile",
      use: {
        viewport: { width: 390, height: 844 },
        isMobile: true,
        hasTouch: true,
      },
    },
  ],
  webServer: [
    frontend(3101, "synthetic"),
    frontend(3103, "backend", "http://127.0.0.1:49999"),
    ...(stack
      ? [
          {
            command: logged(
              "fastapi",
              "cd ../.. && exec sh checks/candidate-api.sh",
            ),
            url: `http://127.0.0.1:${apiPort}/ready`,
            env: { CAREERRADAR_MOCK_OIDC: "true" },
            timeout: 120_000,
          },
          frontend(3102, "backend", `http://127.0.0.1:${apiPort}`),
          {
            command: logged(
              "private-preview",
              "cd ../.. && exec sh checks/private-preview-stack.sh",
            ),
            url: "https://127.0.0.1:3112/en/sign-in",
            ignoreHTTPSErrors: true,
            timeout: 120_000,
          },
        ]
      : []),
  ],
});
