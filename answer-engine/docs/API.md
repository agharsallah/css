# answer-engine API

Base URL `http://127.0.0.1:8040` (`answer-engine serve`). OpenAPI: `/docs`, `/openapi.json`.
Python: `AnswerEngine.from_settings().answer(AnswerRequest(...)) -> AnswerResult` (same models).

| Method | Path | |
|---|---|---|
| `POST` | `/v1/answer` | answer one customer turn |
| `POST` | `/v1/timeline` | "my year": the cost calculator bill after bill, for the chart (no LLM) |
| `DELETE` | `/v1/sessions/{session_id}` | forget a conversation now (204; 404 if unknown or expired) |
| `GET` | `/health` | `{"status": "ok"\|"degraded", "llm_configured", "knowledge": {...}, "models", "memory", "prompt_version", "cache": {entries, hits, misses} \| null}` |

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
| `sentences` | `[{text, status, sources, passage, overlap}]`: `display_text` split into sentences (markers removed), each with how it is backed. `sourced`: it carries a citation marker, or at least half of its content words are in a cited passage; `sources` are the citation numbers, `passage` the excerpt to show on click. `calculated`: its amounts are all calculator values. `general`: neither, i.e. general or simplified wording (show ⚠) |
| `checks` | `[{name, ok, detail, severity}]`: the deterministic post-checks (see README "Safety checks") |
| `trace` | `{trace_id, steps: [{name, ms, model, ok, usage, detail, start_ms, parent}], tool_calls, retrieved_ids, prompt_versions, usage, total_ms, fail_reason}`. No user text, no passage text. `start_ms`: offset from the start of the request. Each tool call of the compose model is a step `tool.<name>` with `parent: "compose"`, `ok`, `detail.result_chars` and counts (`pages`: the content ids found, `sources_added`, `calculations`, `error`, `failures`). `retrieve.detail.pages`: the content ids of the prefetched passages, best first |
| `session_id` | echoed |
| `fallback` | true when the text is a template (guard verdict, error, checks failed twice) |
| `style` | `{tts: {tone, professionalism, safe_mode}, avatar: {mood, gesture}}`: how to speak and show the answer. A template's own style, else the style of the `behaviour` (both in `config/responses.yaml`). Always set |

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

## POST /v1/timeline

"My year": the same calculator as the answers, run bill after bill through one calendar year (in date order):
the franchise is used up first, then 10 % co-payment applies, then the yearly cap is reached and the insurer pays
the rest. Pure computation, a few ms, no LLM and no memory.

Request: `{"bills": [{"amount": 180, "date": "2026-01-20", "label": "Hausarzt", "hospital_days": 0}, …],
"franchise": 1500, "age_group": "adult" | "child", "multimed": false}`. 1–100 bills; `date` and `label` optional
(undated bills come first); a label is a kind of care, never a name. An invalid franchise → 422.

Response:

| Field | |
|---|---|
| `year`, `franchise`, `co_payment_cap`, `co_payment_rate` | the parameters used (config/cost_sharing.yaml) |
| `rows[]` | one per bill in date order: `index` (its place in the request), `date`, `label`, `bill`, `franchise_part`, `co_payment`, `hospital_contribution`, `customer`, `insurer`, running `franchise_used`, `co_payment_used`, `customer_total`, `insurer_total`, and `phase_after`: `franchise` \| `co_payment` \| `cap_reached` |
| `max_out_of_pocket` | franchise + co-payment cap (hospital contributions come on top) |
| `totals` | `{bills, customer, insurer, franchise_used, co_payment_used}` |
| `sources` | ids of the BAG / CSS pages the parameters were checked against |

Example: franchise 1500 and seven bills worth CHF 8600 in total → the customer pays 2200 (1500 + 700), CSS 6400;
`phase_after` is `cap_reached` from the seventh bill on. The widget in [mycss-widget](../../mycss-widget) draws it.

## Answer cache and capacity

A first question (no conversation yet, guard `PASS`, no injection suspicion) is answered from an in-process
cache when the same question (normalised: case, spacing, punctuation) in the same locale was answered before
(`cache.ttl_seconds` 3600, `cache.max_entries` 2000). Only generated `ANSWER`/`GUIDE` results without hard check
failures are stored, never templates or calculations with the customer's own amounts. A hit is marked in the trace
(step `cache`). FastAPI runs each request in a thread that waits on Apertus, so `server.threads` (256) and
`server.workers` set the concurrency. The measurements are in [loadtest/README.md](../../loadtest/README.md).

## Retrieval contract used (knowledge-api)

`POST {KNOWLEDGE_API_URL}/v1/search` with `{query, lang, top_k, max_chars, insurance_focus, expand_context,
exclude_ids, trace_id}`; `GET /v1/documents/{content_id}?lang=&section=&max_chars=`; `GET /health`; header `X-API-Key` when
`KNOWLEDGE_API_KEY` is set, header `X-Trace-Id` with the turn's `trace_id` on every call. Unknown response fields are ignored. An empty `results` list is valid (the model then
says it does not know). Any error → fail closed.

Tested against the running knowledge-api (2026-12-04): passage ids look like `<content_id>#w<n>`; content ids
contain `/` and are URL-quoted in the documents path; the optional extra fields (`translation_group`, `source`,
`signals.*`) are ignored; `GET /v1/tools` is not used (the engine defines its own tools). Citations are one per
URL: several passages of the same page cited under different numbers are merged into the first number.
