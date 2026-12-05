/** trace.html against a faked orchestrator: one turn's spans in time-line order with their facts, the session's
 * turns, opening a turn from the list (mouse and keyboard), an unknown trace. With E2E_SHOTS_DIR set, the waterfall
 * and the session list are saved there as screenshots. */

import { join } from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { FakeOrchestrator } from "./fake-orchestrator";
import {
  BLOCKED_TRACE,
  MASKED_TEXT,
  SESSION_ID,
  VOICE_TRACE,
  blockedTrace,
  sessionTraces,
  voiceTrace,
  voiceTraceOrder,
} from "./fixtures";

const shots = process.env.E2E_SHOTS_DIR;
const number = new Intl.NumberFormat("de-CH");

function fake(): FakeOrchestrator {
  return new FakeOrchestrator().trace(voiceTrace).trace(blockedTrace).session(sessionTraces);
}

const rows = (page: Page) => page.locator(".waterfall__row");
const row = (page: Page, name: string) => page.locator(`.waterfall__row[data-span="${name}"]`);
const fact = (scope: ReturnType<Page["locator"]>, key: string) => scope.locator(`[data-fact="${key}"] dd`);

test("a turn's spans are shown in time-line order, children under their parent, with their facts", async ({ page }) => {
  const orchestrator = fake();
  await orchestrator.install(page);
  await page.goto(`/trace.html?trace_id=${VOICE_TRACE}&session_id=${SESSION_ID}`);

  await expect(page.locator(`.trace-turn[data-trace-id="${VOICE_TRACE}"]`)).toBeVisible();
  await expect(rows(page)).toHaveCount(voiceTraceOrder.length);
  const shown = await rows(page).evaluateAll((els) =>
    els.map((el) => [el.getAttribute("data-span"), Number(el.getAttribute("data-depth"))]));
  expect(shown).toEqual(voiceTraceOrder);

  // a tool call is placed on answer-engine's clock: the answer span's start + its own start_ms
  const tool = voiceTrace.spans.find((s) => s.name === "answer.tool.search_knowledge")!;
  const answer = voiceTrace.spans.find((s) => s.name === "answer")!;
  const start = await row(page, tool.name).locator(".waterfall__bar")
    .evaluate((el) => parseFloat((el as HTMLElement).style.getPropertyValue("--bar-start")));
  expect(start).toBeCloseTo(((answer.start_ms + tool.start_ms) / voiceTrace.total_ms) * 100, 3);

  // per span: ms, ok / error kind, model, tokens, tool calls (counts, page ids), verdict
  await expect(row(page, "answer.compose").locator(".waterfall__num")).toHaveText(`${number.format(6_900)} ms`);
  await expect(fact(row(page, "answer.compose"), "model")).toHaveText("apertus-v1-5-70b");
  await expect(fact(row(page, "answer.compose"), "tokens")).toHaveText(`6820 (6400 → 420)`);
  await expect(fact(row(page, "answer.compose"), "tool_calls")).toHaveText("2: search_knowledge, calculate_cost_share");
  await expect(fact(row(page, tool.name), "pages").locator("code"))
    .toHaveText(["bag:de/franchise", "css_page:de/franchise-wahl"]);
  await expect(fact(row(page, "guardrails"), "verdict")).toHaveText("PASS");
  await expect(row(page, "tts")).toHaveAttribute("data-ok", "false");
  await expect(row(page, "tts").locator(".waterfall__status")).toHaveText("Fehler: unreachable");
  await expect(row(page, "privacy").locator(".waterfall__status")).toHaveText("ok");

  // the turn: verdict, checks, template, tokens of every model call; a failed speech phase leaves the turn ok
  const summary = page.locator(".trace-summary");
  await expect(fact(summary, "verdict")).toHaveText("PASS");
  await expect(fact(summary, "voice")).toHaveText(
    "detected (classifier, 0.91): Speech-in's dialect classifier heard gsw-BS, a validated region");
  await expect(fact(summary, "checks")).toHaveText("alle bestanden");
  await expect(fact(summary, "template")).toHaveText("keine (generierte Antwort)");
  await expect(fact(summary, "tokens")).toHaveText(number.format(1_990 + 6_820 + 920));
  await expect(page.locator("[data-turn-ok]")).toHaveAttribute("data-turn-ok", "true");

  // masked text is shown as text: markup in it is not interpreted
  await expect(fact(row(page, "privacy"), "text")).toHaveText(MASKED_TEXT);
  await expect(page.locator(".trace-turn img")).toHaveCount(0);
  expect(await page.evaluate(() => (window as unknown as { __pwned?: number }).__pwned)).toBeUndefined();

  // the session's turns, newest first, the open one marked
  const links = page.locator(".turn-list__link");
  await expect(links).toHaveCount(sessionTraces.traces.length);
  expect(await links.evaluateAll((as) => as.map((a) => a.getAttribute("data-trace-id"))))
    .toEqual(sessionTraces.traces.map((t) => t.trace_id));
  await expect(page.locator(`.turn-list__link[data-trace-id="${VOICE_TRACE}"]`)).toHaveAttribute("aria-current", "page");

  if (shots) await page.screenshot({ path: join(shots, "trace-waterfall.png"), fullPage: true });

  // open another turn from the list: same page, its waterfall, the address follows; Back returns
  await page.locator(`.turn-list__link[data-trace-id="${BLOCKED_TRACE}"]`).click();
  await expect(page.locator(`.trace-turn[data-trace-id="${BLOCKED_TRACE}"]`)).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`trace_id=${BLOCKED_TRACE}`));
  await expect(page.locator("#turn-title")).toBeFocused();
  await expect(fact(page.locator(".trace-summary"), "template")).toHaveText("MEDICAL_REFER");
  await expect(fact(page.locator(".trace-summary"), "verdict")).toHaveText("MEDICAL_REFER");
  expect(await rows(page).evaluateAll((els) => els.map((el) => el.getAttribute("data-span"))))
    .toEqual(["privacy", "guardrails", "answer", "answer.template"]);
  await expect(fact(row(page, "answer.template"), "template")).toHaveText("MEDICAL_REFER");
  await expect(page.locator(`.turn-list__link[data-trace-id="${BLOCKED_TRACE}"]`)).toHaveAttribute("aria-current", "page");

  await page.goBack();
  await expect(page.locator(`.trace-turn[data-trace-id="${VOICE_TRACE}"]`)).toBeVisible();
  expect(orchestrator.unexpected).toEqual([]);
});

