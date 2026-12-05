/** UI smoke tests (E2E_PLAN.md Step 6): the real app in the system Chrome, against a FAKED orchestrator.
 * The fake lives in e2e/fake-orchestrator.ts (route interception of /api/*); the dev server's /api proxy points at a
 * closed port, so nothing reaches a real service. No browser download: `channel: "chrome"`. */

import { defineConfig } from "@playwright/test";

const PORT = Number(process.env.WEB_E2E_PORT || 5199);
const BASE = `http://127.0.0.1:${PORT}`;

export default defineConfig({
  testDir: "e2e",
  outputDir: "test-results",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  timeout: 15_000,
  expect: { timeout: 5_000 },
  reporter: [["list"]],
  use: {
    baseURL: BASE,
    channel: "chrome",
    headless: true,
    locale: "de-CH",
    timezoneId: "Europe/Zurich",
    trace: "retain-on-failure",
  },
  webServer: {
    // --bypass-lock: Vite refuses a second dev server per project; this one (own port, dead proxy) may run next to
    // a developer's `pnpm dev`
    command: `pnpm exec vite --host 127.0.0.1 --port ${PORT} --strictPort --bypass-lock`,
    url: `${BASE}/`,
    // a closed port: a request the fake does not answer fails instead of reaching a running orchestrator
    env: { WEB_API_PROXY_TARGET: "http://127.0.0.1:9", WEB_PORT: String(PORT) },
    reuseExistingServer: false,
    timeout: 30_000,
    stdout: "ignore",
    stderr: "pipe",
  },
});
