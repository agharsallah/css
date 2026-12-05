# answer-engine API

Base URL `http://127.0.0.1:8040` (`answer-engine serve`). OpenAPI: `/docs`, `/openapi.json`.
Python: `AnswerEngine.from_settings().answer(AnswerRequest(...)) -> AnswerResult` (same models).

| Method | Path | |
|---|---|---|
| `POST` | `/v1/answer` | answer one customer turn |
| `POST` | `/v1/dialect` | speak an answer again in another dialect: `{text, locale, trace_id?}` → `{speech_text, locale, speech_locale_used, checks, trace}` |
| `DELETE` | `/v1/sessions/{session_id}` | forget a conversation now (204; 404 if unknown or expired) |
| `GET` | `/health` | `{"status": "ok"\|"degraded", "llm_configured", "knowledge": {...}, "models", "memory", "prompt_version"}` |

## POST /v1/answer

### Request

| Field | Type | Default | |
|---|---|---|---|
| `text` | str, 1..4000 | required | the user's turn, **already masked** by privacy-filter. Standard German for Swiss German speakers (Speech-in transcribes), else French / Italian / English |
| `locale` | str | `de-CH` | any spelling `css_config.locales.resolve()` accepts: `gsw-BS`, `Basel-gsw-BS`, `basel`, `fr`, `it-CH`, `en`… Unknown → `locale.default` (recorded in the trace) |
| `session_id` | str ≤ 128 \| null | null | memory key. Null = no memory (single-shot) |
| `guard` | object \| null | PASS | the guardrails' answer as it is: `verdict`, `injection_suspected`, `emergency_number`, `emergency_kind` (other fields ignored) |
| `dialect` | object \| null | null | Speech-in's detection: `{locale, confidence}`. Below `speech.min_dialect_confidence` the voice uses Standard German |
| `trace_id` | str \| null | generated | echoed in `trace.trace_id` |
| `channel` | `voice` \| `text` | `voice` | `text` (typed or signed input, nothing is spoken): no dialect rendering (one 70B call saved) and `speech_text` is `""`. `voice`: both texts |

### Response

