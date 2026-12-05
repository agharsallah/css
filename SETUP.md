# Set up the voicebot on a new laptop

For a teammate who clones the repo and has the keys they were given, but no SSH key for the VPS: no tunnel, no
local knowledge-api. Retrieval goes to the hosted knowledge-api (HTTPS + key); if that is unreachable, answer-engine
answers from the offline fact sheet (`Evals/facts.md`) and says so in the trace.

## 1. Tools

| Tool | Why | Install |
|---|---|---|
| [uv](https://docs.astral.sh/uv/) 0.5+ | every Python module (it fetches the Python version each module needs) | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| [pnpm](https://pnpm.io) 9+ | `web/` and the other node packages (one workspace) | `corepack enable pnpm` |
| python3 3.11+ | the root scripts (`make dev`, `make doctor`; standard library only) | macOS: `brew install python` |
| make, git, curl | | preinstalled on macOS (Xcode command line tools) |

## 2. Keys: three files

```sh
cp apertus-client/.env.example apertus-client/.env   # LLM_API_KEY      (Apertus)
cp tts-api/.env.example        tts-api/.env          # ELEVENLABS_API_KEY (speech out; Speech-in reads it too)
cp answer-engine/.env.example  answer-engine/.env    # KNOWLEDGE_API_KEY  (hosted knowledge-api; URL already set)
```

| Key | File | Needed for | Without it |
|---|---|---|---|
| `LLM_API_KEY` | `apertus-client/.env` | every answer, the guardrails, the privacy filter | the bot can only hand over |
| `ELEVENLABS_API_KEY` | `tts-api/.env` | speech out, and Speech-in (voice input, `STT_BACKEND=scribe-only`) | typed turns only; `make dev` skips Speech-in |
| `KNOWLEDGE_API_KEY` | `answer-engine/.env` | grounded answers from the BAG + css.ch corpus | answers from the small fact sheet (`static-fallback` in the trace) |

Everything else has working defaults: do not create `knowledge-api/.env` (that is for the team with the SSH tunnel;
see [knowledge-api/.env.example](knowledge-api/.env.example)), and the other modules' `.env.example` files only list
optional settings. Keys never go into a committed file; the `.env` files are git-ignored.

## 3. Check, install, run

```sh
make doctor                                  # keys (names only), hosted knowledge-api, Apertus, ports, uv/pnpm
pnpm install                                 # node packages (web, avatar, tokens, sign frontend)
make dev                                     # every service + web; open http://localhost:5180
make health                                  # the orchestrator's view of every service
```

`make doctor` prints one line per check with how to fix it; it exits 1 on a failure. `make dev` starts every
process of the [Procfile](Procfile) (uv installs each module's environment on its first start, so the first run
takes a few minutes) and says in one line why it skips one:

- `knowledge`: not started, answer-engine uses the hosted knowledge-api (`KNOWLEDGE_API_URL`);
- `speech_in`: not started when no ElevenLabs key is set.

What is downloaded on first use: nothing for Speech-in by default (Scribe runs at ElevenLabs). Only when a trained
dialect head is present (`detection-transcription/models/dialect_classifier_whisper-small.npz`, none is committed
yet) does Speech-in download the CPU encoder `Systran/faster-whisper-small` (~486 MB, into the Hugging Face cache,
in the background: Speech-in answers meanwhile and reports `dialect_status: loading`). `DIALECT_CLASSIFIER=off`
skips it. See [detection-transcription/README.md](detection-transcription/README.md#dialect-classifier-laptop-optional).

| Port | Process | | Port | Process |
|---|---|---|---|---|
| 8000 | tts-api | | 8040 | answer-engine |
| 8001 | Speech-in | | 8050 | sign-api |
| 8010 | privacy-filter | | 8060 | orchestrator (the only one the browser talks to) |
| 8020 | guardrails | | 5180 | web |
| 8030 | knowledge-api (only with the tunnel) | | | |

## 4. Is retrieval hosted or offline?

Each turn's trace (`http://localhost:5180/trace.html`, or `GET /api/v1/traces/<trace_id>`) has a span
`answer.retrieve` with `source`: `knowledge-api` (the hosted corpus, real BAG/css.ch sources) or `static-fallback`
plus `fallback_reason` (`unreachable`, `timeout`, `http_401` = wrong key, `cooldown after …`). After a failure
answer-engine waits 30 s before trying knowledge-api again (`retrieval.fallback_cooldown_seconds`).

## Troubleshooting

| Symptom | Fix |
|---|---|
| `make doctor`: knowledge-api search HTTP 401 | the key in `answer-engine/.env` is wrong or has quotes/spaces; ask for it again |
| Answers cite only a handful of generic BAG pages | `static-fallback`: see the trace's `fallback_reason`, then `make doctor` |
| `port … taken by a program that is not this service` | another app uses the port: stop it, or `make dev SKIP=<name>` |
| Speech-in 503 | no ElevenLabs key, or ElevenLabs refused it |

The hosted knowledge-api, its key and how to rotate it: [knowledge-api/README.md](knowledge-api/README.md#hosted-on-the-vps).
