# extra_generation API

One call: **an answer in, one visual out** (a chart or a short slide deck), written by Apertus 8B, checked in code
and then **judged by a larger Apertus model** (the guard, 70B, [GUARD.md](GUARD.md)) before it leaves. Port **8045** (`extra-generation serve`). Interactive docs: http://127.0.0.1:8045/docs.

| Method | Path | In | Out |
|---|---|---|---|
| `POST` | `/v1/visual` | `VisualRequest` | `VisualResult`: always 200 for a well-formed request, with or without a visual |
| `POST` | `/v1/visual/validate` | `{visual, form?}` | `{ok, form, errors}`: the UI's check, no LLM |
| `POST` | `/v1/visual/review` | `{answer, visual, question?, locale?}` | `Review`: the guard alone (rules, then 70B) |
| `GET` | `/v1/forms` | | what may be asked for, and when each form fits |
| `GET` | `/v1/schema` | | [schema/visual.schema.json](../schema/visual.schema.json): the shape of `VisualResult.visual` |
| `GET` | `/health` | | `status`, `llm_configured`, `model`, `prompt_version`, `forms`, `grounding`, `max_attempts`, `deadline_s`, `cache`, `review: {by, model, prompt_sha}` |

## `POST /v1/visual`

### Input: `VisualRequest`

Only `text` is required. Unknown fields are refused (422).

| Field | Type | Default | |
|---|---|---|---|
| `text` | string, 1-4000 | (required) | The answer the visual goes with (`display_text`), already masked. |
| `locale` | string | `de-CH` | Any spelling `css_config.locales.resolve()` knows (`gsw-BE`, `Bern`, `fr-CH`, `sgg-CH` ...). Dialects and sign languages are written in their standard language (`de-CH`), like `display_text`. |
| `form` | `auto` · `chart` · `bar` · `line` · `donut` · `slides` | `auto` | What to draw. `auto`: Apertus picks from the shape of the numbers; `chart`: bar, line or donut. |
| `question` | string ≤ 1000 | | The customer's question, masked. Helps pick the form. |
| `data` | object or array | | **Computed numbers** (calculator, `/v1/timeline`, a comparison). With `text` and `question`, the only source of amounts. |
| `hint` | string ≤ 300 | | What to show, in a few words: `"Franchise 300 vs 2500 bei CHF 2000 Kosten"`. |
| `sources` | `[{title ≤ 60, url https://}]`, ≤ 10 | `[]` | The answer's citations. The first 3 are put on the visual. Apertus never writes sources. |
| `max_slides` | 1-6 | 5 | Upper bound for a deck. |
| `session_id` | string ≤ 128 | | Groups the Apertus calls in the gateway's logs (`X-Keera-Session`). |

Which form fits which numbers:

| `form` | Needs | Good for |
|---|---|---|
| `bar` | one amount per option (≥ 2 numbers) | franchises, years, models; `stacked` for parts of a total |
| `line` | an amount through time (≥ 2 numbers) | the year so far, bill after bill, against the CHF 700 cap |
| `donut` | one total split into 2-5 parts | who pays which part of one bill |
| `slides` | nothing (amounts only for `stat` / `chart` slides) | a process, a rule, two options |
| `chart` / `auto` | | Apertus chooses; `auto` falls back to slides when there are no amounts to draw |

A chart form with fewer than two numbers in `text` + `question` + `data` + `hint` is refused at once (`reason:
"no_numbers"`), without an Apertus call.

**Calculator data is drawn without a model.** When `data` has the calculator's shape, the visual is filled from
reviewed texts ([templates/cost_share.yaml](../templates/cost_share.yaml)) and checked like a written one (UI
validator, form, grounding): `trace.model: "template"`, `trace.prompt_version: "template-<n>"`, `review: null`,
no Apertus call, works without a key. Numbers that do not add up, or a form that does not fit, go to the model.

| `data` | `form` | Visual |
|---|---|---|
| `{bill, franchise_part, co_payment, customer, insurer[, hospital_contribution]}` (parts = customer, customer + insurer = bill, both > 0) | `donut`, `chart`, `auto` | who pays which part |
| `{bill, by_franchise: [{franchise, customer, insurer}, ...]}` (2-12 distinct franchises, each row adds up to the bill) | `bar`, `chart`, `auto` | stacked bar per franchise, sorted |

### Output: `VisualResult`

