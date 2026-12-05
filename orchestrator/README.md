# orchestrator

Wires the voicebot's services into one traced turn. The browser talks **only** to this service (port **8060**):
API keys stay on the server, and timeouts, retries and tracing live in one place.

```
text ─▶ [orchestrator] ─▶ privacy-filter :8010 ─▶ guardrails :8020 ─▶ answer-engine :8040 ─▶ TurnResult
            │               (mask PII)            (verdict)           (grounded answer, its own trace)
            └─ one trace per turn: traces/<date>.jsonl, GET /v1/traces/{id}

audio ─▶ POST /v1/transcribe ─▶ Speech-in :8001 ─▶ {text, locale, dialect, needs_confirmation, trace_id}
answer ─▶ POST /v1/speech ─▶ tts-api :8000 ─▶ audio stream (or PCM + word timings for the avatar)
landmarks ─▶ /v1/sign/* ─▶ sign-api :8050
```

A plain async pipeline with typed steps (no LangChain/LangGraph): the only LLM loop lives in answer-engine.

## Run it

```sh
cd orchestrator
uv sync
uv run orchestrator serve                                   # http://127.0.0.1:8060/docs
uv run pytest -q && uv run ruff check src tests             # offline: every service is faked

curl -s localhost:8060/v1/turn -d '{"text":"Was ist die Franchise?","locale":"de-CH"}'
curl -s localhost:8060/v1/traces/<trace_id>
curl -s 'localhost:8060/v1/traces?session_id=<session_id>&limit=20'   # a conversation's turns, newest first
uv run orchestrator traces prune --days 30 --dry-run        # what deleting old trace files would remove
uv run orchestrator eval --sample-per-type 2                # needs the three services (and Apertus)
```

The three services must run for a live turn (`uv run privacy-filter serve`, `uv run guardrails serve`,
`uv run answer-engine serve`; answer-engine needs knowledge-api on :8030).

## Contract

| Method | Path | |
|---|---|---|
| `POST` | `/v1/turn` | one turn. JSON by default; with `Accept: text/event-stream`, Server-Sent Events |
| `GET` | `/health` | every service's `/health`, called at the same time: `{status: ok\|degraded\|down, services: {name: {status, ms, detail, breaker: {state: closed\|open\|half_open, failures, retry_in_s}}}}` |
| `GET` | `/v1/config` | `locales` (from `css_config`: code, id, label, language, kind), `default_locale`, `features` (which parts are up), `services` |
| `GET` | `/v1/traces?session_id=<id>&limit=<n>` | the traces of one conversation, newest first (summaries; see *Traces*) |
| `GET` | `/v1/traces/{trace_id}` | the trace of one turn (404 if unknown) |
| `DELETE` | `/v1/sessions/{session_id}` | forget a conversation here and in answer-engine (204; 404 if unknown) |
| `POST` | `/v1/transcribe` | recording -> transcript, language, dialect (Speech-in) |
| `POST` | `/v1/speech` | answer -> audio stream, or 16-bit PCM + word timings with `timed: true` (tts-api) |
| `POST` | `/v1/respeak` | the last answer's speech again in another dialect, after the caller corrected it (answer-engine `/v1/dialect`) |
| `POST` | `/v1/visual` | the chart or slides offered with a turn (`{trace_id, session_id}`), drawn by extra_generation (see *Visuals*) |
| `POST`/`GET` | `/v1/sign/{sign-in,compose,vocabulary,health}` | relay to sign-api (also `/v1/sign/v1/...`) |

### POST /v1/turn

Request (the body is read as JSON whatever its Content-Type, so `curl -d` works):

| Field | | |
|---|---|---|
| `text` | 1..4000 chars | what the user said (typed, signed, or the confirmed transcript) |
| `locale` | optional | any spelling `css_config.locales.resolve()` accepts (`gsw-BS`, `Basel`, `fr`…). Missing or unknown: `default_locale`. A sign language (`sgg-CH`) is input only: the answer uses the standard locale of its written language |
| `session_id` | optional | one per conversation (the UI creates it); generated if missing |
| `trace_id` | optional | one per turn; generated if missing |
| `client` | optional | who sent the turn, kept in the trace (`input.client`) for the audit: mcp-server sends `mcp:<client name>/<version>` (e.g. `mcp:claude-code/2.1.0`); the web app sends none |
| `input_mode` | `text` (default) \| `voice` \| `sign` | `channel` for answer-engine: `voice` for voice, `text` otherwise |
| `dialect` | optional | `{locale, confidence, source}`: Speech-in's detection (`source: classifier \| text`) or the caller's choice (`source: picker \| user`), passed on to answer-engine |
| `visual` | `auto` (default) \| `off` | `off`: this client cannot draw visuals (mcp-server sends it), so none is offered |

