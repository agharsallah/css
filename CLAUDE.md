# CSS voicebot — working notes

Voicebot for Swiss health-insurance customers (Hack Apertus, challenge partner CSS). One folder per module.

| Folder | What |
|---|---|
| `config/` | **css-config**: configuration shared by every module (locale codes, insurance vocabulary, reviewed safe responses). See [config/README.md](config/README.md). |
| `detection-transcription/` | Speech-in: audio → language, dialect, Standard German text (`POST /v1/speech-in`, port 8001). pip + `requirements.txt`; on a laptop `STT_BACKEND=scribe-only` (ElevenLabs Scribe, no local model; `scripts/speech-in.sh`). |
| `tts-api/` | Speech-out: text → audio in a locale/dialect. uv, Docker. |
| `privacy-filter/` | Removes personal data from transcripts. uv. |
| `guardrails/` | Input guardrails: rules in code, then Apertus (verdict PASS or a safe response). uv. |
| `guardrails-eval/` | Test bench for the guardrails: Evals + our suites, scores, run history, dashboard. uv. |
| `bill-scan/` | The image path: photo of a bill + instruction → Image-in → confirm → Safety-in → Brain → Safety-out → Speech-out (`/v1/bill-scan/read`, `/confirm`). uv. |
| `apertus-client/` | Shared client for the Apertus LLM (reads `LLM_NAME`, `LLM_BASE_URL`, `LLM_API_KEY`). |
| `answer-engine/` | The Brain: grounded answers (screen + speech, dialect-checked), calculator, session memory (`POST /v1/answer`, port 8040). uv. |
| `orchestrator/` | Wires the services into one traced turn (privacy-filter → guardrails → answer-engine): `POST /v1/turn` (JSON or SSE), `/v1/transcribe`, `/v1/speech`, `/v1/sign/*`, `/health`, `/v1/config`, `/v1/traces`, port 8060; failure matrix, per-turn deadline, circuit breakers. `orchestrator eval` = the quality gate (dev/holdout, every layer), `orchestrator dialects` = the dialect suite. The browser talks only to it. uv. See [orchestrator/README.md](orchestrator/README.md). |
| `scrapping-pipeline/` | BAG corpus scraping and indexing. |
| `knowledge-api/` | Retrieval tool for the answering LLM: hybrid search over the BAG + css.ch corpus, plus curated cantonal / international pages in `corpus/supplements/` (`POST /v1/search`, port 8030). uv. See [knowledge-api/README.md](knowledge-api/README.md). |
| `sign-language/` | Sign language in: `backend/` = **sign-api** (`POST /v1/sign-in`, port 8050; MediaPipe landmarks → signs → German, uv), `frontend/` = front-camera web app (pnpm, Vite). DSGS first. See [sign-language/README.md](sign-language/README.md). |
| `web/` | The voicebot app (port 5180): avatar stage, conversation, one input bar (keyboard, push-to-talk / review-first voice, sign panel), and `trace.html` (audit view of a turn or a conversation). Vite + strict TypeScript, no framework, tokens only. Talks only to the orchestrator (`/api` proxy). See [web/README.md](web/README.md). |
| `avatar/` | 3D avatar (TalkingHead/three.js): `web/avatar.js` = `createAvatar(el) → {listen, think, speak, stop}` (used by `web/`), `web/app.js` = demo page. `.glb` files are git-ignored. |
| `ui-design-token/` | CSS brand tokens (colours, MuseoSans, spacing, motion) as CSS/TS/JSON. |
| `mycss-widget/` | Prototype Angular chat widget for a customer portal (✓/⚠ per sentence, "Mein Jahr" chart), OpenAPI specs, Java integration guide. pnpm. |
| `loadtest/` | Locust load test of answer-engine against a mock LLM (never the shared Apertus gateway). uv. |
| `offline/` | Air-gapped variant: local Apertus 8B GGUF, whisper, Piper; `check_offline.py` verifies every endpoint is local. |
| `Evals/` | Eval cases for the bot (`python3 Evals/build.py --check`). |
| `research/` | Experiments and their recorded runs. Do not refactor them; their keys match their results. |
| `Makefile`, `Procfile`, `scripts/` | Root commands: `make up` / `down` / `open` / `dev` / `check` / `health` / `eval-smoke` / `eval` (below); the Procfile is the one list of processes, ports and dashboards. `scripts/` = their stdlib-only helpers, tested by `python3 -m unittest discover -s scripts/tests`. |

## Shared configuration: the rule

If a value is needed by more than one module, it lives in `config/` and is read through `css_config`.
Never hard-code a locale code, dialect name or insurance term table in a module.

- `config/locales.yaml` — language and dialect codes.
- `config/glossary.yaml` — domain terms, organisations, places, read-back labels, STT prompts, negations.
- `config/responses.yaml` — reviewed safe responses (every non-PASS verdict and every failure: text per language,
  TTS tone, avatar style), read through `css_config.responses` by answer-engine and the orchestrator (and by `web/`
  at build time). `CSS_RESPONSES_FILE` = a scenario overlay.
- Module-specific settings (ports, model names, timeouts) stay in the module (env vars or its own config).

## Locales: how to use them

Codes are BCP-47 style. Swiss German dialects are `gsw-<canton>`:

| Code | id (show this to people) |
|---|---|
| `gsw-BS` | `Basel-gsw-BS` |
| `gsw-BE` | `Bern-gsw-BE` |
| `gsw-VS` | `Wallis-gsw-VS` |
| `gsw-LU` | `Innerschweiz-gsw-LU` |
| `fr-CH` | `French-fr-CH` |

