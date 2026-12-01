import { defineConfig } from "@playwright/test";

/**
 * End-to-end tests against a running stack (Vite dev server + API).
 *   Local:  npm run test:e2e            (uses Edge; set E2E_EMAIL / E2E_PASSWORD for an existing account)
 *   CI:     see .github/workflows/ci.yml (bundled Chromium, fake AI model)
 */
export default defineConfig({
  testDir: "./e2e",
  globalSetup: "./e2e/global-setup.ts",
  // One signed-in page per file, so tests in a file run in order.
  fullyParallel: false,
  workers: 1,
  timeout: 120_000,
  expect: { timeout: 15_000 },
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://127.0.0.1:5173",
    channel: process.env.CI ? undefined : "msedge",
    launchOptions: { args: ["--disable-gpu"] },
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
});