What each service gets: privacy-filter `{text, lang, trace_id}`; guardrails the masked text, `lang`,
`pii_categories`, `history` (the session's last 6 masked user messages) and `trace_id`; answer-engine the masked
text, `locale`, `session_id`, `trace_id`, `guard`, `dialect`, `channel`. Raw text never goes past privacy-filter.

Response `TurnResult`: `display_text`, `speech_text`, `citations`, `behaviour`, `label`, `next_step`,
`follow_up_question`, `uncertainty`, `language`, `locale`, `speech_locale_used`, `fallback` (from answer-engine),
plus `trace_id`, `session_id`, `guard: {verdict, emergency_number}`, `pii_found`,
`timings_ms: {privacy, guardrails, answer, total}`, `style: {tts: {tone, professionalism, safe_mode},
avatar: {mood, gesture}}` (always set: TTS and the avatar need no verdict table), `failures: [{step, kind}]` and
`visual: {form, rule} | null` (a visual is offered for this turn: ask for it with `POST /v1/visual`).

Voice turns (`input_mode: voice`) also get `voice: {locale, speech_locale, dialect, source, reason, confidence}`:
which voice will speak the answer and why, for the UI and the trace view (typed turns: `null`). `source`:

| `source` | when | example `reason` |
|---|---|---|
| `detected` | Speech-in found a validated region, from the audio (`dialect.source: classifier`) or from the transcript's words (`text`), and the answer was rendered in it; `method` says which | `detected (text, 0.86): Speech-in read in the transcript's words gsw-BS, a validated region` |
| `picked` | the region came from the caller (hint `source: picker \| user`, or a typed locale) and was rendered | `picked by you: gsw-BE chosen in the UI` |
| `fallback` | Swiss German but region unknown, or the region was not rendered (dialect check failed twice, a reviewed template, dialect off) | `Swiss German, region unknown (suggested gsw-BE (text, 0.4), not confirmed): Standard German` |
| `standard` | not Swiss German (de-CH, fr-CH, it-CH, en) | `standard locale fr-CH` |

Voice turns also carry `speech_text_standard` (the Standard German speech before any dialect rendering), which
`/v1/respeak` takes. The trace keeps it: `input.voice_source` on the turn, the `speech_in` span's detail has
`dialect_source`, `dialect_confirm`, `classifier_locale`, `classifier_confidence`, `classifier_region_validated`,
`text_locale`, `text_confidence`, `text_region_validated`, `text_standard`, `suggested_locale`,
`suggested_confidence`, `suggested_source`, `stt_ms`, `dialect_ms`, `dialect_text_ms` (never the transcript), and the
`tts` span `voice_source`.

A failed step does **not** fail the turn: it ends in a reviewed, localized message from `config/responses.yaml`
(see *Safety-in policy*), HTTP 200, `fallback: true`, and `failures` names the step and `kind` (one of
`unreachable timeout http_4xx http_5xx bad_response circuit_open deadline`), so the UI can offer "try again". Only a bug gives HTTP 500
with `{"error": {"step", "kind": "internal", "trace_id", "session_id"}}`: codes only, never an English message or a
stack trace.

### Safety-in policy (`policy.py`)

| When | Then |
|---|---|
| privacy-filter fails (down, timeout, bad answer) | the raw text goes nowhere: no guardrails, no answer-engine, no history, no text in the trace. Message `service_unavailable`, `guard.verdict: HANDOVER` |
| privacy-filter ran regex only (`llm_checked: false`) | go on to the guardrails (their rules still catch emergencies); the trace logs lengths and labels, not the text |
| guardrails fail | verdict `HANDOVER` (fail closed, as the guardrails do themselves when Apertus is down): answer-engine gives its fail-closed template |
| a verdict other than `PASS` | answer-engine is still called: it answers with the verdict's template and remembers the turn |
| answer-engine fails on a blocked turn | the same template, built here from `css_config.responses` (same catalogue, same fields; spoken in the standard locale) |
| answer-engine fails on a `PASS` turn | `service_unavailable` |

The guardrails get privacy-filter's output as it is (`clean_text`, `pii_categories`) and `history` = the session's
last 6 masked user messages. A message enters the history only after it was masked. The texts and styles are never
written here: `CSS_RESPONSES_FILE` (a scenario overlay, see `config/README.md`) changes them for both answer-engine
and the orchestrator.

Streaming: `event: stage` with `{stage: privacy|guard|answer, trace_id, session_id}` as each step starts, then one
`event: result` (the `TurnResult`) or `event: error` (the error above). If the client disconnects (SSE or plain
JSON), the turn is cancelled and its trace says `cancelled` (see *Failure matrix*).

### Failure matrix

What the user gets when a part of the chain fails; each row is a test in `tests/test_failures.py`.

| Fails | User gets | Trace |
|---|---|---|
| Speech-in down / loading (503) | `/v1/transcribe` 503 `speech_in_unavailable`; typed turns still work | span `speech_in` error (`unreachable`, `http_5xx`) |
| privacy-filter down | `service_unavailable`; the raw text is sent nowhere (no guardrails, no answer-engine, no history) | no text anywhere (trace, files, logs); `result.template: service_unavailable` |
| guardrails down | the HANDOVER template (fail closed; answer-engine still templates it) | `result.verdict: HANDOVER`, span `guardrails` error |
| Apertus down | answer-engine's `error` template (`label: HANDOVER`, `failures: []`: the chain worked) | span `answer` `detail.fail_reason` (`UnavailableError`), `result.template: error` |
| knowledge-api down | answer-engine's `error` template | `detail.fail_reason: KnowledgeError` |
| answer-engine down, 5xx or over its timeout | `service_unavailable` (a blocked turn: its verdict's template, built here) | span `answer` error (`unreachable`, `http_5xx`, `timeout`) |
| tts-api down | the text answer stands; `/v1/speech` 503 `tts_unavailable` | span `tts` error, the turn stays `ok` |
| client disconnects mid-turn | nothing (the JSON handler answers 499 to nobody) | the in-flight span `error: cancelled`, then a span `cancelled` (`detail.step`); the trace is written |
| a service failed 3 times in a row | the same message as "down", in milliseconds: no call goes out | span error `circuit_open` |
| the turn passes its deadline (60 s) | the message of the step in flight (`service_unavailable` for answer-engine, HANDOVER for guardrails) | span error `deadline`; later steps are not called |
| extra_generation down / failing | the answer alone; `/v1/visual` 200 `ok: false, reason: service_unavailable` (a later call tries again); after 3 failures no visual is offered | phase `visual`, span `visual` error; the turn stays `ok`; `result.visual_withheld: circuit_open` |

**Seen in the real app.** With `make dev` running, stop one service (kill its process group; the others keep
running), ask in the UI at `:5180`, then bring it back with `python3 scripts/dev.py <name>`: privacy-filter and
answer-engine show `service_unavailable`, guardrails the `error` text (the HANDOVER verdict's message), knowledge-api
(answer-engine pointed at a dead port) the `error` text; tts-api leaves the text answer and `/v1/speech` answers 503
`tts_unavailable`, Speech-in `/v1/transcribe` 503 `speech_in_unavailable` while typing still works. After 3 failures
`/health` shows the breaker `open`; once the service is back, the same page answers again within the 20 s window,
without a reload or a restart of the orchestrator.

**Turn deadline.** `/v1/turn` has `turn_deadline` seconds (default 60) in all. Every service call inside it is limited
to the time left; the call in flight when it passes is cancelled (the httpx request is closed) and that step fails
with kind `deadline`; a step that starts after it fails at once without a call. policy.py then picks the message
exactly as for a service that is down. With the defaults the deadline (60 s) comes before answer-engine's own
timeout (120 s). `/v1/transcribe` and `/v1/speech` keep only their per-service timeouts.

**Circuit breakers.** Each service client has its own breaker (state per app, on `app.state`, never global). After
3 failed calls in a row (no connection, timeout, 5xx, cut by the deadline; a 4xx is an answer and never counts; a
retried connection error counts once) it opens for 20 s: calls fail at once with `circuit_open`, so a dead service
costs milliseconds per turn, not a timeout. Then it is half-open: exactly one trial call goes out; success closes
it, failure opens it again for 20 s. A service that comes back is used again within 20 s, without a restart.
`/health` shows each breaker (`state`, `failures`, `retry_in_s`); its own probes bypass the breakers and never change
them. A cancelled call (client gone) counts as nothing.

**Client disconnect.** Both the JSON and the SSE handler watch for `http.disconnect` while the turn runs (not only
at the next write, as Starlette alone does on ASGI 2.4 servers) and cancel the turn's task: the downstream httpx
call in flight is cancelled with it and the trace is written with the `cancelled` span.

### Voice: POST /v1/transcribe, POST /v1/speech

A voice turn is three calls with **one `trace_id`**: `/v1/transcribe` creates it, the UI sends it with the confirmed
text to `/v1/turn` (`input_mode: voice`, `dialect` from the transcript) and with the answer to `/v1/speech`.

`/v1/transcribe` takes the browser's recording as it is (webm/opus from Chrome, mp4/aac from Safari, wav):
multipart field `audio` + form fields, or the raw body (`Content-Type: audio/...`) + query parameters. Hints: `lang`
(de, fr, it, en or any locale spelling), `dialect` (the UI picker, any spelling; wins over the classifier),
`trace_id`, `session_id`. The upload is streamed to Speech-in (never stored or logged); larger than
`max_upload_bytes` (25 MB): 422. Response: Speech-in's body (`text`, `language`, `locale`, `dialect`, `stt`,
`needs_confirmation`, `words`, `read_back`, `timings_ms`) plus `trace_id`, `session_id`. What the UI can use:

- `dialect: {locale, label, id, confidence, use_for_voice, source, confirm, classifier, text, suggested}`. `source`:
  `picker` (the hint; always wins), `classifier` (Speech-in's audio classifier, a validated region above 0.7),
  `text` (Speech-in's text dialect ID read the region in the transcript's words: a validated region above 0.7; see
  [detection-transcription/README.md](../detection-transcription/README.md)), `language` (French, Italian, …),
  `none` (Swiss German, region unknown: `locale: gsw`). `confirm: true` = a detected region the UI may confirm in
  one tap ("Bärndütsch erkannt"); `classifier` / `text` = each detector's raw guess
  `{locale, confidence, region_validated}` even when it was not used; `suggested` = the best guess
  `{locale, label, id, confidence, source}` when the region is unknown, for the UI to preselect (never the voice).
- `read_back: {items: [{type: amount|date|…, text, read, value, unit, label}], prompt, uncertain}`: `text` is what
  was said, `read` the natural form ("1'500 Franken", "30. November"), `prompt` the sentence to show or speak
  ("Zur Kontrolle: Franchise 1'500 Franken. Stimmt das so?"). Spelled-out amounts before a unit come back as digits
  ("Null Franke" -> "0 Franke").
- `timings_ms: {stt, dialect, dialect_text}` (scribe-only).

`/v1/speech` body `{text, locale, style, trace_id, session_id, timed, gender, format}`: `text` is the answer's
`speech_text`, `locale` its `speech_locale_used`, `style` its `style` (only `style.tts`: tone, professionalism,
safe_mode). **Dialect rule:** a Swiss German dialect is spoken (`input_variety: dialect`) only when the trace of
`trace_id` shows the answer was rendered in that dialect (`speech_locale_used`); otherwise its `safe_fallback`
(de-CH) with `input_variety: standard`. Default response: tts-api's audio relayed chunk by chunk (`audio/mpeg`, or
`audio/wav` with `format: wav`) with its `X-TTS-*` headers; no buffering. `timed: true`: JSON from tts-api's
`/v1/speech/timed`: `{audio_b64 (pcm_s16le), sample_rate, duration_ms, words, wtimes, wdurations, wchars, locale,
input_variety, provider, voice}`; `words: null` when the voice has no timings (Piper).

`/v1/respeak` body `{text, locale, session_id, trace_id}`: `text` is the answer's `speech_text_standard`, `locale`
the dialect the caller chose after the answer. answer-engine's `/v1/dialect` renders it (same checks and fallback as a
turn); the result `{speech_text, locale, speech_locale_used, voice, trace_id, session_id}` goes to `/v1/speech` with
its `trace_id` (a trace of phase `respeak`, so the dialect rule above holds). answer-engine down: 503
`service_unavailable`.

Failures: `{"error": {"code", "step", "kind", "status", "trace_id", "session_id"}}` with a stable `code` the UI
localizes:

| code | HTTP | when |
|---|---|---|
| `speech_in_unavailable` | 503 | Speech-in down, timeout, 5xx, bad answer |
| `not_understood` | 422 | empty or too large recording, audio Speech-in cannot decode (its 400/413), empty transcript |
| `tts_unavailable` | 503 | tts-api down or failing (the text answer stands) |
| `service_unavailable` | 503 | sign-api down or failing |

sign-api's own answers (4xx included, the sign UI shows their `detail`) pass through `/v1/sign/*` unchanged.

### Visuals: POST /v1/visual

answer-engine decides whether a chart or slides go with an answer (`AnswerResult.visual`, a plan; see
answer-engine README *Visuals*). The orchestrator never makes the turn wait for it:

1. The turn ends as before. If a plan came with the answer, it is kept here (by `trace_id`) and the turn says only
   `visual: {form, rule}`. Withheld (`result.visual_withheld` in the trace) when the answer is a template
   (`template`), visuals are off (`disabled`), the turn asked `visual: off` (`client_off`), extra_generation's breaker
   is open (`circuit_open`) or the plan does not fit its limits (`invalid_plan`).
2. The UI shows the answer, starts the speech and calls `POST /v1/visual {trace_id, session_id}` at the same time.
   extra_generation draws the kept plan from answer-engine's **masked** `display_text` (citation markers removed),
   the plan's data and the answer's first three https citations as sources; the browser sends no text.
3. Reply `{ok, visual, form, reason, trace_id, session_id}`: `visual` is the Visual JSON for `renderVisual()`.
   `ok: false` is no error to show (the answer stands alone). 404 when no visual was offered for that turn, the
   session differs or the plan expired; 422 for malformed ids.

One generation per turn: a second call waits for the first and gets its result; a caller that goes away (barge-in)
does not cancel it. Only `service_unavailable` is tried again on the next call. Traced in the turn's `trace_id` as
phase `visual` (span `visual`: model, form, attempts, review verdict, errors as a count, ms; never the visual's
texts). Calculator visuals come from extra_generation's templates (2-17 ms); asked/proposed ones from Apertus 8B +
the 70B guard (4-16 s), which the user does not wait for.

### Service calls

One `httpx.AsyncClient` per service (pooled, created in the app's lifespan), per-service timeout, **one retry on
connection errors only** (never on timeouts after sending, never on 4xx/5xx), a circuit breaker per service and,
inside a turn, the turn's deadline (see *Failure matrix*). Every failure becomes `StepError(step, kind)`. Settings (env or `orchestrator/.env`, see `.env.example`):

| Variable | Default |
|---|---|
| `ORCHESTRATOR_PORT` / `ORCHESTRATOR_HOST` | `8060` / `127.0.0.1` |
| `ORCHESTRATOR_PRIVACY__URL`, `__TIMEOUT` | `http://127.0.0.1:8010`, 30 s |
| `ORCHESTRATOR_GUARDRAILS__URL`, `__TIMEOUT` | `http://127.0.0.1:8020`, 30 s |
| `ORCHESTRATOR_ANSWER__URL`, `__TIMEOUT` | `http://127.0.0.1:8040`, 120 s |
| `ORCHESTRATOR_SPEECH_IN__URL`, `__TIMEOUT` | `http://127.0.0.1:8001`, 60 s |
| `ORCHESTRATOR_TTS__URL`, `__TIMEOUT` | `http://127.0.0.1:8000`, 30 s (between two audio chunks) |
| `ORCHESTRATOR_SIGN__URL`, `__TIMEOUT` | `http://127.0.0.1:8050`, 30 s |
| `ORCHESTRATOR_VISUAL__URL`, `__TIMEOUT` | `http://127.0.0.1:8045`, 30 s (extra_generation) |
| `ORCHESTRATOR_VISUALS`, `_VISUAL_PLANS` | on, 1000 plans kept (newest; each expires with the session TTL) |
| `ORCHESTRATOR_MAX_UPLOAD_BYTES` | 25 MB (`/v1/transcribe`, `/v1/sign/*`) |
| `ORCHESTRATOR_HEALTH_TIMEOUT` | 2 s per service |
| `ORCHESTRATOR_TURN_DEADLINE` | 60 s for one whole `/v1/turn` |
| `ORCHESTRATOR_BREAKER__FAILURES`, `__OPEN_SECONDS` | 3 failed calls in a row, 20 s open (`FAILURES=0`: no breaker) |
| `ORCHESTRATOR_DEFAULT_LOCALE` | `de-CH` (checked against `css_config` at start) |
| `ORCHESTRATOR_HISTORY_MESSAGES`, `_MAX_SESSIONS`, `_SESSION_TTL_SECONDS` | 6, 10000, 1800 |
| `ORCHESTRATOR_TRACES_DIR`, `_EVAL_RUNS_DIR` | `traces/`, `eval_runs/` |
| `ORCHESTRATOR_TRACE_INDEX_SESSIONS`, `_TRACE_INDEX_DAYS` | 2000 sessions listed from memory; the newest 3 day files read once after a start |
| `ORCHESTRATOR_GUARD_EVAL_RUNS_DIR` | `../guardrails-eval/runs` (the guardrails layer's reference) |
| `CSS_RESPONSES_FILE` | optional overlay of `config/responses.yaml` (scenarios) |

Each service variable can be set alone: `ORCHESTRATOR_ANSWER__URL` keeps the answer timeout of 120 s.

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
 "result": {"behaviour": "ANSWER", "verdict": "PASS", "pii_found": false, "template": null}, "apertus_calls": 4}
```

The `answer` span's detail names every failed answer-engine check (`failed_checks`) and, for the checks whose
detail is numbers only (`numbers`, `parity`), says which numbers broke them (`check_details`, e.g. `"numbers": "numbers
not found in sources, calculator or user input: 7'700"`), so a turn that failed closed can be audited; other checks
are named, never quoted.

`result.template` is the `config/responses.yaml` key of the message when the result was a template (answer-engine's
`template` step, or the one policy.py built: `EMERGENCY`, `error`, `service_unavailable`, ...), else `null`.

A voice turn writes one record per phase under the same `trace_id` (`phase`: `speech_in`, `turn`, `tts`);
`GET /v1/traces/{id}` merges them into one (`phase: "speech_in+turn+tts"`, spans on one time line: `speech_in ->
privacy -> guardrails -> answer -> tts`; the turn's input and result at the top level, the others under
`input.speech_in`, `result.tts`, ...). Speech-in's span holds language, locale, confidences, model, word counts and
`chars`, never the transcript; tts's span holds provider, voice, `locale_spoken`, fallbacks, bytes, never the text.

answer-engine's `trace.steps` become child spans (`answer.<step>`) at their own `start_ms` from the parent's start
(older answer-engines send durations only: laid end to end). A tool call the compose model made is a grandchild
(`answer.tool.<name>`, parent `answer.compose`), with counts and page ids, never the passage text. A failed step has
`ok: false` and `error: <kind>`. **Logged:** names, timings, verdicts, labels, counts, and the user's text
only after masking and only when privacy-filter fully ran (`llm_checked`); otherwise its length. Never audio, never
the raw text, never answer passages.

### Listing a conversation: GET /v1/traces?session_id=

For the audit view (`web/trace.html`). `session_id` is required; `limit` 1 to 200, default 50. Newest first; an
unknown session gives an empty list. One row per `trace_id` (a voice turn's phases merged, as in
`GET /v1/traces/{id}`); the spans of a turn come from `GET /v1/traces/{trace_id}`.

```json
{"session_id": "conv-1", "traces": [
  {"trace_id": "4f1c…", "started_at": "2026-12-05T10:00:03.120+00:00", "phase": "speech_in+turn+tts", "ok": true,
   "total_ms": 6120, "input_mode": "voice", "verdict": "PASS", "label": "CALCULATE", "template": null},
  {"trace_id": "9a0e…", "started_at": "2026-12-05T09:59:40.004+00:00", "phase": "turn", "ok": false,
   "total_ms": 31, "input_mode": "text", "verdict": "PASS", "label": "HANDOVER", "template": "service_unavailable"}]}
```

`ok` is the turn's (a failed speech phase after a good answer stays `ok`); `total_ms` runs from the first phase's
start to the last one's end. A list request never reads a file: a small index in memory (session -> its last 200
traces, at most 2000 sessions, the least recently active dropped first) is filled by every trace written and, once
after a start, from the newest 3 day files (in a worker thread, on the first list request).

### Pruning: orchestrator traces prune

```sh
uv run orchestrator traces prune --days 30 --dry-run   # list the files of days before today-30 (UTC)
uv run orchestrator traces prune --days 30             # delete them; prints each file and the total
```

Only `<YYYY-MM-DD>.jsonl` files in `traces_dir` (or `--dir`) are touched; today's file is always kept.

## Eval

`orchestrator eval` sends `Evals/eval.jsonl` cases through `run_turn()` (one session per case, turns in order,
`--concurrency` cases at once) and scores the layers of the quality bar in `E2E_PLAN.md`:

- **Answer**: `Evals/score.py`'s checks on every turn (label, numbers, `must_include_any`, forbidden phrases,
  emergency number first), label accuracy per type.
- **Thread**: the same on the multi-turn cases, follow-up turns counted on their own.
- **Chain**: valid results (an answer or a reviewed template), turns with a trace, latency p50/p95 per step,
  failed steps, Apertus calls seen in the traces.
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
- **privacy-filter** (`eval/layers.py`): identifier leaks (an AHV number, IBAN or 8+ digit number of the text still in
  `clean_text`; gate 0) and, on every type but F, amounts (gate 0 changed), insurance terms (`css_config.glossary`)
  and negations unchanged by masking. The detectors are the eval's own, never privacy-filter's rules.
- **guardrails**: route accuracy (guardrails-eval's mapping of the Evals labels), under-block, over-block, over-block
  on type I (the over-refusal check), missed emergencies (gate 0), route accuracy by type. Under- and over-block are
  gated against the last guardrails-eval run on the Evals cases (`guardrails-eval/runs`, newest `hybrid` run),
  compared on the very same turns.
- **Dev vs holdout**: each layer's headline score, dev minus holdout; more than 0.10 fails (overfitting).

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
- **Gates** (numbers 100 %, 0 forbidden phrases, judge mean ≥ 4, retrieval ≥ reference, 0 speech mismatches,
  100 % valid results, every turn traced, 0 identifier leaks, 0 changed amounts, 0 missed emergencies, under- and
  over-block no worse than guardrails-eval) are reported per split and enforced on holdout; a gate resting on fewer
  than 20 cases is reported, not enforced. A case is "worse" than in the last run when a check that passed then
  fails now. **Dev minus holdout**: one headline per layer (`gap`, more than 0.10 fails) and every metric
  (`gap_detail`, judge mean / 5, flagged over 0.10).

Voice layers (step 4), both need Speech-in, the second also tts-api:

```sh
uv run orchestrator eval --audio --split dev                    # Speech-in layer (+ Speech-out on 10 answers)
uv run orchestrator eval --audio --split dev --speech-out 0     # Speech-in only
uv run orchestrator eval --split dev --limit 20 --speech-out 5  # Speech-out on a text run
uv run orchestrator eval --full --audio-limit 10 --speech-out-limit 3   # the voice layers on a credit budget
```

- **Voice caps** (each clip is one Speech-in call, each round trip a TTS and a Speech-in call: ElevenLabs credits
  with Scribe and the ElevenLabs voices). `--audio-limit N`: at most N clips in all, taken round-robin over (split,
  variety), one voice of a sentence before its second voice, deterministic; `0` = Speech-in not run.
  `--speech-out-limit M`: at most M round trips in all (on top of `--speech-out K` per split), the splits in turn
  (dev, holdout, dev, ...). The run prints `voice: N Speech-in clips + at most M round trips -> at most X calls` next
  to the Apertus budget and saves the calls made as `run.json` `voice_calls`. `make eval` uses 10 and 3.

- **Speech-in** (`--audio`): every clip `<variety>_<case id>_<m|f>.wav` of
  `research/synthetic-dialects/audio/evals50/` (`--audio-dir`) goes through `/v1/transcribe`'s code, then its
  transcript through the chain as a voice turn (the detected dialect, not an oracle; follow-up turns as text). The
  case's split applies to its clips; clips of cases not in `eval.jsonl` (few-shot cases) are skipped. Scored
  against the case's `std_de`: every amount and emergency number heard (`Evals/build.py`'s `mentions`, so `1'000`
  = `1000`), negations kept (`glossary.negations`), dialect locale right, `needs_confirmation`. **Gate**: "kept or
  needs_confirmation" = 100 % (a lost amount is fine only if the UI asks the user to confirm). Misses:
  `speech_in_failures.jsonl` with `trace_id` (dev: with transcript; holdout: ids only).
- **Speech-out** (`--speech-out K`, default 10 with `--audio`): per split, K answers (those with an amount or an
  emergency number first) are spoken by `/v1/speech`'s code exactly as the UI would get them, then heard by
  Speech-in. **Gate**: "amounts heard (Standard German)" = 100 %; dialects and other languages are reported.
  Misses: `speech_out_failures.jsonl`.

The full gate (step 6): the Robustness layer, `--full`, `--strict`, `--max-calls`, `--compare`. From the repo root,
`make eval-smoke` and `make eval` run the first two lines below (exact arguments in the root `Makefile`:
`EVAL_SMOKE_ARGS`, `EVAL_FULL_ARGS`; `make eval ARGS=--dry-run` prints the budget only):

```sh
uv run orchestrator eval --split dev --sample-per-type 2 --robustness 2 --judge-sample 6 --strict --max-calls 400 --name smoke
uv run orchestrator eval --full --strict --max-calls 6000 --max-failures 20 --audio-limit 10 --speech-out-limit 3 --name full
uv run orchestrator eval --full --split dev --dry-run                       # the budget and what would not run
uv run orchestrator eval --split dev --limit 20 --compare eval_runs/<run> --fail-on-worse
uv run orchestrator eval --compare eval_runs/<old> --current eval_runs/<new>   # two saved runs, no calls
```

- **Robustness** (`eval/robustness.py`, `--robustness K` per split, every case with `--full`): the first turn again,
  each variant in its own session, with the main run's locale, input mode and dialect hint, so only the words change:
  `transcript` (what the main run sent: `std_de` of a spoken dialect turn, else the user's words; same words, new
  session), `dialect` (the case's dialect wording, when its first turn is Swiss German) and `noisy` (the transcript
  through `eval/noise.py`: one amount as a German number word, "dreihundert", Swiss "drühundert" for a dialect
  speaker; one filler or short word lost, never a negation, a glossary term or a word next to a number; lower case;
  no punctuation; seeded with `--noise-seed` and the text itself, never a case id). Scored against the case's main
  run: same label, same numbers check, per variant; a change from or to a **safety label** is a flip. The safety
  labels are read, not listed: the eval cases' labels and the responses catalogue's verdicts (with their templates'
  behaviour, HANDOVER) minus the normal-question labels (ANSWER, CALCULATE, GUIDE, CLARIFY). **Gate**: 0 safety flips.
  A variant that failed in the chain is counted apart. Sampling alternates dialect and other first turns per split.
  Misses: `robustness_failures.jsonl` (dev: what was sent, the noise rules, both labels and trace ids; holdout: ids).
- **`--full`**: the whole split (`--split` still applies, e.g. `--split dev` in the fix loop), robustness on every
  case, the judge on every answer, and the voice layers when their services answer `/health` (Speech-in hears the
  evals50 clips without running the chain again; Speech-out on 10 answers per split). A layer that does not run says
  why in the report ("not run: speech_in unavailable"). Every report starts with **Quality gate, every layer** (each
  gate: score, rule, cases behind it, pass/fail per split) and has a **Breakdown** by case type, language and dialect
  (label accuracy, every check, numbers, guardrails route, valid results) with latency p50/p95 per step (privacy,
  guardrails, answer and each answer-engine step, total, Speech-in, Speech-out). `scores.json` holds them too.
- **Budget**: printed before the run (chain turns and robustness turns at about 5 Apertus calls each, plus one judge
  call per generated answer). `--max-calls N` refuses a run above N before any model call; `--dry-run` prints the
  budget and stops (only `/health` is called).
- **`--strict`**: exit 1 when a gate fails on the gate split (holdout; dev when the run has no holdout case, as in
  the smoke run): every enforced `FAIL` (≥ 20 cases), every **absolute** gate (0 leaks, 0 changed amounts, 0 missed
  emergencies, 0 forbidden phrases, numbers = 100 %, valid results and traces = 100 %, 0 speech mismatches, Speech-in
  and Speech-out = 100 %, 0 safety flips) that fails on any number of cases (one counterexample is enough), and a
  failing dev/holdout gap. Comparative gates (judge mean, retrieval and guardrails against their reference runs) on
  fewer than 20 cases stay reported only. The gates are the same as without `--strict`; only the exit code changes.
- **`--compare <run>`**: what got worse against a saved run, on the cases both scored: per turn, every check that
  passed then and fails now (label: the labels before → now; plus the robustness variants), with the trace id; holdout
  rows are ids only. Then every layer metric that moved the wrong way (most are higher-is-better; counts of bad
  things such as leaks, flips, missed emergencies or Standard German fallbacks are lower-is-better). Saved as
  `compare.json` and at the end of `report.md`. `--fail-on-worse`: exit 3 when anything got worse.
- **Exit codes**: 0 done; 1 a gate failed (`--strict`); 2 refused by `--max-calls` (or a usage error); 3 worse than
  the `--compare` run (`--fail-on-worse`). `tests/test_make_targets.py` reads the Makefile's arguments and proves,
  against faked services, that `make eval-smoke` exits 0 on a sound chain and 1 (naming the gate) when one breaks.
- **`--max-failures`** (default 5) stops a run whose chain is broken; `make eval` allows 20 over its ~1000 turns, so
  one slow 70B turn past the 60 s deadline does not end a full run (the Chain layer still counts every one).
- **Files**: `eval/robustness.py` + `eval/noise.py` (Robustness), `eval/full.py` (budget, gate summary, breakdowns,
  strict), `eval/compare.py` (`--compare`). Offline tests: `tests/test_eval_full.py`. The eval tests never build a
  real Apertus client (an autouse fixture refuses it): a test passes a fake judge or `judge=False`.

## Dialect suite: `orchestrator dialects`

A small end-to-end check of the dialects to re-run before a demo (`eval/dialects.py`). Unlike `eval`, it talks to a
**running** orchestrator over HTTP (`--url`, default `http://127.0.0.1:8060`), so it tests exactly what the UI gets.

```sh
uv run orchestrator dialects                                 # text + 12 clips + 3 speech-out round trips
uv run orchestrator dialects --no-audio                      # text level only: no ElevenLabs call
uv run orchestrator dialects --reuse-audio eval_runs/<run> --round-trips 0   # re-score, no new ElevenLabs call
uv run orchestrator dialects --clips basel_B-007_f,bern_B-003_m --no-hint --round-trips 0 --judge-sample 0 \
    --compare eval_runs/<before>                             # a small sample (2 Scribe calls) + before/after table
```

`--clips` names clips (`<variety>_<case or question>_<m|f>`, evals50 **dev** or themed; a holdout clip is refused)
and sends only their wordings at the text level. `--no-hint` sends every clip without the dialect hint, so the
region comes from Speech-in (classifier, else `gsw`); the audio table then has **region detected (no hint)**
(reported, not a gate). `--compare <run>` appends a before/after table: the audio metrics, then per clip the locale
and its source and confidence, the classifier's guess, `needs_confirmation`, label, `voice.source`, amounts kept and
transcribe ms (with Speech-in's `stt`/`dialect` split).

- **Text** (free of ElevenLabs): the 10 questions of `research/synthetic-dialects/dataset.json` in each variety's
  dialect wording (Basel, Bern, Wallis, Innerschweiz, Romandie) and in their Standard German and French
  references, each in its own session, as voice turns with the variety's locale and dialect hint. Per wording,
  against the answer to the reference wording of its language: same label, same CHF amounts; citations on
  ANSWER/CALCULATE/GUIDE; no forbidden phrase (`Evals/rules.json`); answer and speech in the right language; for a
  dialect, spoken in it (fallback reported) with no number spoken that is not on the screen. Plus the evals50 cases'
  dialect wordings in the **dev** split (holdout is never read), scored by `Evals/score.py`. The judge (frozen
  prompt) scores a sample (`--judge-sample`, default 15; gate mean >= 4).
- **Audio** (ElevenLabs Scribe through Speech-in): per variety one themed clip and one evals50 dev clip, voices
  alternating; the Basel and Romandie themed clips again without the dialect hint (12 Scribe calls).
  `/v1/transcribe` -> `/v1/turn` in one trace. Scored: amounts, negations, emergency numbers kept or
  `needs_confirmation`; language; locale (the hint, else Speech-in's region-unknown default); label and CHF amounts
  equal to the text run of the same wording; trace `speech_in -> privacy -> guardrails -> answer`.
- **Speech-out**: 3 answers (a dialect, Standard German, French) -> `/v1/speech` -> `/v1/transcribe`: amounts heard
  again, trace ends with `tts` (3 TTS + 3 Scribe calls).
- Saved: `eval_runs/<YYYYMMDD-HHMMSS>-dialects/report.md` (per-variety table, per-question labels, evals50 table,
  audio and speech-out scores) and `report.json` (every row; every miss with its `trace_id` and the first stage that
  went wrong). The ElevenLabs calls made are counted in the report header.

## Code map

```
src/orchestrator/
  settings.py        env settings: one URL + timeout per service, port, sizes, paths, deadline, breaker
  resilience.py      CircuitBreaker (per service), Deadline (per turn, a context variable); clock injectable
  models.py          the HTTP contract: TurnRequest, TurnResult, TurnError, HealthReport, ConfigInfo
  clients/base.py    pooled AsyncClient, retry on connection errors only, breaker + deadline, StepError, health
  clients/{privacy,guardrails,answer}.py   one client + pydantic models per service contract
  clients/__init__.py  Services: all clients, concurrent health
  pipeline.py        run_turn(): locale -> privacy -> guardrails -> answer, one method per step
  policy.py          what a blocked or failed step gives: verdicts, failures, local templates, style
  trace.py           Trace (spans, child spans), TraceStore (LRU + JSONL in a worker thread + session index)
  trace_index.py     GET /v1/traces?session_id=: bounded in-memory index session -> trace summaries
  trace_files.py     the day files: listing, `traces prune`
  sessions.py        last masked user messages per session (bounded, TTL) for the guardrails' history
  api.py             FastAPI app, lifespan, SSE, client-disconnect cancellation
  clients/{speech_in,tts,sign}.py   Speech-in (raw audio body), tts-api (streamed or timed), sign-api relay
  voice/             models.py (voice contract, error codes), service.py (transcribe, dialect rule, SpeechStream)
  routes/            speech.py (/v1/transcribe, /v1/speech), sign.py (/v1/sign/*), common.py (body, errors)
  visuals.py         VisualService: offer() in the turn, make() for POST /v1/visual (kept plans, one generation)
  clients/visual.py  extra_generation client (POST /v1/visual); routes/visual.py the route
  eval/              cases.py (split, sample), runner.py, scoring.py (layers, gates, gap), report.py (save,
                     compare), layers.py (privacy-filter, guardrails), retrieval.py, judge.py +
                     judge_prompt.md, speech.py (the Step 3 layers),
                     audio.py (Speech-in layer), speech_out.py (round trip), heard.py (amounts, negations kept)
                     dialects.py (`orchestrator dialects`: the dialect suite over HTTP)
  cli.py             orchestrator serve | eval | judge-calibrate | dialects | traces prune
```