test("a session lists its turns; one opens with the keyboard", async ({ page }) => {
  const orchestrator = fake();
  await orchestrator.install(page);
  await page.goto(`/trace.html?session_id=${SESSION_ID}`);

  const links = page.locator(".turn-list__link");
  await expect(links).toHaveCount(sessionTraces.traces.length);
  await expect(page.getByRole("status")).toHaveText("Einen Turn wählen, um seinen Ablauf zu sehen.");
  for (const [i, t] of sessionTraces.traces.entries()) {
    await expect(links.nth(i)).toHaveAttribute("href", `trace.html?trace_id=${t.trace_id}&session_id=${SESSION_ID}`);
    if (t.template) await expect(links.nth(i)).toContainText(`Vorlage: ${t.template}`);
  }
  if (shots) await page.screenshot({ path: join(shots, "trace-session-list.png"), fullPage: true });

  const voice = page.locator(`.turn-list__link[data-trace-id="${VOICE_TRACE}"]`);
  await voice.focus();
  await page.keyboard.press("Enter");
  await expect(page.locator(`.trace-turn[data-trace-id="${VOICE_TRACE}"]`)).toBeVisible();
  await expect(rows(page)).toHaveCount(voiceTraceOrder.length);
  await expect(voice).toHaveAttribute("aria-current", "page");
  expect(orchestrator.unexpected).toEqual([]);
});

test("an unknown trace says so, in words from the page, not an error string", async ({ page }) => {
  const orchestrator = fake();
  await orchestrator.install(page);
  await page.goto("/trace.html?trace_id=0000000000000000");
  await expect(page.getByRole("alert")).toHaveText("Diesen Turn gibt es nicht (mehr): die Trace-ID ist unbekannt.");
  expect(orchestrator.unexpected).toEqual([]);
});