Also `de-CH`, `de-DE`, `it-CH`, `en`, `gsw-ZH`, `gsw-AG`, `gsw-GR`, `gsw-SG`, and `gsw` (Swiss German,
region unknown: Speech-in only). Sign languages are `kind: sign`, input only: `sgg-CH` (DSGS) and `gsg-DE` (DGS).

```python
from css_config import locales

code = locales.resolve(user_input)   # any spelling -> "gsw-LU" (or None): "IS", "innerschweiz", "Innerschweiz-gsw-LU"
loc = locales.get(code)              # .label "Innerschweiz", .id "Innerschweiz-gsw-LU", .language "de", .kind, .safe_fallback
locales.for_language("fr")           # "fr-CH": whisper language -> default locale
locales.dialect_codes()              # Swiss German regions
```

- **Store and send codes** (`gsw-LU`), show `id`/`label`, **accept any spelling** via `resolve()`.
- In APIs the field is `locale`. Speech-in returns `locale` and `dialect.{locale,label,id,confidence}`;
  tts-api takes `locale` and lists them at `GET /v1/locales`.
- **Add a dialect or language:** edit `config/locales.yaml` only, then for speech output add
  `<code>: {providers: [...]}` to `tts-api/config/catalog.yaml` with a voice. Never repeat names or
  fallbacks in the catalog (startup fails).

## Commands

```bash
make up            # whole system: doctor, every process (Procfile), status table, dashboards in the browser (NO_OPEN=1)
make down          # stop what make up / make dev started (pids in .run/), nothing else
make open          # open the dashboards again: app, trace view, devdash, API docs, guardrails-eval, sign app
make doctor        # is this laptop ready? keys (names only), knowledge-api, Apertus, ports (SETUP.md)
make dev           # every service + web on its default port, one prefixed log (Procfile; leaves running ones alone)
make check         # every module's tests and lints, offline, in parallel; fails if any fails (~15 s warm)
make health        # the orchestrator's /health as a table (status, ms, circuit breaker per service)
make eval-smoke    # before a demo / after a prompt, model or config change: dev, 2 per type, no audio; exit 1 on a broken gate
make eval          # the full quality gate, both splits (holdout scored once per step); ~6000 Apertus calls, 10 clips + 3 round trips
```

```bash
cd config && uv run pytest                         # shared config
cd tts-api && uv run pytest && uv run ruff check src tests
cd privacy-filter && uv run pytest -m "not llm"
cd knowledge-api && uv run pytest -q && uv run ruff check src tests   # offline; `-m live` needs the tunnel
cd knowledge-api && uv run knowledge-api serve                        # :8030; `knowledge-api eval` = retrieval eval
cd answer-engine && uv run pytest -q && uv run ruff check src tests
python3 Evals/build.py --check
cd orchestrator && uv run pytest -q && uv run ruff check src tests     # offline; `uv run orchestrator serve` = :8060
cd orchestrator && uv run orchestrator eval --sample-per-type 2          # live chain + Apertus; runs in eval_runs/
cd mycss-widget && pnpm install && pnpm build                         # `pnpm start` = :4200, proxies to :8040 / :8000
cd loadtest && uv run uvicorn mock_llm:app --port 8099   # fake Apertus; then locust, see loadtest/README.md
python offline/check_offline.py [--probe]                              # air-gap check of the offline config
cd orchestrator && uv run orchestrator eval --full --split dev --dry-run  # the Apertus budget and what would not run
cd orchestrator && uv run orchestrator dialects --no-audio              # dialect suite against :8060 (no ElevenLabs call)
cd guardrails-eval && uv run pytest && uv run guard-eval run --target rules --data evals,probes   # free
cd sign-language/backend && uv run pytest -q && uv run ruff check src tests   # `uv run sign-api serve` = :8050
cd sign-language/frontend && pnpm install && pnpm build                 # `pnpm dev` = :5173, proxies to :8050
cd web && pnpm install && pnpm build        # token lint + typecheck + build; `pnpm dev` = :5180 (WEB_API_PROXY_TARGET, default :8060)
cd detection-transcription && pip install -r requirements.txt   # installs ../config too (GPU box)
scripts/speech-in.sh                                            # Speech-in on :8001, scribe-only (laptop)
```

- tts-api Docker: `docker build --build-context repo-config=../config -t tts-api .` (from `tts-api/`).
- uv modules depend on css-config with `[tool.uv.sources] css-config = { path = "../config", editable = true }`.
- Heavy models (whisper, Nemotron, dialect classifiers) run on Hugging Face Jobs, not on this laptop.
- `make up` = `scripts/up.py` (also `./run.sh`) on top of `scripts/dev.py`; both write each process's output to
  `logs/<name>.log` (git-ignored, read by devdash). `make dev` runs `scripts/dev.py`: stop one service (to see the failure matrix) and the rest keep running; bring it
  back with `python3 scripts/dev.py <name>`. `make dev ONLY="privacy guardrails"`, `make dev SKIP=speech_in`.
- Evals spend Apertus calls (printed first; `--max-calls` refuses a run above it) and, for the voice layers,
  ElevenLabs credits (`--audio-limit`, `--speech-out-limit`). Work on `dev`; holdout is scored once per step.

## Conventions

- Python: uv for projects; pnpm for any node/frontend work.
- Secrets live in each module's `.env` (git-ignored); never commit them.
- No Claude attribution lines in commits or PRs.
