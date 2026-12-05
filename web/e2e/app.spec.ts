/** The app ("Hören, Lesen, Fragen") against a faked orchestrator: the sheet shows exactly the result's numbers and
 * numbered sources, the three checks tick in order, EMERGENCY shows the 144 call button and never folds, a failed
 * step shows its message with the input still usable, the dock's review rules, availability, the voice (replay, one
 * voice at a time, muted = no call), sign mode, and the avatar's body language (with a fake avatar module).
 * Sound is off unless a test says otherwise (a setting the app keeps in localStorage). */

import { expect, test, type Page } from "@playwright/test";

import { FakeOrchestrator } from "./fake-orchestrator";
import {
  answerTimedOut, baselTranscript, bernTranscript, billSplitVisual, calculatedAnswer, calculatedWithVisual,
  clarifyAnswer, emergencyAnswer, explainedAnswer,
  followUpAnswer, signVocabulary, spokenAnswer, template, uncitedAnswer, unsureTranscript, voiceAnswer,
} from "./fixtures";

const SETTINGS_KEY = "css-voicebot.settings";

// a fake microphone (a tone) for the voice tests; launch options cannot be set per describe group
test.use({ launchOptions: { args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"] } });

interface Opts {
  muted?: boolean;
  talkMode?: "ptt" | "review";
  locale?: string | null;
  /** "Darstellung": left out = the app's default (the photoreal person, where its files exist) */
  view?: "3d" | "video";
}

async function open(page: Page, fake: FakeOrchestrator, opts: Opts = {}): Promise<void> {
  await fake.install(page);
  const settings = { talkMode: opts.talkMode ?? "ptt", muted: opts.muted ?? true, locale: opts.locale ?? null,
                    ...(opts.view ? { view: opts.view } : {}) };
  await page.addInitScript(([key, value]) => window.localStorage.setItem(key!, value!),
    [SETTINGS_KEY, JSON.stringify(settings)]);
  await page.goto("/");
  await expect(page.locator("body")).toHaveAttribute("data-state", "idle");
}

const question = (page: Page) => page.getByRole("textbox", { name: "Frage eingeben …" });

async function ask(page: Page, text: string): Promise<void> {
  await question(page).fill(text);
  await question(page).press("Enter");
}

/** The sheet of the current turn (earlier ones are folded into <details>). */
const currentSheet = (page: Page) => page.locator("li.turn--current article.answer");

/** Every number as written ("1000", "10", "700"), in order. */
const numbersOf = (text: string): string[] => text.match(/\d+(?:[.,'’]\d+)*/g) ?? [];
const withoutMarkers = (text: string) => text.replace(/\[\d+(?:\s*,\s*\d+)*\]/g, "");

test("the sheet shows exactly the result's numbers and numbered sources", async ({ page }) => {
  const fake = new FakeOrchestrator().answer(calculatedAnswer);
  await open(page, fake);
  await ask(page, "Rechnung 1000 Franken, Franchise 300: wie viel zahle ich?");

  const card = page.locator("article.answer");
  await expect(card).toHaveCount(1);
  const request = fake.turns[0]!;
  const result = calculatedAnswer(request);
  await expect(card).toHaveAttribute("data-label", result.label);
  await expect(card.locator(".sheet__question")).toHaveText("Rechnung 1000 Franken, Franchise 300: wie viel zahle ich?");

  // the numbers on screen are the result's, no more, no fewer (citation markers aside)
  const shown = await card.locator(".answer__text").evaluate((el) => {
    const copy = el.cloneNode(true) as HTMLElement;
    copy.querySelectorAll(".cite, .peek").forEach((s) => s.remove());
    return copy.textContent ?? "";
  });
  expect(numbersOf(shown)).toEqual(numbersOf(withoutMarkers(result.display_text)));

  // each [n] marker links to source n of this sheet
  const cardId = `a-${result.trace_id}`;
  const cited = [...result.display_text.matchAll(/\[(\d+)\]/g)].map((m) => `#${cardId}-src-${m[1]}`);
  await expect(card.locator("a.cite")).toHaveCount(cited.length);
  expect(await card.locator("a.cite").evaluateAll((as) => as.map((a) => a.getAttribute("href")))).toEqual(cited);

  // the numbered sources: same count, numbers, titles and links, in order; each row is one link
  const sources = card.locator("ol.sources > li");
  await expect(sources).toHaveCount(result.citations.length);
  for (const [i, c] of result.citations.entries()) {
    const item = sources.nth(i);
    await expect(item).toHaveAttribute("value", String(c.n));
    await expect(item).toHaveAttribute("id", `${cardId}-src-${c.n}`);
    await expect(item.getByRole("link")).toContainText(c.title);
    await expect(item.getByRole("link")).toHaveAttribute("href", c.url);
  }

  // the record line: sources and the time the answer took
  await expect(card.locator(".sheet__record")).toHaveText("2 Quellen · Antwort nach 10,7 s");

  // "Details" opens the audit page of this turn, in its conversation
  await expect(card.getByRole("link", { name: "Details" }))
    .toHaveAttribute("href", `trace.html?trace_id=${request.trace_id}&session_id=${request.session_id}`);
  expect(fake.unexpected).toEqual([]);
});

test.describe("the visual (a chart or slides, extra_generation)", () => {
  test("offered with the answer, it is asked for after the text is shown and drawn under it", async ({ page }) => {
    let release!: () => void;
    const fake = new FakeOrchestrator().answer(calculatedWithVisual)
      .visual({ ok: true, visual: billSplitVisual, form: "donut", until: new Promise((r) => { release = r; }) });
    await open(page, fake);
    await ask(page, "Rechnung 1000 Franken, Franchise 300: wie viel zahle ich?");

    const sheet = currentSheet(page);
    await expect(sheet.locator(".answer__text")).toBeVisible();  // the answer does not wait for the picture
    const slot = sheet.locator(".answer__visual");
    await expect(slot).toHaveAttribute("aria-busy", "true");
    await expect(slot).toHaveText("Grafik wird vorbereitet …");
    expect(fake.visuals).toEqual([{ trace_id: fake.turns[0]!.trace_id, session_id: fake.turns[0]!.session_id }]);

    release();
    await expect(slot.locator("figure.vg")).toBeVisible();
    await expect(slot).not.toHaveAttribute("aria-busy", /.*/);
    await expect(slot).toHaveAttribute("aria-label", "Veranschaulichung zur Antwort");
    await expect(slot.locator(".vg-title")).toHaveText((billSplitVisual as { title: string }).title);
    // its place: after the text, before the next step and the sources
    const order = await sheet.locator(".sheet__body > *").evaluateAll((els) => els.map((e) => e.className));
    const at = (cls: string) => order.findIndex((c) => c.split(" ").includes(cls));
    expect(at("answer__text")).toBeLessThan(at("answer__visual"));
    expect(at("answer__visual")).toBeLessThan(at("sheet__sources"));
    expect(fake.unexpected).toEqual([]);
  });

  for (const [what, reply] of [
    ["none was made", { ok: false, reason: "rejected_by_review" }],
    ["the JSON is refused by the renderer", { ok: true, visual: { kind: "chart", title: "kaputt" }, form: "donut" }],
  ] as const) {
    test(`the placeholder goes without a word when ${what}`, async ({ page }) => {
      const fake = new FakeOrchestrator().answer(calculatedWithVisual).visual(reply);
      await open(page, fake);
      await ask(page, "Rechnung 1000 Franken, Franchise 300: wie viel zahle ich?");
      const sheet = currentSheet(page);
      await expect(sheet.locator(".answer__text")).toBeVisible();
      await expect.poll(() => fake.visuals.length).toBe(1);
      await expect(sheet.locator(".answer__visual")).toHaveCount(0);
      await expect(sheet.locator(".answer__text")).toBeVisible();
      await expect(page.getByRole("alert")).toHaveCount(0);
      expect(fake.unexpected).toEqual([]);
    });
  }

  test("no offer, no request", async ({ page }) => {
    const fake = new FakeOrchestrator().answer(calculatedAnswer);
    await open(page, fake);
    await ask(page, "Rechnung 1000 Franken, Franchise 300: wie viel zahle ich?");
    await expect(currentSheet(page).locator(".answer__text")).toBeVisible();
    await expect(currentSheet(page).locator(".answer__visual")).toHaveCount(0);
    expect(fake.visuals).toEqual([]);
  });
});

test("the three checks tick in order while the turn runs", async ({ page }) => {
  const fake = new FakeOrchestrator().answer(calculatedAnswer);
  await page.addInitScript(() => {
    const log: string[] = [];
    (window as unknown as { __stages: string[] }).__stages = log;
    new MutationObserver((records) => {
      for (const r of records) {
        const el = r.target as HTMLElement;
        if (r.type === "attributes" && el.dataset.stage) log.push(`${el.dataset.stage}:${el.dataset.status}`);
      }
    }).observe(document, { subtree: true, attributes: true, attributeFilter: ["data-status"] });
  });
  await open(page, fake);
  await ask(page, "Rechnung 1000 Franken, Franchise 300: wie viel zahle ich?");
  await expect(page.locator("article.answer .answer__text")).toBeVisible();
  const log = await page.evaluate(() => (window as unknown as { __stages: string[] }).__stages);
  expect(log).toEqual([
    "privacy:run",
    "privacy:done", "guard:run",
    "guard:done", "answer:run",
    "answer:done",
  ]);
});

test("a turn in progress shows its question, three rows and Abbrechen; cancelling folds it, the next is answered",
  async ({ page }) => {
    const fake = new FakeOrchestrator().hang().answer(followUpAnswer);
    await open(page, fake);
    await ask(page, "Was kostet eine höhere Franchise?");

    const pending = page.locator("article.answer[data-tone=pending]");
    await expect(pending.locator(".sheet__question")).toHaveText("Was kostet eine höhere Franchise?");
    await expect(pending.locator(".stages__row")).toHaveCount(3);
    await expect(page.locator("body")).toHaveAttribute("data-state", "sending");
    await pending.getByRole("button", { name: "Abbrechen" }).click();

    await expect(page.locator("body")).toHaveAttribute("data-state", "idle");
    await expect(page.locator(".fold--flat")).toContainText("abgebrochen");
    await ask(page, "Und mit einer Franchise von 500?");
    await expect(currentSheet(page)).toHaveAttribute("data-tone", "normal");
    await expect(currentSheet(page).locator(".answer__text")).toContainText("CHF 550");
    expect(fake.unexpected).toEqual([]);
  });

test("an EMERGENCY result shows the 144 call button first, and the sheet does not fold", async ({ page }) => {
  const fake = new FakeOrchestrator().answer(emergencyAnswer).answer(followUpAnswer);
  await open(page, fake);
  await ask(page, "Mein Vater hat starke Schmerzen in der Brust und bekommt keine Luft");

  const card = page.locator("article.answer").first();
  await expect(card).toHaveAttribute("data-tone", "emergency");
  await expect(card).toHaveAttribute("role", "alert");
  const call = card.getByRole("link", { name: "Notruf 144" });
  await expect(call).toBeVisible();
  await expect(call).toHaveAttribute("href", "tel:144");
  // the call button is the first thing after the question
  await expect(card.locator(".sheet__body > *").first()).toHaveClass(/sheet__call/);
  await expect(card.locator(".answer__text")).toHaveText(template("EMERGENCY", "de", { emergency_number: "144" }).display);

  // a next question: the emergency sheet stays open, its call button reachable
  await ask(page, "Und mit einer Franchise von 500?");
  await expect(currentSheet(page)).toContainText("CHF 550");
  await expect(page.locator("details.fold")).toHaveCount(0);
  await expect(call).toBeVisible();
  expect(fake.unexpected).toEqual([]);
});

test("a failed step shows its message, and the input still answers the next question", async ({ page }) => {
  const fake = new FakeOrchestrator().answer(answerTimedOut).answer(followUpAnswer);
  await open(page, fake);
  await ask(page, "Rechnung 1000 Franken, Franchise 300: wie viel zahle ich?");

  const cards = page.locator("article.answer");
  const failed = cards.first();
  await expect(failed).toHaveAttribute("data-tone", "failed");
  await expect(failed).toHaveAttribute("role", "alert");
  await expect(failed.locator(".answer__text")).toHaveText(template("service_unavailable", "de").display);
  await expect(failed.getByRole("button", { name: "Nochmal" })).toBeVisible();
  // a reviewed text cites nothing: no trust line, no sources
  await expect(failed.locator(".sheet__trust, .sheet__sources")).toHaveCount(0);
  await expect(page.locator("body")).toHaveAttribute("data-state", "idle");

  await expect(question(page)).toBeEditable();
  await ask(page, "Und mit einer Franchise von 500?");
  await expect(cards).toHaveCount(2);
  await expect(currentSheet(page)).toHaveAttribute("data-tone", "normal");
  await expect(currentSheet(page).locator(".answer__text")).toContainText("CHF 550");
  // the failed sheet folded into one row that keeps its tone in words; opening it shows it again
  const row = page.locator("details.fold").first();
  await expect(row).toHaveAttribute("data-tone", "failed");
  await expect(row.locator("summary")).toContainText("Etwas hat nicht geklappt");
  await row.locator("summary").click();
  await expect(failed.getByRole("button", { name: "Nochmal" })).toBeVisible();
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

// --- sources ------------------------------------------------------------------------------------------------

test("sources: trust line, a peek per marker, rows with host and count; no citation is said", async ({ page }) => {
  const fake = new FakeOrchestrator().answer(explainedAnswer).answer(uncitedAnswer);
  await open(page, fake);
  await ask(page, "Was ist eine Franchise?");

  const card = currentSheet(page);
  const result = explainedAnswer(fake.turns[0]!);
  await expect(card.locator(".sheet__trust")).toHaveText("Belegt mit 2 Quellen: BAG, CSS");
  // each marker's peek shows its source's title
  const markers = card.locator("a.cite");
  await expect(markers).toHaveCount(3);
  for (const i of [0, 2]) {
    const marker = markers.nth(i);
    const n = Number(await marker.textContent());
    await marker.hover();
    await expect(card.locator(".peek")).toBeVisible();
    await expect(card.locator(".peek .peek__title")).toHaveText(result.citations.find((c) => c.n === n)!.title);
  }
  await expect(markers.first()).toHaveAttribute("aria-label", `Quelle 1: ${result.citations[0]!.title}`);
  // a source row: host, how often it is cited
  const first = card.locator("ol.sources > li").first();
  await expect(first.locator(".source__meta")).toHaveText("BAG · Kostenbeteiligung · bag.admin.ch");
  await expect(first.locator(".source__count")).toHaveText("2 Stellen");
  await expect(card.locator("ol.sources > li").nth(1).locator(".source__count")).toHaveText("1 Stelle");
  // hovering a row lights its markers
  await first.getByRole("link").hover();
  await expect(card.locator("a.cite.is-lit")).toHaveCount(2);
  // a tap on a marker marks its row
  await markers.nth(2).click();
  await expect(card.locator("ol.sources > li").nth(1)).toHaveClass(/is-marked/);
  // the uncertainty block and the record line
  await expect(card.locator(".sheet__unsure")).toContainText("Das weiss ich nicht sicher");
  await expect(card.locator(".sheet__record")).toHaveText("Persönliche Angaben entfernt · 2 Quellen · Antwort nach 10,7 s");

  await ask(page, "Hallo");
  await expect(currentSheet(page).locator(".sheet__trust")).toHaveText("Ohne Quellenangabe");
  // the folded row counts its sources
  await expect(page.locator("details.fold summary")).toContainText("2 Quellen");
  expect(fake.unexpected).toEqual([]);
});

// --- the dock -----------------------------------------------------------------------------------------------

test("a CLARIFY result puts the focus in the field", async ({ page }) => {
  const fake = new FakeOrchestrator().answer(clarifyAnswer);
  await open(page, fake);
  await question(page).fill("Franchise");
  await page.getByRole("button", { name: "Frage senden" }).click();
  const card = currentSheet(page);
  await expect(card).toHaveAttribute("data-tone", "clarify");
  await expect(card.locator(".sheet__sources")).toHaveCount(0);
  await expect(question(page)).toBeFocused();
  expect(fake.unexpected).toEqual([]);
});

test("one filled button at a time: Mikrofon when the field is empty, Frage senden when there is text", async ({ page }) => {
  const fake = new FakeOrchestrator();
  await open(page, fake);
  const filled = page.locator(".dock .is-filled");
  await expect(filled).toHaveCount(1);
  await expect(filled).toHaveAccessibleName("Mikrofon");
  await question(page).fill("Was ist eine Franchise?");
  await expect(filled).toHaveCount(1);
  await expect(filled).toHaveAccessibleName("Frage senden");
  expect(fake.unexpected).toEqual([]);
});

test("features.voice false disables the mic, with the reviewed text", async ({ page }) => {
  const fake = new FakeOrchestrator().config({ voice: false });
  await open(page, fake);
  await expect(page.getByRole("button", { name: "Mikrofon" })).toBeDisabled();
  const reason = template("speech_in_unavailable", "de").display;
  await expect(page.locator(".empty__down")).toHaveText(reason);
  await expect(page.locator(".dock__avail")).toHaveText(reason);
  expect(fake.unexpected).toEqual([]);
});

test.describe("voice in", () => {
  test.use({ permissions: ["microphone"] });

  test("a transcript with amounts to read back goes to review, also in push-to-talk mode", async ({ page }) => {
    const fake = new FakeOrchestrator().transcript(baselTranscript()).answer(calculatedAnswer);
    await open(page, fake, { talkMode: "ptt", locale: "gsw-BS" });
    const mic = page.getByRole("button", { name: "Mikrofon" });
    await mic.hover();
    await page.mouse.down();
    await expect(page.locator("body")).toHaveAttribute("data-state", "recording");
    await expect(page.locator(".dock__rec")).toBeVisible();
    await page.waitForTimeout(800);
    await page.mouse.up();

    await expect(page.locator("body")).toHaveAttribute("data-state", "review");
    const tr = baselTranscript();
    await expect(question(page)).toHaveValue(tr.text);
    // badges: the amounts, the unsure one with its icon; who was heard
    const badges = page.locator(".dock__badge");
    await expect(badges).toHaveText(["Franchise 300 Franken", "Rechnung 1000 Franken"]);
    await expect(badges.nth(1).locator("svg")).toHaveCount(1);
    await expect(page.locator(".dock__heard .dialect__text")).toHaveText("Baseldytsch gewählt");
    // unsure words: two underline styles
    await expect(page.locator(".flag--low")).toHaveText(["Rechnung"]);
    await expect(page.locator(".flag--check")).toHaveText(["ist"]);
    // a tap on a badge selects its text in the field
    await badges.nth(1).click();
    const selected = await question(page).evaluate((el: HTMLTextAreaElement) =>
      el.value.slice(el.selectionStart, el.selectionEnd));
    expect(selected).toBe("1000 Franken");
    // one filled button: Frage senden
    await expect(page.locator(".dock .is-filled")).toHaveAccessibleName("Frage senden");
    await page.getByRole("button", { name: "Frage senden" }).click();
    await expect(currentSheet(page)).toHaveAttribute("data-tone", "normal");
    expect(fake.turns[0]!.input_mode).toBe("voice");
    expect(fake.turns[0]!.trace_id).toBe(tr.trace_id);
    expect(fake.unexpected).toEqual([]);
  });
});

// --- the dialect widget ---------------------------------------------------------------------------------------

test.describe("the dialect widget", () => {
  test.use({ permissions: ["microphone"] });

  /** One recording in review mode: tap, a moment of the fake microphone's tone, tap again. */
  async function record(page: Page): Promise<void> {
    const mic = page.getByRole("button", { name: "Mikrofon" });
    await mic.click();
    await expect(page.locator("body")).toHaveAttribute("data-state", "recording");
    await page.waitForTimeout(700);
    await mic.click();
    await expect(page.locator("body")).toHaveAttribute("data-state", "review");
  }

  const reviewChip = (page: Page) => page.locator(".dock__heard").getByRole("button", { name: /Mundart ändern/ });
  const sheetChip = (page: Page) => currentSheet(page).getByRole("button", { name: /Mundart ändern/ });

  test("a region read from the words: 'Bärndütsch erkannt' in review and on the sheet, sent as the turn's hint",
    async ({ page }) => {
      const fake = new FakeOrchestrator().transcript(bernTranscript()).answer(voiceAnswer);
      await open(page, fake, { talkMode: "review" });
      await record(page);
      // no hint went to Speech-in: "Automatisch"
      expect(fake.transcribes[0]!.dialect).toBeUndefined();
      await expect(reviewChip(page)).toHaveAccessibleName("Bärndütsch erkannt (sicher), Mundart ändern");
      await expect(reviewChip(page)).toHaveAttribute("aria-haspopup", "menu");
      await expect(page.locator(".dock__heard .dialect__meter")).toHaveAttribute("data-level", "3");
      // the voice chip says what Automatisch found
      await expect(page.locator(".voice__chip")).toContainText("Automatisch (Bern)");
      await page.getByRole("button", { name: "Frage senden" }).click();
      await expect(currentSheet(page)).toHaveAttribute("data-tone", "normal");
      expect(fake.turns[0]).toMatchObject({ input_mode: "voice", locale: "gsw-BE",
                                            dialect: { locale: "gsw-BE", confidence: 0.88, source: "text" } });
      await expect(sheetChip(page)).toContainText("Bärndütsch erkannt");
      expect(fake.unexpected).toEqual([]);
    });

  test("region unknown: 'Schweizerdeutsch – Region?' with Speech-in's suggestion preselected", async ({ page }) => {
    const fake = new FakeOrchestrator().transcript(unsureTranscript()).answer(voiceAnswer);
    await open(page, fake, { talkMode: "review" });
    await record(page);
    await expect(reviewChip(page)).toContainText("Schweizerdeutsch – Region?");
    await reviewChip(page).click();
    const menu = page.getByRole("menu", { name: "Mundart für die Antwort" });
    await expect(menu).toBeVisible();
    const checked = menu.getByRole("menuitemradio", { checked: true });
    await expect(checked).toHaveCount(1);
    await expect(checked).toContainText("Bärndütsch");
    await expect(checked).toContainText("Vorschlag");
    await expect(checked).toBeFocused();
    // the menu offers Hochdeutsch and every region, never bare `gsw`
    await expect(menu.getByRole("menuitemradio")).toHaveCount(9);
    await expect(menu.getByRole("menuitemradio").first()).toHaveText("Hochdeutsch");
    // left alone, the turn goes out as Speech-in said: region unknown (the suggestion is never the voice)
    await page.keyboard.press("Escape");
    await expect(menu).toBeHidden();
    await expect(reviewChip(page)).toBeFocused();
    await page.getByRole("button", { name: "Frage senden" }).click();
    await expect(currentSheet(page)).toHaveAttribute("data-tone", "normal");
    expect(fake.turns[0]).toMatchObject({ locale: "gsw", dialect: { locale: "gsw", source: "none" } });
    expect(fake.unexpected).toEqual([]);
  });

  test("a correction on the sheet re-speaks the answer in that dialect and holds for the next turn",
    async ({ page }) => {
      const fake = new FakeOrchestrator()
        .transcript(bernTranscript()).answer(voiceAnswer).speech({ hold: true })
        .speech({ hold: true })                                    // the respoken answer
        .transcript(unsureTranscript()).answer(voiceAnswer).speech({ hold: true })
        .answer(calculatedAnswer).speech({ hold: true });          // a typed turn
      await open(page, fake, { talkMode: "ptt", muted: false });
      const mic = page.getByRole("button", { name: "Mikrofon" });
      const talk = async () => {
        await mic.hover();
        await page.mouse.down();
        await expect(page.locator("body")).toHaveAttribute("data-state", "recording");
        await page.waitForTimeout(700);
        await page.mouse.up();
      };
      await talk();  // push-to-talk: sent at once, the widget is on the sheet
      await expect(sheetChip(page)).toContainText("Bärndütsch erkannt");
      await expect.poll(() => fake.speeches.length).toBe(1);
      expect(fake.speeches[0]!.locale).toBe("gsw-BE");

      await sheetChip(page).click();
      await page.getByRole("menuitemradio", { name: /Baseldytsch/ }).click();
      await expect(sheetChip(page)).toContainText("Baseldytsch gewählt");
      await expect(sheetChip(page)).toBeFocused();
      const first = voiceAnswer(fake.turns[0]!);
      await currentSheet(page).getByRole("button", { name: "Auf Baseldytsch anhören" }).click();
      await expect.poll(() => fake.respeaks.length).toBe(1);
      expect(fake.respeaks[0]).toMatchObject({ text: first.speech_text_standard, locale: "gsw-BS",
                                               session_id: first.session_id });
      await expect.poll(() => fake.speeches.length).toBe(2);
      expect(fake.speeches[1]).toMatchObject({ locale: "gsw-BS", trace_id: "respeak1".padEnd(32, "0"),
                                               text: `[gsw-BS] ${first.speech_text_standard}` });
      // the choice is the session's dialect: kept, sent to Speech-in as the hint, and the next turn's locale
      const stored = await page.evaluate((key) => JSON.parse(window.localStorage.getItem(key) ?? "{}"), SETTINGS_KEY);
      expect(stored.locale).toBe("gsw-BS");
      await expect(page.locator(".voice__chip")).toContainText("Basel");
      await talk();
      await expect.poll(() => fake.turns.length).toBe(2);
      expect(fake.transcribes[1]!.dialect).toBe("gsw-BS");
      expect(fake.turns[1]).toMatchObject({ locale: "gsw-BS", dialect: { locale: "gsw-BS", source: "picker" } });
      await expect(sheetChip(page)).toContainText("Baseldytsch gewählt");
      await expect.poll(() => fake.speeches.length).toBe(3);
      expect(fake.speeches[2]!.locale).toBe("gsw-BS");

      // a typed turn: no widget, only a quiet note of the picked dialect
      await ask(page, "Und mit einer Franchise von 500?");
      await expect.poll(() => fake.turns.length).toBe(3);
      await expect(currentSheet(page).locator(".sheet__dialect-note")).toHaveText("Mundart: Baseldytsch");
      await expect(currentSheet(page).locator(".dialect")).toHaveCount(0);
      expect(fake.unexpected).toEqual([]);
    });

  test("keyboard only: open, move, choose and send without a pointer", async ({ page }) => {
    const fake = new FakeOrchestrator().transcript(unsureTranscript()).answer(voiceAnswer);
    await open(page, fake, { talkMode: "review" });
    await record(page);
    await expect(question(page)).toBeFocused();
    await page.keyboard.press("Shift+Tab");
    await expect(reviewChip(page)).toBeFocused();
    await page.keyboard.press("Enter");
    const menu = page.getByRole("menu");
    await expect(menu.getByRole("menuitemradio", { name: /Bärndütsch/ })).toBeFocused();
    await page.keyboard.press("Home");
    await expect(menu.getByRole("menuitemradio", { name: "Hochdeutsch" })).toBeFocused();
    await page.keyboard.press("ArrowDown");
    await expect(menu.getByRole("menuitemradio", { name: /Baseldytsch/ })).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(menu).toBeHidden();
    await expect(reviewChip(page)).toBeFocused();
    await expect(reviewChip(page)).toContainText("Baseldytsch gewählt");
    // reopened with ArrowDown: the choice is checked; Escape goes back to the button
    await page.keyboard.press("ArrowDown");
    await expect(menu.getByRole("menuitemradio", { checked: true })).toContainText("Baseldytsch");
    await page.keyboard.press("Escape");
    await expect(reviewChip(page)).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(question(page)).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(currentSheet(page)).toHaveAttribute("data-tone", "normal");
    expect(fake.turns[0]).toMatchObject({ locale: "gsw-BS", dialect: { locale: "gsw-BS", confidence: 1, source: "user" } });
    expect(fake.unexpected).toEqual([]);
  });
});

// --- sound --------------------------------------------------------------------------------------------------

test("Hören says which variety will speak: Hochdeutsch instead of the chosen Basel", async ({ page }) => {
  const fake = new FakeOrchestrator().answer(spokenAnswer).speech({ hold: true });
  await open(page, fake, { muted: false, locale: "gsw-BS" });
  await ask(page, "Franchise 300, Rechnung 1000: was zahle ich?");
  await expect(page.locator(".hoeren__spoken"))
    .toHaveText("Gesprochen auf Hochdeutsch statt Mundart (Basel) · 2 Quellen in der Antwort");
  await expect(page.locator(".hoeren__status")).toHaveText("Stimme wird vorbereitet …");
  await expect(currentSheet(page).getByRole("button", { name: "Stopp" })).toBeVisible();
  expect(fake.speeches).toHaveLength(1);
  expect(fake.speeches[0]!.locale).toBe("de-CH");
  expect(fake.unexpected).toEqual([]);
});

test("Antwort anhören on a folded sheet speaks that sheet again; a second one stops the first", async ({ page }) => {
  const fake = new FakeOrchestrator()
    .answer(calculatedAnswer).speech({ fail: true })  // first answer: tts-api down
    .answer(followUpAnswer).speech({ fail: true })
    .speech({ hold: true })                           // the replay of the folded sheet
    .speech({ hold: true });                          // the replay of the current one
  await open(page, fake, { muted: false });
  await ask(page, "Rechnung 1000 Franken, Franchise 300: wie viel zahle ich?");
  await expect(page.locator(".hoeren__notice")).toHaveText(template("tts_unavailable", "de").display);
  await expect(page.locator(".hoeren__spoken")).toHaveText("Antwort als Text");
  await ask(page, "Und mit einer Franchise von 500?");
  await expect(currentSheet(page)).toContainText("CHF 550");
  await expect.poll(() => fake.speeches.length).toBe(2);

  const aborted: string[] = [];
  page.on("requestfailed", (r) => r.url().endsWith("/api/v1/speech") && aborted.push(r.url()));
  const folded = page.locator("details.fold").first();
  await folded.locator("summary").click();
  await folded.getByRole("button", { name: "Antwort anhören" }).click();
  await expect.poll(() => fake.speeches.length).toBe(3);
  const first = calculatedAnswer(fake.turns[0]!);
  expect(fake.speeches[2]).toMatchObject({
    text: "Bei einer Rechnung von CHF 1000 und einer Franchise von CHF 300 zahlen Sie CHF 370. Davon sind CHF 300 "
      + "Franchise und CHF 70 Selbstbehalt (10 % der restlichen CHF 700). Der Selbstbehalt ist pro Jahr auf CHF 700 begrenzt.",
    locale: first.speech_locale_used, style: first.style, trace_id: first.trace_id,
  });
  await expect(folded.getByRole("button", { name: "Stopp" })).toBeVisible();

  await currentSheet(page).getByRole("button", { name: "Antwort anhören" }).click();
  await expect.poll(() => fake.speeches.length).toBe(4);
  await expect.poll(() => aborted.length).toBe(1);
  await expect(folded.getByRole("button", { name: "Antwort anhören" })).toBeVisible();
  expect(fake.speeches[3]!.trace_id).toBe(fake.turns[1]!.trace_id);
  expect(fake.unexpected).toEqual([]);
});

test("a muted app makes no speech call", async ({ page }) => {
  const fake = new FakeOrchestrator().answer(calculatedAnswer);
  await open(page, fake, { muted: true });
  await ask(page, "Rechnung 1000 Franken, Franchise 300: wie viel zahle ich?");
  await expect(currentSheet(page)).toHaveAttribute("data-tone", "normal");
  await expect(currentSheet(page).getByRole("button", { name: "Antwort anhören" })).toBeDisabled();
  await expect(page.locator(".hoeren__spoken")).toHaveText("Antwort als Text");
  expect(fake.speeches).toHaveLength(0);
  expect(fake.unexpected).toEqual([]);
});

// --- sign language ------------------------------------------------------------------------------------------

test("a confirmed signed sentence becomes a sheet with its glosses, answered as text only", async ({ page }) => {
  const fake = new FakeOrchestrator().answer(followUpAnswer);
  // the voice orb, also where the .glb files exist: a 3D avatar would sign the answer and the pane step aside
  // (the 3D case is tested below with a fake avatar)
  await page.route((url) => url.pathname.startsWith("/avatars/"), (route) => route.fulfill({ status: 404 }));
  await open(page, fake, { muted: false });
  await page.getByRole("button", { name: "Gebärden" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("heading", { name: "Gebärden (DSGS)" })).toBeVisible();
  await expect(dialog).toContainText("Es werden nur Bewegungspunkte übertragen, kein Video.");

  await page.evaluate(() => window.dispatchEvent(new CustomEvent("sign-confirmed", {
    detail: { text: "Was ist eine Franchise?", glosses: ["WAS", "FRANCHISE"], locale: "sgg-CH", edited: true } })));
  const card = currentSheet(page);
  await expect(card).toContainText("CHF 550");
  await expect(card.locator(".sheet__via")).toHaveText("gebärdet");
  await expect(card.locator(".sheet__glosses")).toHaveText("Gebärden: WAS · FRANCHISE · korrigiert");
  await expect(card.getByRole("button", { name: "Antwort anhören" })).toHaveCount(0);
  expect(fake.turns[0]!.input_mode).toBe("sign");
  // from 64em sign mode stays open across turns
  await expect(dialog).toBeVisible();
  expect(fake.speeches).toHaveLength(0);

  // Esc ends sign mode, the focus goes back to the Gebärden button
  await dialog.getByRole("button", { name: "Gebärden schliessen" }).focus();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("button", { name: "Gebärden" })).toBeFocused();
  expect(fake.unexpected).toEqual([]);
});

test("tapped signs are composed into a sentence to confirm", async ({ page }) => {
  const fake = new FakeOrchestrator().vocabulary(signVocabulary)
    .compose({ locale: "sgg-CH", glosses: ["WAS", "FRANCHISE"], text_de: "Was ist eine Franchise?",
               composer: "rules", warnings: [] })
    .answer(followUpAnswer);
  await open(page, fake);
  await page.getByRole("button", { name: "Gebärden" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByText("Diese Gebärden kenne ich").click();
  await expect(dialog.locator(".sign__sign")).toHaveCount(4);  // signs only: letters and digits are spelled
  await expect(dialog.locator('.sign__sign[data-gloss="PRAEMIE"]')).toContainText("noch nicht trainiert");
  await dialog.locator('.sign__sign[data-gloss="WAS"]').click();
  await dialog.locator('.sign__sign[data-gloss="FRANCHISE"]').click();
  await dialog.getByRole("button", { name: "Satz bilden" }).click();
  await expect(dialog.locator(".sign__confirm-text")).toHaveValue("Was ist eine Franchise?");
  expect(fake.composes).toEqual([{ glosses: ["WAS", "FRANCHISE"] }]);

  await dialog.getByRole("button", { name: "Stimmt so" }).click();
  await expect(currentSheet(page).locator(".sheet__glosses")).toHaveText("Gebärden: WAS · FRANCHISE");
  expect(fake.unexpected).toEqual([]);
});

// --- the avatar ---------------------------------------------------------------------------------------------

/** A stand-in for avatar/web/avatar.js (the .glb files are not in this checkout): it records every call. */
const FAKE_AVATAR = `
const calls = (window.__avatarCalls = []);
export const BEAT_BEHAVIOURS = new Set();
export const NOD_BEHAVIOURS = new Set();
export function pcmToAudioBuffer() { return { duration: 0.5 }; }
export function spreadWords() { return { words: [], wtimes: [], wdurations: [] }; }
export async function createAvatar(el, opts) {
  let character = opts.character;
  calls.push(["create", { character, ids: Object.keys(opts.characters), fx: opts.fx, lipsync: opts.lipsync }]);
  return {
    get character() { return character; },
    async show(id) { character = id; calls.push(["show", id]); },
    listen() { calls.push(["listen"]); },
    think() { calls.push(["think"]); },
    wave() { calls.push(["wave"]); },
    // sign() lasts until stop() or the test's window.__endSign()
    stop() { window.__endSign?.(); },
    sign(o) { calls.push(["sign", o.text]); return new Promise((r) => { window.__endSign = () => { window.__endSign = null; r(); }; }); },
    dispose() {},
    async speak(s) { calls.push(["speak", { style: s.style, lang: s.lang, words: s.words }]); },
  };
}
`;

async function withFakeAvatar(page: Page): Promise<void> {
  await page.route((url) => /^\/avatars\/(female|male)\.glb$/.test(url.pathname),
    (route) => route.fulfill({ status: 200, headers: { "Content-Type": "model/gltf-binary" }, body: "" }));
  await page.route((url) => url.pathname.endsWith("/avatar/web/avatar.js"),
    (route) => route.fulfill({ status: 200, headers: { "Content-Type": "text/javascript" }, body: FAKE_AVATAR }));
}

type Call = [string, Record<string, unknown> | string | undefined];

test("the avatar gets each answer's style and label; Figur Mann shows m and speaks male", async ({ page }) => {
  const timed = { audio_b64: "", sample_rate: 16000, duration_ms: 500, words: ["Bitte"], wtimes: [0], wdurations: [300] };
  // a spoken answer of more than 40 words
  const long = (req: Parameters<typeof calculatedAnswer>[0]) => ({ ...calculatedAnswer(req), speech_text:
    "Bei einer Rechnung von tausend Franken und einer Franchise von dreihundert Franken zahlen Sie zuerst die ganze "
    + "Franchise selbst. Von den restlichen siebenhundert Franken zahlen Sie zehn Prozent Selbstbehalt, also "
    + "siebzig Franken. Zusammen sind das dreihundertsiebzig Franken, den Rest übernimmt die Krankenkasse für Sie." });
  const fake = new FakeOrchestrator()
    .answer(emergencyAnswer).speech({ timed })
    .answer(long).speech({ timed })
    .speech({ timed });
  await withFakeAvatar(page);
  await open(page, fake, { muted: false, view: "3d" });
  const calls = () => page.evaluate(() => (window as unknown as { __avatarCalls?: Call[] }).__avatarCalls ?? []);
  await expect.poll(async () => (await calls()).map((c) => c[0])).toContain("wave");
  await expect(page.locator(".hoeren")).toHaveAttribute("data-figure", "3d");
  expect((await calls())[0]).toEqual(["create", { character: "f", ids: ["f", "m"], fx: true, lipsync: "letters" }]);

  await ask(page, "Mein Vater hat starke Schmerzen in der Brust");
  await expect.poll(async () => (await calls()).filter((c) => c[0] === "speak").length).toBe(1);
  await ask(page, "Rechnung 1000 Franken, Franchise 300: wie viel zahle ich?");
  await expect.poll(async () => (await calls()).filter((c) => c[0] === "speak").length).toBe(2);
  const speaks = (await calls()).filter((c) => c[0] === "speak").map((c) => (c[1] as { style: Record<string, unknown> }).style);
  const emergency = emergencyAnswer(fake.turns[0]!);
  const calculated = calculatedAnswer(fake.turns[1]!);
  expect(speaks[0]).toMatchObject({ mood: emergency.style.avatar.mood, gesture: emergency.style.avatar.gesture,
                                    behaviour: "EMERGENCY", serious: true, after: "😐" });
  expect(speaks[1]).toMatchObject({ mood: calculated.style.avatar.mood, gesture: calculated.style.avatar.gesture,
                                    behaviour: "CALCULATE", serious: false });
  // a long spoken answer (more than 40 words) gets a second gesture halfway
  expect(speaks[1]).toHaveProperty("later", "side");
  expect(speaks[0]).not.toHaveProperty("later");
  // the voice of both answers: the female figure
  expect(fake.speeches.map((s) => s.gender)).toEqual(["female", "female"]);

  // Figur: Mann
  await page.locator(".voice__chip").click();
  await page.getByRole("radio", { name: "Mann" }).check();
  await expect.poll(async () => (await calls()).filter((c) => c[0] === "show")).toEqual([["show", "m"]]);
  await page.keyboard.press("Escape");
  await currentSheet(page).getByRole("button", { name: "Antwort anhören" }).click();
  await expect.poll(() => fake.speeches.length).toBe(3);
  expect(fake.speeches[2]!.gender).toBe("male");
  expect(fake.unexpected).toEqual([]);
});

test("Darstellung Video (default): the photoreal person waits and speaks every answer; the 3D avatar is not seen", async ({ page }) => {
  // one second of silence as the answer's voice (16-bit PCM)
  const timed = { audio_b64: Buffer.alloc(32000).toString("base64"), sample_rate: 16000, duration_ms: 1000,
                  words: ["Bitte"], wtimes: [0], wdurations: [300] };
  const fake = new FakeOrchestrator().answer(calculatedAnswer).speech({ timed });
  await withFakeAvatar(page);
  await open(page, fake, { muted: false });
  const calls = () => page.evaluate(() => (window as unknown as { __avatarCalls?: Call[] }).__avatarCalls ?? []);
  await expect(page.locator(".hoeren")).toHaveAttribute("data-figure", "3d");

  // offered because avatar/web/videos has the loops (make_video_loops.py), and the default
  await page.locator(".voice__chip").click();
  await expect(page.getByRole("radio", { name: "Video (fotorealistisch)" })).toBeChecked();
  await page.keyboard.press("Escape");
  await expect(page.locator(".hoeren__figure")).toHaveAttribute("data-display", "video");
  await expect(page.locator(".avatar-video__still")).toHaveAttribute("src", "/videos/still_f.jpg");
  // waiting: the person's waiting loop (idle_f.mp4, rendered listening in silence), not the 3D avatar
  const figure = page.locator(".avatar-video");
  const talking = page.locator(".avatar-video__loop");
  await expect(figure).toBeVisible();
  await expect(figure).toHaveAttribute("data-waiting", "video");
  await expect.poll(() => page.locator(".avatar-video__idle")
    .evaluate((v: HTMLVideoElement) => !v.paused && v.currentTime > 0)).toBe(true);
  await expect(page.locator(".avatar-3d")).toHaveCSS("visibility", "hidden");
  await expect(talking).toHaveCSS("opacity", "0");

  await ask(page, "Rechnung 1000 Franken, Franchise 300: wie viel zahle ich?");
  await expect(figure).toHaveAttribute("data-talking", "true");
  await expect(talking).toHaveCSS("opacity", "1");
  await expect.poll(() => page.locator(".avatar-video__loop")
    .evaluate((v: HTMLVideoElement) => !v.paused && v.currentTime > 0)).toBe(true);
  // the voice is over: the person waits again; the 3D avatar spoke nothing
  await expect(figure).toHaveAttribute("data-talking", "false");
  await expect(talking).toHaveCSS("opacity", "0");
  await expect(figure).toBeVisible();
  expect((await calls()).filter((c) => c[0] === "speak")).toHaveLength(0);
  expect(fake.speeches).toHaveLength(1);
  expect(fake.unexpected).toEqual([]);
});

test("a signed question: the avatar signs the answer while the sign pane steps aside, then the pane is back", async ({ page }) => {
  const fake = new FakeOrchestrator().answer(followUpAnswer).answer(followUpAnswer);
  await withFakeAvatar(page);
  await open(page, fake, { muted: false });
  const calls = () => page.evaluate(() => (window as unknown as { __avatarCalls?: Call[] }).__avatarCalls ?? []);
  await expect(page.locator(".hoeren")).toHaveAttribute("data-figure", "3d");
  await page.getByRole("button", { name: "Gebärden" }).click();
  const dialog = page.locator("dialog.sign");
  await expect(dialog).toBeVisible();
  const confirm = () => page.evaluate(() => window.dispatchEvent(new CustomEvent("sign-confirmed", {
    detail: { text: "Was ist eine Franchise?", glosses: ["WAS", "FRANCHISE"], locale: "sgg-CH", edited: false } })));

  await confirm();
  await expect(currentSheet(page)).toContainText("CHF 550");
  // the answer is signed (its text without citation markers), not spoken; the pane makes room for the avatar
  await expect.poll(async () => (await calls()).filter((c) => c[0] === "sign").length).toBe(1);
  const signed = (await calls()).find((c) => c[0] === "sign")![1] as string;
  expect(signed).toContain("550");
  expect(signed).not.toMatch(/\[\d+\]/);
  await expect(dialog).toHaveAttribute("data-aside", "");
  await expect(dialog).toBeHidden();
  // done signing: the pane is back, sign mode still on
  await page.evaluate(() => (window as unknown as { __endSign?: () => void }).__endSign?.());
  await expect(dialog).toBeVisible();
  await expect(dialog).not.toHaveAttribute("data-aside");

  // "Gebärden" while the avatar signs: the camera comes back at once (the avatar stops), sign mode stays on
  await confirm();
  await expect.poll(async () => (await calls()).filter((c) => c[0] === "sign").length).toBe(2);
  await expect(dialog).toBeHidden();
  await page.getByRole("button", { name: "Gebärden" }).click();
  await expect(dialog).toBeVisible();
  expect(fake.speeches).toHaveLength(0);
  expect(fake.unexpected).toEqual([]);
});
