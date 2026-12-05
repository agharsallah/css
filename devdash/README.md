# devdash: developer dashboard of the voicebot

A read-only view of the whole system: what runs, what each turn did, what failed and why, what the evals say, and
what is configured. It reads the files the modules already write (traces, eval runs, logs, plan) and the services'
health endpoints. It never writes a file, never calls anything but `GET /health` (and the orchestrator's
`GET /v1/config`), and never opens a `.env` file.

| Folder | What |
|---|---|
| `server/` | FastAPI backend, port 8070 (`DEVDASH_PORT`). uv, depends on `css-config`. |
| `web/` | Vite + strict TypeScript, no framework, port 5190 (`DEVDASH_WEB_PORT`). Proxies `/api` to the backend. |

## Run it

`make up` at the repo root starts devdash (backend `devdash`, frontend `devdash_web` in the Procfile) with everything
else and opens it. Alone:

```bash
cd devdash/server && uv run devdash serve           # :8070, reads the repo it lives in
cd devdash/web && pnpm install && pnpm dev          # :5190, open http://127.0.0.1:5190
```

After `pnpm build` the backend serves `web/dist` itself, so `uv run devdash serve` alone is enough
(http://127.0.0.1:8070). The voicebot does not need to run: without it the traces, evals and plan still show, and
the service map shows every service as down.

## What it shows

| View | What |
|---|---|
| Overview | Service map (browser and MCP clients via mcp-server, orchestrator, Speech-in, privacy-filter, guardrails, answer-engine, knowledge-api, Apertus, tts-api, sign-api): lamps from `/health` and the orchestrator's circuit breakers, edges with calls, p95 and errors of the range; a live turn runs along its path. KPIs, turns over time (click a bar for its traces), where the time goes per step, newest error groups, latest eval gate, turns arriving now. |
| Traces | Every turn (its phases `speech_in`, `turn`, `tts` merged by trace id), virtual scrolling, filtered and sorted on the server (status, source `live` / `mcp` / `eval` / `dialects`, verdict, label, template, input, locale, dialect, failure, duration, text search over the masked text and ids). New turns arrive live. |
| Trace detail | Facts of the turn (with its client: `mcp:<name>/<version>` for a turn asked through mcp-server), masked text, what went wrong, span tree with a waterfall (model, tokens, timing, error and detail of the selected span), the JSONL record; previous / next turn of the conversation (`[` `]`). |
| Sessions | One row per conversation; the detail shows each turn with its labels, masked text and the memory hints the trace holds (slots, calculator inputs, pending question, retrieved pages). |
| Errors | Grouped like Sentry: per service and error kind from the traces, per normalised message or exception from the logs. Count, first and last seen, a histogram, the turns it hit. |
| Logs | `logs/<service>.log` of every service in one stream: service, level and text filters, follow mode, tracebacks fold under their line. |
| Stats | Latency p50/p95/p99 per step and over time, Apertus calls and tokens per turn (and a cost estimate with `DEVDASH_COST_PER_1K_TOKENS`), errors by service and kind, distributions by verdict, label, template, input, locale, dialect, guard rule, failed output checks, masked personal data. |
| Evals | Every scored run: the orchestrator quality gate (`orchestrator/eval_runs`), the dialect suite, judge calibrations, guardrails-eval (`runs/index.json`) and knowledge-api retrieval (`eval/results`). Run detail: gates per split, every layer dev against holdout with the gap, results by case type, latency per step, failures grouped by cause with links to their traces. Compare two runs (metric deltas, worse turns), and trends across runs. |
| Config & versions | Git (branch, commit, dirty files, recent commits), services and health checks, prompt versions (manifest against what answer-engine reports live), the judge prompt and whether its calibration matches, feature flags and models from `/health`, the orchestrator's `/v1/config`, locales, reviewed responses, devdash's settings and its sources' state. |
| Plan | `E2E_PLAN.md`: status per step, loop limits, steps with goal and notes, run log, decisions. |

Keys: `⌘K` command palette (views, a trace or session id, a search), `/` search, `j` `k` move in a table, Enter opens,
`g` then a letter goes to a view (`g t` traces, `g e` errors...). The time range (top bar) applies to every view and
stays in the URL, so every filtered view is a link. Light and dark theme from the brand tokens.

### Privacy and the no-overfitting rule

- Traces hold masked text only (after privacy-filter); devdash shows that and nothing else, always as text (the DOM
  builder never parses HTML). No audio is read.
- Holdout eval cases (`sha256(case id) % 100 >= 70`, the orchestrator's split): their trace text is replaced by
  `[holdout: hidden]` on the server, holdout failure rows are reduced to case id, turn and trace id, holdout example
  lists become counts, and `holdout/predictions.jsonl` is never read. `tests/test_holdout.py` crawls every endpoint
  for a marker planted in the holdout fixtures.

## Architecture

```
files under the repo ──▶ sources (poll, incremental) ──▶ in-memory indexes ──▶ /api/<source>/...  ──▶ web views
GET /health of each service ─┘                     └──▶ Hub (topics) ──▶ /api/stream (SSE) ──▶ one EventSource
```

- Traces: offsets per file, only new bytes are read (a partial last line waits for the next poll, a truncated file is
  read again), at most `DEVDASH_TRACE_MAX_ROWS` summaries in memory (oldest first out), the full record is read back
  by offset when a trace is opened. Filters, sorting, facets and stats run on the server.
- Logs: tail per file (rotation and truncation handled), the last 512 KB of an existing file at start, at most
  `DEVDASH_LOG_MAX_LINES` lines, tracebacks joined to their line, messages normalised (ids, numbers, quoted strings)
  into error signatures.
- Health: every service probed concurrently every 5 s (timeout 1.5 s); the orchestrator's `/health` adds its
  circuit breakers; a change is published live.
- SSE: topics `trace`, `log`, `health`, `eval`; each subscriber has a bounded queue (the oldest event is dropped when a
  slow browser falls behind); heartbeats every 15 s.

### The source interface

A source is one file in `server/src/devdash/sources/` and one line in `sources/__init__.py` (`SOURCES`):

```python
class MySource(Source):
    name = "mine"                       # routes under /api/mine
    poll_s = 5.0                        # refresh() runs this often in the background (0 = never)

    async def refresh(self) -> None: ...          # read what changed; publish live events: self.ctx.hub.publish(...)
    def routes(self, router: APIRouter) -> None:  # read-only GET routes
        router.get("/things")(self.things)
    def info(self) -> dict: ...                   # shown on the Config view
```

A source may use another through `self.ctx.source("traces")`. An eval provider adds `list_runs()`, `get_run(id)`,
`metrics(id)` and optionally `trend_series()`; the Evals view lists it, compares its runs and draws its trends without
a change elsewhere. Rules: read only, bounded memory, no secret read or shown, text returned as data.

Sources today: `traces`, `logs`, `errors`, `health`, `evals` (orchestrator eval runs, dialect suite, calibrations),
`guard` (guardrails-eval), `knowledge` (knowledge-api retrieval eval), `git`, `config`, `plan`.

### The log convention

One file per service: `logs/<service>.log` under the repo (`DEVDASH_LOG_DIR`), named like the services in the table
of the root README (`orchestrator`, `answer`, `guardrails`, `privacy`, `knowledge`, `speech_in`, `tts`, `sign`, `web`).
Any line format works: JSON lines (`level`/`levelname`/`severity`, `msg`/`message`/`event`, `ts`/`time`/`timestamp`), uvicorn
(`INFO:     127.0.0.1 - "GET /health HTTP/1.1" 200`), Python logging (`2026-12-05 10:00:00,123 ERROR name: text`) and
plain text (level guessed from the words). A `Traceback (most recent call last):` block belongs to the line before it.
`make up` and `make dev` write them: every process they start gets `logs/<name>.log` (its Procfile name, e.g.
`orchestrator`, `devdash_web`; the previous run's file becomes `<name>.log.1`, 10 MB cap), with the runner's own lines
(started, ready, exited with code N) as timestamped lines. A service started by hand writes nothing there;
`uv run orchestrator serve 2>&1 | tee ../logs/orchestrator.log` is enough for one.

## Settings (env, prefix `DEVDASH_`)

| Variable | Default | What |
|---|---|---|
| `DEVDASH_PORT`, `DEVDASH_HOST` | `8070`, `127.0.0.1` | backend |
| `DEVDASH_WEB_PORT` | `5190` | Vite dev server; `DEVDASH_API_TARGET` overrides where `/api` goes |
| `DEVDASH_REPO_ROOT` | the repo devdash lives in | every relative path below is under it |
| `DEVDASH_TRACE_DIR` | `orchestrator/traces` | JSONL traces, one file per day |
| `DEVDASH_EVAL_DIR` | `orchestrator/eval_runs` | quality gate, dialect suite and calibration runs |
| `DEVDASH_LOG_DIR` | `logs` | `<service>.log` files |
| `DEVDASH_GUARD_EVAL_DIR` | `guardrails-eval/runs` | its `index.json` |
| `DEVDASH_KNOWLEDGE_EVAL_DIR` | `knowledge-api/eval/results` | retrieval eval results |
| `DEVDASH_PLAN_FILE` | `E2E_PLAN.md` | the plan |
| `DEVDASH_ORCHESTRATOR_URL` | `http://127.0.0.1:8060` | its `/health` (breakers) and `/v1/config` |
| `DEVDASH_<SERVICE>_URL` | the README ports | one service's base URL, e.g. `DEVDASH_TTS_URL` |
| `DEVDASH_TRACE_MAX_ROWS` | `50000` | trace summaries in memory |
| `DEVDASH_LOG_MAX_LINES` | `20000` | log lines in memory |
| `DEVDASH_HEALTH_POLL_S`, `DEVDASH_HEALTH_TIMEOUT_S` | `5`, `1.5` | health probes |
| `DEVDASH_COST_PER_1K_TOKENS` | `0` | CHF per 1000 Apertus tokens for the cost estimate (0 = tokens only) |

## Tests

```bash
cd devdash/server && uv run pytest -q && uv run ruff check src tests   # offline: fixture repo + fake services
cd devdash/web && pnpm build                                          # typecheck + build
cd devdash/web && pnpm test:e2e                                       # Playwright, system Chrome
```

The end-to-end run writes a fake repo with `uv run devdash demo-data <dir>` (traces, two eval runs, a dialect suite,
a calibration, guardrails-eval and knowledge-api results, logs, a plan), starts the backend on it (port 8079) with
every service URL on a closed port, and the frontend on port 5191. It opens every view, filters traces, opens a
waterfall, compares two eval runs, and appends a trace (`devdash demo-append`) to see it arrive live.
`node e2e/shots.mjs <url> <dir> [light|dark]` screenshots every view of a running devdash.

## Proposed changes to other modules (not made here)

1. **Logs to files.** Done: `make up` / `make dev` (`scripts/dev.py`) write each process's output to
   `logs/<service>.log`, and `logs/` is git-ignored.
2. **Breaker counters in the orchestrator's `/health`.** devdash counts breaker openings only while it runs; the
   orchestrator could report `opened_total` and `last_opened_at` per service.
3. **Uptime and version in every `/health`.** `started_at` and the git commit of the running process would show
   stale processes (code changed, service not restarted) on the Config view; answer-engine already reports its
   prompt version, the others do not.
4. **tts-api `/health` like the others.** It answers on `/healthz` only, which devdash special-cases.
5. **Apertus usage in every span that calls it.** answer-engine reports `usage` for compose and understand; the
   privacy-filter and guardrails LLM calls carry no token counts, so tokens per turn are a lower bound.
6. **One trace record per turn.** A spoken turn writes up to three lines (`speech_in`, `turn`, `tts`) that can be
   far apart (one merged trace spans 32 minutes on the live data); a `phase_started_at` per phase, or a turn id
   that the speech phases reuse only within the same request, would make the merged duration meaningful.
7. **A read-only list endpoint in the orchestrator.** `GET /v1/traces` needs a `session_id`; a paged list would let
   devdash run against a remote orchestrator without file access.
