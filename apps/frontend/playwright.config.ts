import { defineConfig } from "@playwright/test";

const stack = Boolean(process.env.CAREERRADAR_TEST_DATABASE_URL);
const apiPort = process.env.CAREERRADAR_TEST_API_PORT ?? "8181";
const frontend = (port: number, mode: string, target?: string) => ({
  command: `npm run start -- --port ${port}`,
  url: `http://127.0.0.1:${port}/en`,
  env: {
    CAREERRADAR_DATA_MODE: mode,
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
  use: {
    baseURL: "http://127.0.0.1:3101",
    trace: "retain-on-failure",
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
            command: "cd ../.. && sh checks/candidate-api.sh",
            url: `http://127.0.0.1:${apiPort}/ready`,
            timeout: 120_000,
          },
          frontend(3102, "backend", `http://127.0.0.1:${apiPort}`),
        ]
      : []),
  ],
});
