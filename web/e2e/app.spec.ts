/** The app's answer card against a faked orchestrator: numbers and sources as in the result, the 144 button for an
 * EMERGENCY, a failed step's message with the input still usable. Sound is off (a setting the app keeps in
 * localStorage): speech is a second call these tests do not cover. */

import { expect, test, type Page } from "@playwright/test";

import { FakeOrchestrator } from "./fake-orchestrator";
import { answerTimedOut, calculatedAnswer, emergencyAnswer, followUpAnswer, template } from "./fixtures";

const SETTINGS_KEY = "css-voicebot.settings";

async function open(page: Page, fake: FakeOrchestrator): Promise<void> {
  await fake.install(page);
  await page.addInitScript(([key, value]) => window.localStorage.setItem(key!, value!),
    [SETTINGS_KEY, JSON.stringify({ talkMode: "ptt", muted: true, locale: null })]);
  await page.goto("/");
  await expect(page.locator("body")).toHaveAttribute("data-state", "idle");
}

const question = (page: Page) => page.getByRole("textbox", { name: "Frage eingeben …" });

async function ask(page: Page, text: string): Promise<void> {
  await question(page).fill(text);
  await question(page).press("Enter");
}

/** Every number as written ("1000", "10", "700"), in order. */
const numbersOf = (text: string): string[] => text.match(/\d+(?:[.,'’]\d+)*/g) ?? [];
const withoutMarkers = (text: string) => text.replace(/\[\d+(?:\s*,\s*\d+)*\]/g, "");

test("the answer card shows exactly the result's numbers and numbered sources", async ({ page }) => {
  const fake = new FakeOrchestrator().answer(calculatedAnswer);
  await open(page, fake);
  await ask(page, "Rechnung 1000 Franken, Franchise 300: wie viel zahle ich?");

  const card = page.locator("article.answer");
  await expect(card).toHaveCount(1);
  const request = fake.turns[0]!;
  const result = calculatedAnswer(request);
  await expect(card).toHaveAttribute("data-label", result.label);

  // the numbers on screen are the result's, no more, no fewer (citation markers aside)
  const shown = await card.locator(".answer__text").evaluate((el) => {
    const copy = el.cloneNode(true) as HTMLElement;
    copy.querySelectorAll("sup.cite").forEach((s) => s.remove());
    return copy.textContent ?? "";
  });
  expect(numbersOf(shown)).toEqual(numbersOf(withoutMarkers(result.display_text)));

  // each [n] marker links to source n of this card
  const cardId = `a-${result.trace_id}`;
  const cited = [...result.display_text.matchAll(/\[(\d+)\]/g)].map((m) => `#${cardId}-src-${m[1]}`);
  await expect(card.locator("sup.cite a")).toHaveCount(cited.length);
  expect(await card.locator("sup.cite a").evaluateAll((as) => as.map((a) => a.getAttribute("href")))).toEqual(cited);

  // the numbered sources: same count, numbers, titles and links, in order
  const sources = card.locator("ol.sources > li");
  await expect(sources).toHaveCount(result.citations.length);
  for (const [i, c] of result.citations.entries()) {
    const item = sources.nth(i);
    await expect(item).toHaveAttribute("value", String(c.n));
    await expect(item).toHaveAttribute("id", `${cardId}-src-${c.n}`);
    await expect(item.getByRole("link")).toHaveText(c.title);
    await expect(item.getByRole("link")).toHaveAttribute("href", c.url);
  }

  // "Details" opens the audit page of this turn, in its conversation
  await expect(card.getByRole("link", { name: "Details" }))
    .toHaveAttribute("href", `trace.html?trace_id=${request.trace_id}&session_id=${request.session_id}`);
  expect(fake.unexpected).toEqual([]);
});

test("an EMERGENCY result shows the 144 call button", async ({ page }) => {
  const fake = new FakeOrchestrator().answer(emergencyAnswer);
  await open(page, fake);
  await ask(page, "Mein Vater hat starke Schmerzen in der Brust und bekommt keine Luft");

  const card = page.locator("article.answer");
  await expect(card).toHaveAttribute("data-tone", "emergency");
  const call = card.getByRole("link", { name: "Notruf 144" });
  await expect(call).toBeVisible();
  await expect(call).toHaveAttribute("href", "tel:144");
  await expect(card.locator(".answer__text")).toHaveText(template("EMERGENCY", "de", { emergency_number: "144" }).display);
  expect(fake.unexpected).toEqual([]);
});

test("a failed step shows its message, and the input still answers the next question", async ({ page }) => {
  const fake = new FakeOrchestrator().answer(answerTimedOut).answer(followUpAnswer);
  await open(page, fake);
  await ask(page, "Rechnung 1000 Franken, Franchise 300: wie viel zahle ich?");

  const cards = page.locator("article.answer");
  const failed = cards.first();
  await expect(failed).toHaveAttribute("data-tone", "failed");
  await expect(failed.locator(".answer__text")).toHaveText(template("service_unavailable", "de").display);
  await expect(failed.getByRole("button", { name: "Nochmal" })).toBeVisible();
  await expect(page.locator("body")).toHaveAttribute("data-state", "idle");

  await expect(question(page)).toBeEditable();
  await ask(page, "Und mit einer Franchise von 500?");
  await expect(cards).toHaveCount(2);
  await expect(cards.nth(1)).toHaveAttribute("data-tone", "normal");
  await expect(cards.nth(1).locator(".answer__text")).toContainText("CHF 550");
  expect(fake.turns.map((t) => t.session_id)).toEqual([fake.turns[0]!.session_id, fake.turns[0]!.session_id]);
  expect(fake.unexpected).toEqual([]);
});

test("a turn that does not finish shows the built-in message, and the input still works", async ({ page }) => {
  const fake = new FakeOrchestrator().fail(null, "internal").answer(followUpAnswer);
  await open(page, fake);
  await ask(page, "Was kostet eine höhere Franchise?");

  const alert = page.getByRole("alert");
  await expect(alert.locator(".answer__text")).toHaveText(template("service_unavailable", "de").display);
  await expect(alert.getByRole("button", { name: "Nochmal" })).toBeVisible();
  await expect(page.locator("body")).toHaveAttribute("data-state", "error");

  await ask(page, "Und mit einer Franchise von 500?");
  await expect(page.locator("article.answer[data-tone=normal]")).toContainText("CHF 550");
  await expect(page.locator("body")).toHaveAttribute("data-state", "idle");
  expect(fake.unexpected).toEqual([]);
});
