# mycss-widget: the voicebot as a chat widget in a customer portal

**Prototype (Hack Apertus), not an official CSS product.** The CSS front end is Angular, with a Java back end.
This is a small Angular widget, styled with the repo's [design tokens](../ui-design-token), that shows
how the voicebot would sit inside the customer portal. It comes with the OpenAPI contracts and a one-page
integration guide for the Java side.

| What | Where |
|---|---|
| Chat widget (launcher, conversation, languages, read aloud) | [src/app/chat-widget.ts](src/app/chat-widget.ts) |
| Per-sentence support: ✓ sourced (click: passage and page), = calculated, ⚠ general | [src/app/answer-view.ts](src/app/answer-view.ts) |
| "Mein Jahr": bills across a year, franchise → 10 % co-payment → CHF 700 cap | [src/app/year-panel.ts](src/app/year-panel.ts), [year-chart.ts](src/app/year-chart.ts) |
| API client (answer, timeline, locales, async speech jobs) | [src/app/voicebot.service.ts](src/app/voicebot.service.ts) |
| OpenAPI specs (answer-engine, tts-api, bill-scan) | [openapi/](openapi/) |
| How the myCSS Java backend calls the voicebot | [docs/INTEGRATION.md](docs/INTEGRATION.md) |

## Run

```bash
pnpm install
pnpm start            # http://localhost:4200, proxies /voicebot/answer -> :8040 and /voicebot/tts -> :8000
pnpm build            # dist/mycss-widget
```

Start the services it talks to: `cd answer-engine && uv run answer-engine serve` and tts-api (see its README).
If they are not running, the widget shows **demo data**, marked as such: a fixed answer and a real calculator run
saved in [demo-timeline.json](src/app/demo-timeline.json). That way the UI can be shown without a backend.
Without knowledge-api, `ANSWER_ENGINE_RETRIEVAL__BACKEND=static` makes answer-engine answer from the Evals facts.

## What the customer sees

- **Answers you can check.** Every sentence ends with a mark. ✓ means a source says it: a click shows the passage
  and a link to the official page. = means the amount comes from the cost calculator, not from the model. ⚠ means
  general or simplified wording, and it is underlined, so a customer knows what to check in their policy.
  The marks come from `sentences[]` in the `/v1/answer` response (answer-engine `support.py`).
- **"Mein Jahr".** The bills of a year (example data, editable), with the amount paid so far drawn against the
  three phases. Each point says what that bill cost the customer and the insurer. After a calculation in the chat,
  "Mein Jahr ansehen" opens it with the customer's own franchise. The numbers come from `POST /v1/timeline`, the
  same calculator as the spoken answer. The widget only draws them.
- **Listen.** "Anhören" sends `speech_text` to the tts-api job queue, polls, and plays the audio. A sentence heard
  before comes from the audio cache.
- **Languages.** They come from `GET /v1/locales` (codes from `config/locales.yaml`), never from a list in the widget.

## Checked

- `pnpm build` passes with strict TypeScript and strict templates.
- Against the running answer-engine (static retrieval, real Apertus), the dev server answered "Meine Franchise ist
  300, die Rechnung 1000 Franken. Was zahle ich?" with four `calculated` sentences and one `sourced`, and "Mein
  Jahr" opened with franchise 300 (screenshots taken with a headless Edge).
- Demo mode was checked with the services stopped.
- Not done yet: unit tests for the components, and an accessibility audit with real screen readers. The marks
  are buttons with labels, and the chart points are focusable and described.