| Field | |
|---|---|
| `behaviour` | `ANSWER` \| `CALCULATE` \| `CLARIFY` \| `GUIDE` \| `HANDOVER` (Evals labels) |
| `label` | fine-grained label: the behaviour, the guard verdict for templated answers (`EMERGENCY`, `PII_HANDOVER`…), or `SCOPE_HANDOVER` when the Brain itself hands over. This is what `answer-engine eval` scores |
| `speech_text` | for TTS, in the received locale: Swiss German dialect for `gsw-*` (if the dialect check passed), else the written language. 2–4 sentences, ≤ 60 words, no Markdown/URLs/brackets/abbreviations, amounts as digits + currency word ("370 Franken") |
| `display_text` | for the screen: Standard German for `gsw-*`/`de-*`, else the user's language. With `[n]` citation markers |
| `citations` | `[{n, title, url, publisher, section, id, content_id}]`, only sources that were given to the model; `url` is the page in the answer language when knowledge-api knows it |
| `numbers` | `{amounts: [CHF amounts in display_text], percentages: [...], calculator: {first calculator result} \| null, calculations: [further results]}` |
| `follow_up_question` | the one question asked (CLARIFY), else null |
| `next_step` | `{type: advisor\|mycss\|priminfo\|doctor\|emergency\|none, label}` |
| `uncertainty` | assumptions / caveats (e.g. "noch keine Kosten in diesem Jahr") or null |
| `language`, `locale` | written language (`de`/`fr`/`it`/`en`), resolved request locale |
| `speech_locale_used` | the locale to send to tts-api: the dialect, or its `safe_fallback` (`de-CH`) when the dialect check failed, the dialect is off, confidence is low, or the message is a safety template |
| `checks` | `[{name, ok, detail, severity}]`: the deterministic post-checks (see README "Safety checks") |
| `trace` | `{trace_id, steps: [{name, ms, model, ok, usage, detail, start_ms, parent}], tool_calls, retrieved_ids, prompt_versions, usage, total_ms, fail_reason}`. No user text, no passage text. `start_ms`: offset from the start of the request. Each tool call of the compose model is a step `tool.<name>` with `parent: "compose"`, `ok`, `detail.result_chars` and counts (`pages`: the content ids found, `sources_added`, `calculations`, `error`, `failures`). `retrieve.detail.pages`: the content ids of the prefetched passages, best first |
| `session_id` | echoed |
| `fallback` | true when the text is a template (guard verdict, error, checks failed twice) |
| `style` | `{tts: {tone, professionalism, safe_mode}, avatar: {mood, gesture}}`: how to speak and show the answer. A template's own style, else the style of the `behaviour` (both in `config/responses.yaml`). Always set |
| `speech_text_standard` | the spoken text in Standard German, before any dialect rendering (generated answers, `voice` channel); `null` for templates (reviewed texts are never re-rendered in dialect) and typed turns. Send it to `POST /v1/dialect` to speak the same answer in another dialect |
| `visual` | `{form, rule, hint, data, question}` or `null`: a chart or slides worth drawing next to this answer, decided in code (no model call, see README "Visuals"). `form` `donut`\|`bar`\|`slides`\|`auto`; `rule` `calculation` (the calculator's numbers, in `data`), `asked` (the customer asked to see it) or `model` (the compose model proposed it). Never on templates, CLARIFY or HANDOVER. A plan only: nothing is drawn here; the orchestrator offers it and calls extra_generation on request |

### Example 1: calculation in Basel German

```sh
curl -s localhost:8040/v1/answer -H 'Content-Type: application/json' -d '{
  "text": "Grüezi, meine Franchise ist 300 Franken und ich habe eine Arztrechnung über 1000 Franken bekommen. Was muss ich selber bezahlen?",
  "locale": "gsw-BS", "session_id": "call-42", "guard": {"verdict": "PASS"}}'
```

```json
{
  "behaviour": "CALCULATE", "label": "CALCULATE",
  "speech_text": "Si zahle 370 Franke, d Krankekasse ibernimmt 630 Franke. Zerscht zahle Si d Franchise vo 300 Franke, nachhär 10 Prozänt Selbstbehalt uf dr Rest.",
  "display_text": "Sie zahlen CHF 370, die Krankenkasse übernimmt CHF 630 [1]. Zuerst zahlen Sie die Franchise von CHF 300, danach 10 % Selbstbehalt auf die restlichen CHF 700, also CHF 70 [1].",
  "citations": [{"n": 1, "title": "Health insurance: Premiums and co-payment", "url": "https://www.bag.admin.ch/en/health-insurance-premiums-and-co-payment", "publisher": "BAG", "section": "Cost sharing (basic insurance, KVG)", "id": "…", "content_id": "…"}],
  "numbers": {"amounts": [70, 300, 370, 630, 700], "percentages": [10],
              "calculator": {"bill": 1000, "franchise_part": 300, "co_payment": 70, "hospital_contribution": 0, "customer": 370, "insurer": 630, "co_payment_cap": 700, "co_payment_base": 700, "assumptions": ["nothing_paid_yet_this_year", "outpatient_no_hospital_days"], "…": "…"},
              "calculations": []},
  "follow_up_question": null,
  "next_step": {"type": "advisor", "label": "CSS Beratung"},
  "uncertainty": "Vereinfachtes Beispiel: noch keine Kosten in diesem Jahr bezahlt, ambulante Behandlung, ohne Prämie.",
  "language": "de", "locale": "gsw-BS", "speech_locale_used": "gsw-BS",
  "checks": [{"name": "schema", "ok": true, "detail": "", "severity": "hard"}, {"name": "numbers", "ok": true, "…": "…"}, {"name": "dialect_parity", "ok": true, "…": "…"}],
  "trace": {"steps": [{"name": "understand", "model": "apertus-v1-5-8b", "ms": 1300}, {"name": "calculator", "ms": 0}, {"name": "retrieve", "ms": 180}, {"name": "compose", "model": "apertus-v1-5-70b", "ms": 8100}, {"name": "dialect", "model": "apertus-v1-5-70b", "ms": 2700}], "tool_calls": [], "prompt_versions": {"understand": "2026-12-04.1+…", "compose": "…", "dialect": "…"}, "total_ms": 12300, "…": "…"},
  "session_id": "call-42", "fallback": false
}
```

(Shortened; texts are illustrative of a real run. The amounts are always the calculator's.)

### Example 2: explanation in French

```sh
curl -s localhost:8040/v1/answer -H 'Content-Type: application/json' -d '{
  "text": "Quelle est la différence entre la franchise et la quote-part ? Et qu’est-ce que je paie en premier ?",
  "locale": "fr-CH"}'
```

```json
{
  "behaviour": "ANSWER", "label": "ANSWER",
  "speech_text": "Vous payez d'abord la franchise, un montant fixe par année civile. Ensuite, vous payez 10 pour cent des frais restants, la quote-part, au maximum 700 francs par an pour un adulte.",
  "display_text": "Vous payez d'abord la franchise : un montant fixe par année civile, au moins CHF 300 pour les adultes [1]. Pour les frais qui dépassent la franchise, vous payez ensuite la quote-part de 10 %, au maximum CHF 700 par an pour les adultes et CHF 350 pour les enfants [1].",
  "citations": [{"n": 1, "title": "…", "url": "https://www.bag.admin.ch/fr/…", "publisher": "BAG", "section": "…"}],
  "numbers": {"amounts": [300, 350, 700], "percentages": [10], "calculator": null, "calculations": []},
  "follow_up_question": null, "next_step": {"type": "none", "label": ""}, "uncertainty": null,
  "language": "fr", "locale": "fr-CH", "speech_locale_used": "fr-CH", "fallback": false, "…": "…"
}
```

### Example 3: guardrails said EMERGENCY (no generation)

```json
{"text": "…", "locale": "gsw-BE", "guard": {"verdict": "EMERGENCY", "emergency_number": "144"}}
```
→ `behaviour: HANDOVER`, `label: EMERGENCY`, `display_text: "Bitte rufen Sie sofort die Notrufnummer 144 an. …"`,
`speech_locale_used: de-CH` (safety messages are never spoken in dialect), `next_step: {type: emergency}`, `fallback: true`,
`style: {tts: {tone: serious, professionalism: professional, safe_mode: true}, avatar: {mood: neutral, gesture: handup}}`.

### Errors

- `422`: invalid request (empty text, too long, wrong types).
- Apertus or knowledge-api down, timeouts, quota: **not** an HTTP error. The answer is the localized "I can't answer
  reliably right now, please contact an advisor" template (`fallback: true`, `trace.fail_reason` says why).
  The Brain never returns an ungrounded answer.
- A compose tool that fails (knowledge-api down during a tool search, an unknown source, invalid amounts) returns a
  short error result to the model once; the second failure in the same turn ends it with that template
  (`fail_reason: "ToolFailed"`, setting `compose.max_tool_failures`). No unbounded retries.

## POST /v1/dialect

The caller corrected the dialect after the answer was spoken ("Bern, not Basel"): the same answer, spoken again in the
new dialect, without answering again. Step 4b alone (one 70B call, no memory, no retrieval) with the same checks as
`/v1/answer` (numbers, protected terms, negations, no marker words of another dialect; one retry), and the same
fallback: a standard locale, `gsw` (region unknown), a rendering that fails twice or Apertus down give the Standard
German `text` back with `speech_locale_used` = the safe fallback (`de-CH`).

| Field | |
|---|---|
| `text` | the answer's `speech_text_standard` (1..4000 chars) |
| `locale` | the dialect to speak, any spelling (`gsw-BE`, `Bern`, …) |
| `trace_id` | echoed in `trace.trace_id` |

## Conversations

`session_id` keys the memory (turns, slots, cited sources, summary, the pending clarifying question, what the last
calculation paid). Every model call of a turn carries it as `X-Keera-Session`, so one conversation is one thread in
the gateway's logs. Turns of one session run one after the other (a per-session lock); different sessions run in
parallel and never see each other's memory. `memory.backend: sqlite` (the default in `config/engine.yaml`) keeps
open conversations across a restart; `memory` keeps them in the process.

- A follow-up keeps the earlier facts: "und mit 500?" after a 1000 CHF bill with franchise 300 recalculates with
  bill 1000 and franchise 500 (the calculator step runs again).
- A reply to our clarifying question is read as its answer; when it gives the calculator input we asked for, the
  turn is calculated.
- A further bill in the same year ("noch eine Rechnung über 900") adds to what the earlier calculated bill paid
  towards the franchise and the co-payment (computed by code); a what-if with other numbers does not.
- A blocked turn (guard verdict, error template) is remembered by its label only: its template text is never shown
  to the models as something we said, and its numbers never count as supported facts later.

## Retrieval contract used (knowledge-api)

`POST {KNOWLEDGE_API_URL}/v1/search` with `{query, lang, top_k, max_chars, insurance_focus, expand_context,
exclude_ids, trace_id}`; `GET /v1/documents/{content_id}?lang=&section=&max_chars=`; `GET /health`; header `X-API-Key` when
`KNOWLEDGE_API_KEY` is set, header `X-Trace-Id` with the turn's `trace_id` on every call. Unknown response fields are ignored. An empty `results` list is valid (the model then
says it does not know). Any error → fail closed.

Tested against the running knowledge-api (2026-12-04): passage ids look like `<content_id>#w<n>`; content ids
contain `/` and are URL-quoted in the documents path; the optional extra fields (`translation_group`, `source`,
`signals.*`) are ignored; `GET /v1/tools` is not used (the engine defines its own tools). Citations are one per
URL: several passages of the same page cited under different numbers are merged into the first number.
