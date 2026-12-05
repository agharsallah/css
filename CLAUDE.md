# CSS voicebot — working notes

Voicebot for Swiss health-insurance customers (Hack Apertus, challenge partner CSS). One folder per module.

| Folder | What |
|---|---|
| `config/` | **css-config**: configuration shared by every module (locale codes, insurance vocabulary). See [config/README.md](config/README.md). |
| `detection-transcription/` | Speech-in: audio → language, dialect, Standard German text (`POST /v1/speech-in`). pip + `requirements.txt`. |
| `tts-api/` | Speech-out: text → audio in a locale/dialect. uv, Docker. |
| `privacy-filter/` | Removes personal data from transcripts. uv. |
| `guardrails/` | Input guardrails: rules in code, then Apertus (verdict PASS or a safe response). uv. |
| `guardrails-eval/` | Test bench for the guardrails: Evals + our suites, scores, run history, dashboard. uv. |
| `bill-scan/` | The image path: photo of a bill + instruction → Image-in → confirm → Safety-in → Brain → Safety-out → Speech-out (`/v1/bill-scan/read`, `/confirm`). uv. |
| `apertus-client/` | Shared client for the Apertus LLM (reads `LLM_NAME`, `LLM_BASE_URL`, `LLM_API_KEY`). |
| `answer-engine/` | The Brain: grounded answers (screen + speech, dialect-checked), calculator, session memory (`POST /v1/answer`, port 8040). uv. |
| `orchestrator/` | Wires the services into one traced turn (privacy-filter → guardrails → answer-engine): `POST /v1/turn` (JSON or SSE), `/health`, `/v1/config`, `/v1/traces/{id}`, port 8060; `orchestrator eval` = end-to-end eval (dev/holdout). The browser talks only to it. uv. See [orchestrator/README.md](orchestrator/README.md). |
| `scrapping-pipeline/` | BAG corpus scraping and indexing. |
| `knowledge-api/` | Retrieval tool for the answering LLM: hybrid search over the BAG + css.ch corpus, plus curated cantonal / international pages in `corpus/supplements/` (`POST /v1/search`, port 8030). uv. See [knowledge-api/README.md](knowledge-api/README.md). |
| `sign-language/` | Sign language in: `backend/` = **sign-api** (`POST /v1/sign-in`, port 8050; MediaPipe landmarks → signs → German, uv), `frontend/` = front-camera web app (pnpm, Vite). DSGS first. See [sign-language/README.md](sign-language/README.md). |
| `web/` | The voicebot app (port 5180): avatar stage, conversation, one input bar (keyboard, push-to-talk / review-first voice, sign panel). Vite + strict TypeScript, no framework, tokens only. Talks only to the orchestrator (`/api` proxy). See [web/README.md](web/README.md). |
| `avatar/` | 3D avatar (TalkingHead/three.js): `web/avatar.js` = `createAvatar(el) → {listen, think, speak, stop}` (used by `web/`), `web/app.js` = demo page. `.glb` files are git-ignored. |
| `ui-design-token/` | CSS brand tokens (colours, MuseoSans, spacing, motion) as CSS/TS/JSON. |
| `mycss-widget/` | Prototype Angular chat widget for a customer portal (✓/⚠ per sentence, "Mein Jahr" chart), OpenAPI specs, Java integration guide. pnpm. |
| `loadtest/` | Locust load test of answer-engine against a mock LLM (never the shared Apertus gateway). uv. |
| `offline/` | Air-gapped variant: local Apertus 8B GGUF, whisper, Piper; `check_offline.py` verifies every endpoint is local. |
| `Evals/` | Eval cases for the bot (`python3 Evals/build.py --check`). |
| `research/` | Experiments and their recorded runs. Do not refactor them; their keys match their results. |

## Shared configuration: the rule

If a value is needed by more than one module, it lives in `config/` and is read through `css_config`.
Never hard-code a locale code, dialect name or insurance term table in a module.

- `config/locales.yaml` — language and dialect codes.
- `config/glossary.yaml` — domain terms, organisations, places, read-back labels, STT prompts.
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
cd guardrails-eval && uv run pytest && uv run guard-eval run --target rules --data evals,probes   # free
cd sign-language/backend && uv run pytest -q && uv run ruff check src tests   # `uv run sign-api serve` = :8050
cd sign-language/frontend && pnpm install && pnpm build                 # `pnpm dev` = :5173, proxies to :8050
cd web && pnpm install && pnpm build        # token lint + typecheck + build; `pnpm dev` = :5180 (WEB_API_PROXY_TARGET, default :8060)
cd detection-transcription && pip install -r requirements.txt   # installs ../config too
```

- tts-api Docker: `docker build --build-context repo-config=../config -t tts-api .` (from `tts-api/`).
- uv modules depend on css-config with `[tool.uv.sources] css-config = { path = "../config", editable = true }`.
- Heavy models (whisper, Nemotron, dialect classifiers) run on Hugging Face Jobs, not on this laptop.

## Conventions

- Python: uv for projects; pnpm for any node/frontend work.
- Secrets live in each module's `.env` (git-ignored); never commit them.
- No Claude attribution lines in commits or PRs.
