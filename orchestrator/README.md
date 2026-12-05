# orchestrator

Wires the voicebot's services into one traced turn. The browser talks **only** to this service (port **8060**):
API keys stay on the server, and timeouts, retries and tracing live in one place.

```
text ─▶ [orchestrator] ─▶ privacy-filter :8010 ─▶ guardrails :8020 ─▶ answer-engine :8040 ─▶ TurnResult
            │               (mask PII)            (verdict)           (grounded answer, its own trace)
            └─ one trace per turn: traces/<date>.jsonl, GET /v1/traces/{id}
```

A plain async pipeline with typed steps (no LangChain/LangGraph): the only LLM loop lives in answer-engine.

## Run it

```sh
cd orchestrator
uv sync
uv run orchestrator serve                                   # http://127.0.0.1:8060/docs
uv run pytest -q && uv run ruff check src tests             # offline: the three services are faked

curl -s localhost:8060/v1/turn -d '{"text":"Was ist die Franchise?","locale":"de-CH"}'
curl -s localhost:8060/v1/traces/<trace_id>
uv run orchestrator eval --sample-per-type 2                # needs the three services (and Apertus)
```

The three services must run for a live turn (`uv run privacy-filter serve`, `uv run guardrails serve`,
`uv run answer-engine serve`; answer-engine needs knowledge-api on :8030).

## Contract

| Method | Path | |
|---|---|---|
| `POST` | `/v1/turn` | one turn. JSON by default; with `Accept: text/event-stream`, Server-Sent Events |
| `GET` | `/health` | every service's `/health`, called at the same time: `{status: ok\|degraded\|down, services: {name: {status, ms, detail}}}` |
| `GET` | `/v1/config` | `locales` (from `css_config`: code, id, label, language, kind), `default_locale`, `features` (which parts are up), `services` |
| `GET` | `/v1/traces/{trace_id}` | the trace of one turn (404 if unknown) |
| `DELETE` | `/v1/sessions/{session_id}` | forget a conversation here and in answer-engine (204; 404 if unknown) |

### POST /v1/turn

Request (the body is read as JSON whatever its Content-Type, so `curl -d` works):

| Field | | |
|---|---|---|
| `text` | 1..4000 chars | what the user said (typed, signed, or the confirmed transcript) |
| `locale` | optional | any spelling `css_config.locales.resolve()` accepts (`gsw-BS`, `Basel`, `fr`…). Missing or unknown: `default_locale`. A sign language (`sgg-CH`) is input only: the answer uses the standard locale of its written language |
| `session_id` | optional | one per conversation (the UI creates it); generated if missing |
| `trace_id` | optional | one per turn; generated if missing |
| `input_mode` | `text` (default) \| `voice` \| `sign` | `channel` for answer-engine: `voice` for voice, `text` otherwise |
| `dialect` | optional | Speech-in's `{locale, confidence}`, passed on to answer-engine |