```json
{
  "ok": true,
  "visual": { "kind": "chart", "version": 1, "locale": "de-CH", "title": "Ihre Rechnung über CHF 1'000", "...": "..." },
  "form": "donut",
  "locale": "de-CH",
  "reason": null,
  "errors": [],
  "review": { "verdict": "PASS", "model": "apertus-v1-5-70b", "issues": [], "...": "..." },
  "trace": {
    "model": "apertus-v1-5-8b",
    "review_model": "apertus-v1-5-70b",
    "prompt_version": "1.0+8f2540f4",
    "attempts": [{ "n": 1, "ms": 2301, "errors": [],
                   "review": { "verdict": "PASS", "rule": "apertus", "model": "apertus-v1-5-70b",
                               "llm_checked": true, "issues": [], "ms": 611 } }],
    "ms": 2319,
    "prompt_tokens": 1422,
    "completion_tokens": 262,
    "request_ids": ["..."]
  }
}
```

| Field | |
|---|---|
| `ok` | `true`: `visual` is valid and may be drawn. `false`: `visual` is `null`; show the answer alone. |
| `visual` | The Visual JSON ([schema](../schema/visual.schema.json)), **exactly what the UI takes**: `renderVisual(el, visual)`. Never partly valid. |
| `form` | What was made: `bar` · `line` · `donut` · `slides`. |
| `locale` | The written locale of the visual (also `visual.locale`). |
| `reason` | Why there is no visual: `no_numbers` · `not_configured` (no Apertus key) · `llm_unavailable` (timeout, quota, gateway error) · `invalid` (still wrong after the repair rounds; see `errors`) · `rejected_by_review` (the guard still flagged a text after the repair rounds) · `review_unavailable` (the guard could not run: no key, timeout; fail closed, no repair tried) · `service_unavailable` (only from the Python client: the service could not be reached). |
| `errors` | `path: message`, the same messages the UI's validator gives; for a review, `path: VERDICT: problem`. |
| `review` | The last review: `verdict` (`PASS` · `UNSUPPORTED` · `MEDICAL_REFER` · `PII_HANDOVER` · `REFUSE` · `DISCLOSE` · `REDIRECT` · `HANDOVER`), `rule` (`apertus` or a rule in code), `model`, `llm_checked`, `issues` (`{path, verdict, problem}`), `ms`. `null` with `EXTRA_GEN_REVIEW=off` or when the code checks never passed. |
| `trace` | For the audit view: writer and review model, prompt version (manifest version + hash of the prompt files used), each attempt with why it was rejected and its review, tokens, Keera request ids. |

What is guaranteed when `ok` is `true`:

1. `visual` passes the UI's validator ([web/src/validate.ts](../web/src/validate.ts), ported in
   [validate.py](../src/extra_generation/validate.py)): known fields only, lengths, item counts, one value per
   category, `highlight` among the categories, `https://` links.
2. It is the form that was asked for (`form` other than `auto` / `chart` is exact; `slides` ≤ `max_slides`).
3. **Every number is in the input**, within a cent ([grounding.py](../src/extra_generation/grounding.py)): what is
   drawn (`values`, `segments`, `references`, a stat `value`) and every amount or rate written in a text
   (`CHF 1'000`, `Fr. 70`, `300 Franken`, `10 %` in a title, bullet, caption, takeaway or `alt`). Bare numbers (a
   year, an age, "3 Folien") are not checked. Off with `EXTRA_GEN_GROUNDING=off`.
