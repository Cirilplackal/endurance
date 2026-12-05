// Playwright configuration for the mission flow test, run locally before a demo (`pnpm test:e2e`).
// The backend stack must already be running with LLM_PROVIDER=fake; the frontend is started if needed.
import { defineConfig } from "@playwright/test";

const BASE_URL = process.env.E2E_BASE_URL ?? "http://localhost:3000";

export default defineConfig({
  testDir: "./e2e",
  // A mission plans, executes and reports in a few seconds with the fake model; leave room.
  timeout: 90_000,
  expect: { timeout: 20_000 },
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: BASE_URL,
    // PLAYWRIGHT_CHANNEL=chrome uses an installed Chrome instead of Playwright's own browser.
    channel: process.env.PLAYWRIGHT_CHANNEL || undefined,
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
    viewport: { width: 1440, height: 900 },
  },
  webServer: {
    command: "pnpm dev",
    url: BASE_URL,
    reuseExistingServer: true,
    timeout: 120_000,
  },
});