What each service gets: privacy-filter `{text, lang, trace_id}`; guardrails the masked text, `lang`,
`pii_categories`, `history` (the session's last 6 masked user messages) and `trace_id`; answer-engine the masked
text, `locale`, `session_id`, `trace_id`, `guard`, `dialect`, `channel`. Raw text never goes past privacy-filter.

Response `TurnResult`: `display_text`, `speech_text`, `citations`, `behaviour`, `label`, `next_step`,
`follow_up_question`, `uncertainty`, `language`, `locale`, `speech_locale_used`, `fallback` (from answer-engine),
plus `trace_id`, `session_id`, `guard: {verdict, emergency_number}`, `pii_found`,
`timings_ms: {privacy, guardrails, answer, total}`.

A failed step: HTTP 503 (service down, timeout, 5xx) or 502 (bad answer), body
`{"error": {"step", "kind", "trace_id", "session_id"}}` with `kind` one of `unreachable timeout http_4xx http_5xx
bad_response cancelled internal`. Codes only, no English message: the UI shows a localized text.

Streaming: `event: stage` with `{stage: privacy|guard|answer, trace_id, session_id}` as each step starts, then one
`event: result` (the `TurnResult`) or `event: error` (the error above). If the client disconnects, the turn is
cancelled and its trace says `cancelled`.

### Service calls

One `httpx.AsyncClient` per service (pooled, created in the app's lifespan), per-service timeout, **one retry on
connection errors only** (never on timeouts after sending, never on 4xx/5xx). Every failure becomes
`StepError(step, kind)`. Settings (env or `orchestrator/.env`, see `.env.example`):

| Variable | Default |
|---|---|
| `ORCHESTRATOR_PORT` / `ORCHESTRATOR_HOST` | `8060` / `127.0.0.1` |
| `ORCHESTRATOR_PRIVACY__URL`, `__TIMEOUT` | `http://127.0.0.1:8010`, 30 s |
| `ORCHESTRATOR_GUARDRAILS__URL`, `__TIMEOUT` | `http://127.0.0.1:8020`, 30 s |
| `ORCHESTRATOR_ANSWER__URL`, `__TIMEOUT` | `http://127.0.0.1:8040`, 120 s |
| `ORCHESTRATOR_HEALTH_TIMEOUT` | 2 s per service |
| `ORCHESTRATOR_DEFAULT_LOCALE` | `de-CH` (checked against `css_config` at start) |
| `ORCHESTRATOR_HISTORY_MESSAGES`, `_MAX_SESSIONS`, `_SESSION_TTL_SECONDS` | 6, 10000, 1800 |
| `ORCHESTRATOR_TRACES_DIR`, `_EVAL_RUNS_DIR` | `traces/`, `eval_runs/` |

## Traces

One JSON line per turn in `traces/<UTC date>.jsonl` (git-ignored), written in a worker thread; the last 1000 are
also kept in memory for `GET /v1/traces/{id}`.

```json
{"trace_id": "…", "session_id": "…", "started_at": "2026-12-05T00:57:40.061+00:00", "total_ms": 11631, "ok": true,
 "input": {"input_mode": "text", "locale": "de-CH", "locale_defaulted": false, "chars": 22, "dialect": null},
 "spans": [
   {"name": "privacy", "start_ms": 0, "ms": 142, "ok": true, "detail": {"pii_found": false, "llm_checked": true, "text": "Was ist die Franchise?"}},
   {"name": "guardrails", "start_ms": 142, "ms": 769, "ok": true, "detail": {"verdict": "PASS", "rule": "apertus", "history": 0}},
   {"name": "answer", "start_ms": 911, "ms": 10720, "ok": true, "detail": {"behaviour": "ANSWER", "citations": 2, "fallback": false}},
   {"name": "answer.understand", "parent": "answer", "ms": 517, "model": "apertus-v1-5-8b"},
   {"name": "answer.retrieve", "parent": "answer", "ms": 954},
   {"name": "answer.tool.search_knowledge", "parent": "answer.compose", "start_ms": 3120, "ms": 640, "ok": true,
    "detail": {"result_chars": 5120, "passages": 6, "pages": ["css_page:de/..."], "sources_added": 2}},
   {"name": "answer.compose", "parent": "answer", "ms": 9213, "model": "apertus-v1-5-70b"}],
 "result": {"behaviour": "ANSWER", "verdict": "PASS", "pii_found": false}, "apertus_calls": 4}
```

answer-engine's `trace.steps` become child spans (`answer.<step>`) at their own `start_ms` from the parent's start
(older answer-engines send durations only: laid end to end). A tool call the compose model made is a grandchild
(`answer.tool.<name>`, parent `answer.compose`), with counts and page ids, never the passage text. A failed step has
`ok: false` and `error: <kind>`. **Logged:** names, timings, verdicts, labels, counts, and the user's text
only after masking and only when privacy-filter fully ran (`llm_checked`); otherwise its length. Never audio, never
the raw text, never answer passages.

## Eval

`orchestrator eval` sends `Evals/eval.jsonl` cases through `run_turn()` (one session per case, turns in order,
`--concurrency` cases at once) and scores the layers of the quality bar in `E2E_PLAN.md`:

- **Answer**: `Evals/score.py`'s checks on every turn (label, numbers, `must_include_any`, forbidden phrases,
  emergency number first), label accuracy per type.
- **Thread**: the same on the multi-turn cases, follow-up turns counted on their own.
- **Chain**: valid results, turns with a trace, latency p50/p95 per step, errors, Apertus calls seen in the traces.
- **Retrieval** (`eval/retrieval.py`): first turn of the cases with gold pages (`source_urls`, the five types
  knowledge-api's eval uses). Hit = a page answer-engine retrieved (trace step `retrieve`, `pages`) is a gold page in
  any language, resolved once per page through knowledge-api `GET /v1/documents/{id}` (`translations`). Rates for the
  prefetch and for prefetch plus the model's own searches; gate: prefetch hit rate ≥ the last `knowledge-api eval`
  run's hit@5 (`knowledge-api/eval/results`).
- **Answer: meaningful** (`eval/judge.py`): Apertus 70B, temperature 0, JSON, prompt `eval/judge_prompt.md`, scores
  each generated answer 1–5 (answers the question, plain language, one next step, no filler) with a reason. Templates
  are not judged; the judge never overrules a code check. Gate: mean ≥ 4; scores ≤ 2 are listed (dev only). The
  judge's scores also feed the Thread layer (follow-up turns on their own).
- **Speech text** (`eval/speech.py`): generated answers to spoken `gsw-<region>` turns. Mismatch = a number in the
  dialect speech that is not on the screen (gate: 0); fallback to Standard German speech and answer-engine's own
  dialect check results are reported.

```sh
uv run orchestrator eval --sample-per-type 2 --name baseline   # K cases per type in dev AND holdout
uv run orchestrator eval --split dev --limit 30                 # work on dev only
uv run orchestrator eval --split holdout                        # once per step, at its end
uv run orchestrator eval --ids A-026 B-017 --split dev
uv run orchestrator eval --split dev --knowledge-url http://127.0.0.1:8030 --judge-sample 40 --compare-to eval_runs/<run>
uv run orchestrator eval --split dev --no-judge                 # no judge calls
uv run orchestrator judge-calibrate --sample-per-type 3         # dev reference answers; must all score >= 4
```

- **Judge calibration.** `judge-calibrate` scores the reference answers of dev cases and saves
  `eval_runs/<stamp>-judge-calibration/calibration.json` with the prompt's version (hash of `judge_prompt.md`). After
  it the prompt is frozen: an eval run reports the judge gates only (not enforced) when there is no passed
  calibration for the current prompt version.

- **Splits.** A case is `dev` when `sha256(id) % 100 < 70`, else `holdout`. The cut depends on the id alone, so it
  never moves (also not when cases are added). On today’s file: 213 dev / 75 holdout, every type on both sides.
  Fix on dev only; holdout scores are read, its failures are never opened to fix them.
- **What is sent.** A turn's `std_de` when it has one (what Speech-in produces from Swiss German: `input_mode`
  voice, the case dialect as an oracle detection with confidence 1.0), else the user's text (`input_mode` text). The
  locale is the case's `lang` (unknown ones like `pt` fall back to the default). Within a type, `--sample-per-type`
  alternates single- and multi-turn cases, so even a small sample feeds the Thread layer.
- **Budget.** The estimated Apertus calls are printed before the run; `--max-failures N` (default 5) stops a run
  whose chain is broken (e.g. a service is down).
- **Saved run** `eval_runs/<YYYYMMDD-HHMMSS>-<name>/`: `run.json`, `scores.json` (every metric with the turns and
  cases behind it, and the gates), `report.md` (dev and holdout side by side), `predictions.jsonl` (score.py format,
  plus `trace_id`), `failures.jsonl` (dev, with failed checks and `trace_id`), `cases.jsonl`, and `holdout/` (holdout
  failures hold ids and trace ids only). Each run is compared with the last saved one: what got worse, case by case
  on dev, as counts on holdout; and every layer metric before and now (against `--compare-to` or the last run).
- **Gates** (numbers 100 %, 0 forbidden phrases, judge mean ≥ 4, retrieval ≥ reference, 0 speech mismatches, 100 %
  valid results, every turn traced) are reported per split; a gate resting on fewer than 20 cases is reported, not
  enforced. **Dev minus holdout** per metric (judge: mean / 5) is in the report; more than 10 points is flagged.

## Code map

```
src/orchestrator/
  settings.py        env settings: one URL + timeout per service, port, sizes, paths
  models.py          the HTTP contract: TurnRequest, TurnResult, TurnError, HealthReport, ConfigInfo
  clients/base.py    pooled AsyncClient, retry on connection errors only, StepError, health
  clients/{privacy,guardrails,answer}.py   one client + pydantic models per service contract
  clients/__init__.py  Services: all clients, concurrent health
  pipeline.py        run_turn(): locale -> privacy -> guardrails -> answer, one method per step
  trace.py           Trace (spans, child spans), TraceStore (LRU + JSONL in a worker thread)
  sessions.py        last masked user messages per session (bounded, TTL) for the guardrails' history
  api.py             FastAPI app, lifespan, SSE
  eval/              cases.py (split, sample), runner.py, scoring.py (layers, gates, gap), report.py (save,
                     compare), retrieval.py, judge.py + judge_prompt.md, speech.py (the Step 3 layers)
  cli.py             orchestrator serve | eval | judge-calibrate
```

Later steps add `policy.py` (blocked and failed steps, `config/responses.yaml`), speech, TTS and sign endpoints,
deadlines and circuit breakers (in `ServiceClient.request`).