4. No sentence of 40+ characters is copied word for word from a reference example unless the answer says it (8B
   copied the reference deck's tips into unrelated decks).
5. **The guard passed it**: a different, larger Apertus model (70B, [guard.py](../src/extra_generation/guard.py))
   read every text next to the answer and found nothing the answer does not say (`UNSUPPORTED`: an amount, a wrong
   summary, a contradiction, a tip or advice the answer does not give), no medical advice, no identifier that is not
   in the answer, no leaked instructions, nothing off-topic or harmful. A flagged text goes back to the writer with
   the judge's reason (repair round). Rules in code first (identifiers, prompt leaks), then the judge; no review =
   no visual. See [GUARD.md](GUARD.md).
6. `version` is 1, `locale` is the written locale, `sources` are the caller's (first 3) or absent: set by the
   service, never by the model.

Not guaranteed: the judge is a model. On 32 test visuals (`extra-generation guard-eval`) it let 1 of 21 bad ones
through (a wrong "at most CHF 700" summary) and blocked none of the 11 good ones. Show the visual next to the
answer, not instead of it.

## Calling it

From another Python module (answer-engine, orchestrator), with the client that never raises:

```python
from extra_generation.client import VisualService   # or copy client.py: httpx + pydantic only

visuals = VisualService()                            # EXTRA_GEN_URL, default http://127.0.0.1:8045
result = visuals.generate({
    "text": answer.display_text,
    "question": masked_question,
    "locale": request.locale,
    "form": "line",
    "data": timeline,                                # calculator.year_timeline(...) as is
    "sources": [{"title": c.title, "url": c.url} for c in answer.citations[:3]],
})
if result.ok:
    turn_result.visual = result.visual               # web/: renderVisual(el, turn_result.visual)
```

In the same process, without HTTP:

```python
from extra_generation import VisualGenerator, VisualRequest
result = VisualGenerator.from_env().generate(VisualRequest(text=..., form="donut", data={...}))
```

With curl (send the body as a UTF-8 file on Windows):

```bash
curl -s localhost:8045/v1/visual -H 'Content-Type: application/json' -d '{
  "text": "Bei einer Rechnung von CHF 1000 und Franchise CHF 300 zahlen Sie CHF 370. Die CSS übernimmt CHF 630.",
  "form": "donut", "locale": "gsw-BE",
  "data": {"bill": 1000, "franchise_part": 300, "co_payment": 70, "customer": 370, "insurer": 630}}'
```

### Latency

Measured December 2026 (8B writes, 70B judges, warm connections): a visual that passes at once comes back in
**1.6-4 s**; a repair round adds 2-6 s; the same request again is answered from memory (`trace.cached`, 0 ms);
`EXTRA_GEN_DEADLINE` (25 s) bounds the worst case. Ask for the visual **after** the answer has been sent (in parallel
with speech-out, or when the customer taps "Zeig mir das"), never on the answer's critical path. What keeps it
short: [GUARD.md, Speed](GUARD.md#speed).

## `POST /v1/visual/validate`

```json
{ "visual": { "kind": "chart", "...": "..." }, "form": "bar" }
→ { "ok": false, "form": "donut", "errors": ["$.chart.type: must be \"bar\" (a bar chart was asked for)"] }
```

For a visual built without the LLM (e.g. straight from the calculator) or to check a stored one. No grounding
check here: there is no input to check numbers against.

## Settings

Environment variables, prefix `EXTRA_GEN_` ([settings.py](../src/extra_generation/settings.py)). The Apertus key
and gateway are the shared `LLM_API_KEY` / `LLM_BASE_URL` (`apertus-client/.env`).

| Variable | Default | |
|---|---|---|
| `EXTRA_GEN_MODEL` | `apertus-v1-5-8b` | the model that writes the JSON (the review is another, larger one) |
| `EXTRA_GEN_TEMPERATURE` | `0.2` | |
| `EXTRA_GEN_MAX_TOKENS` | `1800` | a 6-slide deck needs ~1'400 |
| `EXTRA_GEN_MAX_ATTEMPTS` | `3` | first try + repair rounds (code checks and review); `1` = no repair |
| `EXTRA_GEN_JSON_MODE` | `1` | the gateway's JSON mode |
| `EXTRA_GEN_TIMEOUT` | `30` | seconds per writer call |
| `EXTRA_GEN_GROUNDING` | `strict` | `off`: numbers are not checked against the input |
| `EXTRA_GEN_REVIEW` | `apertus` | `off`: no guard (local development only) |
| `EXTRA_GEN_REVIEW_MODEL` | `apertus-v1-5-70b` | the judge; keep it larger than the writer |
| `EXTRA_GEN_REVIEW_PROMPT` | `guard/prompt.toml` | a variant to try |
| `EXTRA_GEN_REVIEW_TIMEOUT` | `20` | seconds per judge call |
| `EXTRA_GEN_RETRIES` | `1` | gateway retries per call (timeout, 429, 5xx) |
| `EXTRA_GEN_DEADLINE` | `25` | seconds: no repair round starts that would end after it |
| `EXTRA_GEN_TEMPLATES` | `on` | `off`: calculator data is written by the model too |
| `EXTRA_GEN_CACHE` | `128` | results kept in memory; the same request again costs no call (`0` = off) |
| `EXTRA_GEN_HOST`, `EXTRA_GEN_PORT` | `127.0.0.1`, `8045` | |
| `EXTRA_GEN_URL` | `http://127.0.0.1:8045` | where `VisualService` sends requests (caller side) |
