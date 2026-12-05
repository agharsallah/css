/** devdash smoke: every view opens on the demo repo, traces filter, a trace's waterfall opens, two eval runs
 * compare, a trace appended to today's file arrives live (SSE), and holdout words never reach the page. */

import { execFileSync } from "node:child_process";
import { expect, test, type Page } from "@playwright/test";
import { DEMO_DIR } from "../playwright.config.ts";

const SENTINEL = "HOLDOUT-SECRET-WORDS";

async function noHoldoutWords(page: Page): Promise<void> {
  expect(await page.locator("body").innerText()).not.toContain(SENTINEL);
}

test("every view opens", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const views: [string, RegExp | string][] = [
    ["#/", "Service map"], ["#/traces", "traces"], ["#/sessions", "sessions"], ["#/errors", "groups"], ["#/logs", "lines"],
    ["#/stats", "Latency per step"], ["#/evals", "Trends across runs"], ["#/config", "Prompt versions"], ["#/plan", "Run log"],
  ];
  for (const [path, text] of views) {
    await page.goto(`/${path}`);
    await expect(page.locator("#content")).toContainText(text);
    await noHoldoutWords(page);
  }
  expect(errors).toEqual([]);
});

test("traces filter, a waterfall opens, prev and next move through the session", async ({ page }) => {
  await page.goto("/#/traces?range=all");
  await expect(page.locator(".filters .count")).toContainText("traces");
  const all = Number((await page.locator(".filters .count").innerText()).replace(/\D/g, ""));
  expect(all).toBeGreaterThan(50);

  await page.locator('.chip[data-facet="status"]').click();
  await page.locator('.menu[data-facet="status"] label', { hasText: "degraded or error" }).locator("input").check();
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL(/status=failed/);
  await expect.poll(async () => Number((await page.locator(".filters .count").innerText()).replace(/\D/g, ""))).toBeLessThan(all);

  await page.goto("/#/traces?range=all&q=Selbstbehalt");
  await expect(page.locator(".table .tr").first()).toBeVisible();
  await page.locator(".table .tr").first().click();
  await expect(page).toHaveURL(/#\/traces\/[^?]+/);
  await expect(page.locator(".wf")).toBeVisible();
  await expect(page.locator(".wf-row").first()).toBeVisible();
  await page.locator(".wf-row", { hasText: "answer" }).first().click();
  await expect(page.locator("#content")).toContainText("Selected span");

  await page.goto("/#/traces/t0001");
  await expect(page.locator("#content")).toContainText("turn 2 of 3");
  await page.keyboard.press("]");
  await expect(page).toHaveURL(/#\/traces\/t0002/);
  await expect(page.locator("#content")).toContainText("turn 3 of 3");
});

test("two eval runs compare", async ({ page }) => {
  await page.goto("/#/evals");
  const rows = page.locator("tr[data-kind=eval]");
  await expect(rows).toHaveCount(2);
  await rows.nth(0).locator("input[type=checkbox]").check();
  await rows.nth(1).locator("input[type=checkbox]").check();
  await page.locator("button[data-compare]").click();
  await expect(page).toHaveURL(/#\/evals\/compare\?.*a=eval/);
  await expect(page.locator("table[data-compare-table]")).toBeVisible();
  await expect(page.locator("#content")).toContainText("Worse");
  await expect(page.locator("#content")).toContainText("Holdout turns that got worse");
  await noHoldoutWords(page);

  await page.goto("/#/evals");
  await rows.nth(0).click();
  await expect(page.locator("#content")).toContainText("Every layer, dev against holdout");
  await expect(page.locator("#content")).toContainText("Holdout failures");
  await noHoldoutWords(page);
});

test("a new trace arrives live", async ({ page }) => {
  await page.goto("/#/traces?range=1h");
  await expect(page.locator(".live")).toHaveAttribute("data-state", "live");
  await expect(page.locator(".filters .count")).toContainText("traces");
  const id = `e2e-live-${Date.now()}`;
  execFileSync("uv", ["run", "devdash", "demo-append", DEMO_DIR, "--trace-id", id], { cwd: "../server" });
  await expect(page.locator(".table .tr", { hasText: id.slice(0, 18) }).first()).toBeVisible({ timeout: 10_000 });

  await page.goto("/#/");
  await expect(page.locator("#content")).toContainText("Arriving now");
  const id2 = `e2e-live2-${Date.now()}`;
  execFileSync("uv", ["run", "devdash", "demo-append", DEMO_DIR, "--trace-id", id2], { cwd: "../server" });
  await expect(page.locator("#content")).toContainText(id2.slice(0, 14), { timeout: 10_000 });
});

test("holdout traces show ids, never their words", async ({ page }) => {
  await page.goto("/#/traces?range=all&source=eval");
  await expect(page.locator(".table .tr").first()).toBeVisible();
  await expect(page.locator(".table")).toContainText("holdout case: text hidden");
  await noHoldoutWords(page);
  await page.goto("/#/sessions?range=all&source=eval");
  await expect(page.locator(".table .tr").first()).toBeVisible();
  await noHoldoutWords(page);
});
