/** devdash end-to-end: the real backend on a fake repo (`devdash demo-data`, written fresh to a temp dir), the real
 * frontend in the system Chrome (`channel: "chrome"`, no browser download). Every service URL points at a closed
 * port, so the run never touches a running voicebot. */

import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";

const API_PORT = Number(process.env.DEVDASH_E2E_API_PORT || 8079);
const WEB_PORT = Number(process.env.DEVDASH_E2E_WEB_PORT || 5191);
export const DEMO_DIR = process.env.DEVDASH_E2E_DIR || join(tmpdir(), "devdash-e2e-repo");
const CLOSED = "http://127.0.0.1:9";
const SERVICES = ["web", "speech_in", "privacy", "guardrails", "knowledge", "answer", "tts", "sign"];

export default defineConfig({
  testDir: "e2e",
  outputDir: "test-results",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 30_000,
  expect: { timeout: 8_000 },
  reporter: [["list"]],
  use: {
    baseURL: `http://127.0.0.1:${WEB_PORT}`,
    channel: "chrome",
    headless: true,
    locale: "de-CH",
    timezoneId: "Europe/Zurich",
    trace: "retain-on-failure",
  },
  webServer: [
    {
      command: `rm -rf "${DEMO_DIR}" && uv run devdash demo-data "${DEMO_DIR}" && uv run devdash serve --host 127.0.0.1 --port ${API_PORT}`,
      cwd: "../server",
      url: `http://127.0.0.1:${API_PORT}/api/meta`,
      env: {
        DEVDASH_REPO_ROOT: DEMO_DIR,
        DEVDASH_ORCHESTRATOR_URL: CLOSED,
        DEVDASH_TRACE_POLL_S: "0.5",
        ...Object.fromEntries(SERVICES.map((s) => [`DEVDASH_${s.toUpperCase()}_URL`, CLOSED])),
      },
      reuseExistingServer: false,
      timeout: 60_000,
      stdout: "ignore",
      stderr: "pipe",
    },
    {
      command: `pnpm exec vite --host 127.0.0.1 --port ${WEB_PORT} --strictPort --bypass-lock`,
      url: `http://127.0.0.1:${WEB_PORT}/`,
      env: { DEVDASH_API_TARGET: `http://127.0.0.1:${API_PORT}` },
      reuseExistingServer: false,
      timeout: 30_000,
      stdout: "ignore",
      stderr: "pipe",
    },
  ],
});
