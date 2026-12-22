// Browser tests: run against the production build (npm run build) served by e2e/serve-build.js.
// Every /api request is answered by mocks inside the browser; no backend, key or AI provider is used.
const { defineConfig } = require("@playwright/test");

const PORT = Number(process.env.E2E_PORT || 4173);
// Uses the installed Microsoft Edge by default, so no browser download is needed.
// Set PLAYWRIGHT_CHANNEL=chrome, or to an empty value for Playwright's own Chromium
// (after `npx playwright install chromium`).
const channel = process.env.PLAYWRIGHT_CHANNEL ?? "msedge";

module.exports = defineConfig({
  testDir: "./e2e",
  testMatch: "**/*.spec.js",
  timeout: 30_000,
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  reporter: [["list"]],
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    channel: channel || undefined,
    viewport: { width: 1366, height: 900 },
    trace: "off",
  },
  webServer: {
    command: "node e2e/serve-build.js",
    url: `http://127.0.0.1:${PORT}`,
    reuseExistingServer: !process.env.CI,
    env: { E2E_PORT: String(PORT) },
  },
});
