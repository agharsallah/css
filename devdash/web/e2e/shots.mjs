// Screenshots of every view of a running devdash (not part of the test suite):
//   node e2e/shots.mjs <base url> <out dir> [theme light|dark]
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { chromium } from "@playwright/test";

const [base = "http://127.0.0.1:5190", out = "shots", theme = "light"] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ channel: "chrome", headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1, locale: "de-CH", timezoneId: "Europe/Zurich" });
await page.addInitScript((t) => localStorage.setItem("devdash.theme", t), theme);
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));

async function shot(name, hash, wait, full = true) {
  await page.goto(`${base}/${hash}`);
  if (wait) await page.locator(wait).first().waitFor({ timeout: 15000 }).catch(() => errors.push(`${name}: ${wait} not found`));
  await page.waitForTimeout(900);
  await page.screenshot({ path: join(out, `${name}-${theme}.png`), fullPage: full });
  console.log(name);
}

await shot("01-overview", "#/?range=7d", ".map .node");
await shot("02-traces", "#/traces?range=7d", ".table .tr", false);
await page.locator(".table .tr").first().click();
await page.locator(".wf-row").first().waitFor();
await page.waitForTimeout(500);
await page.screenshot({ path: join(out, `03-trace-detail-${theme}.png`), fullPage: true });
await shot("04-sessions", "#/sessions?range=7d&source=live", ".table .tr", false);
await page.locator(".table .tr").first().click();
await page.locator(".turn").first().waitFor().catch(() => {});
await page.waitForTimeout(400);
await page.screenshot({ path: join(out, `05-session-detail-${theme}.png`), fullPage: true });
await shot("06-errors", "#/errors?range=7d", "table.t tr.link", false);
await shot("07-logs", "#/logs?range=7d", ".log", false);
await shot("08-stats", "#/stats?range=7d", ".kpis .kpi");
await shot("09-evals", "#/evals", "tr[data-run]");
const firstEval = page.locator("tr[data-kind=eval]").first();
if (await firstEval.count()) {
  await firstEval.click();
  await page.locator("text=Every layer, dev against holdout").waitFor().catch(() => {});
  await page.waitForTimeout(500);
  await page.screenshot({ path: join(out, `10-eval-run-${theme}.png`), fullPage: true });
}
await shot("11-eval-compare", "#/evals/compare", "table[data-compare-table]");
const dial = await page.evaluate(async () => (await (await fetch("/api/evals/runs?kind=dialects")).json()).runs[0]?.id ?? null);
if (dial) await shot("12-dialect-suite", `#/evals/run/${encodeURIComponent(dial)}`, "text=By variety");
await shot("13-config", "#/config", "text=Prompt versions");
await shot("14-plan", "#/plan", ".step-box");
await page.goto(`${base}/#/traces?range=7d`);
await page.keyboard.press("Meta+k");
await page.waitForTimeout(400);
await page.screenshot({ path: join(out, `15-palette-${theme}.png`) });
console.log("errors:", JSON.stringify(errors));
await browser.close();
