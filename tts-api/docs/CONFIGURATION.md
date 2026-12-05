# Configuration

All settings are defined in `src/tts_api/core/settings.py`. Each one can be set as an environment variable
or in a `.env` file. Environment variables win over `.env`. Names are the field name in upper case with the
prefix `TTS_` (matching is case-insensitive). Start from `.env.example`.

- The `.env` file is read from the **current working directory**, so start the service from the `tts-api`
  folder.
- Settings are read once, when the app is created (`app_factory`). Restart after a change.
- Booleans accept `true`/`false` (also `1`/`0`, `yes`/`no`). Lists are comma-separated.
- Relative values for `TTS_CATALOG_PATH`, `TTS_PIPER_VOICE_DIR` and `TTS_AUDIT_LOG_PATH` are resolved
  against the project root (`<project>` = the `tts-api` folder, or `/app` in the Docker image), not the
  working directory.

## Settings

### General and security

| Variable | Default | Description |
|---|---|---|
| `TTS_APP_ENV` | `dev` | `dev` or `prod`. `prod` turns on the guardrails below. |
| `TTS_AUTH_ENABLED` | `false` | Require `X-API-Key` on every endpoint except `/healthz`. |
| `TTS_API_KEYS` | empty | Comma-separated client keys, e.g. `key-for-voicebot,key-for-demo`. Stored as secrets. |
| `TTS_RATE_LIMIT_PER_MINUTE` | `60` | Requests per bucket in a sliding 60-second window. Minimum 1. Bucket: the valid API key (auth on), the client IP for failed auth attempts, or the client IP (auth off). In memory, per instance. |
| `TTS_CORS_ORIGINS` | empty | Comma-separated allowed browser origins. Empty disables CORS. When set, `GET` and `POST` are allowed and the `X-TTS-*`, `X-Request-ID` and `Content-Disposition` headers are exposed. |

### Limits and catalog

| Variable | Default | Description |
|---|---|---|
| `TTS_MAX_TEXT_CHARS` | `2000` | Maximum text length after normalization. Allowed range 1 to 10000 (the request schema also rejects text over 10000 characters). |
| `TTS_CATALOG_PATH` | `<project>/config/catalog.yaml` | Voice catalog. Validated at startup; an invalid catalog stops the service. |
| `CSS_CONFIG_DIR` | the `css-config` package's `config/` folder | Folder holding the repo-wide `locales.yaml` (language and dialect codes, shared with Speech-in and the evals; see `../config/README.md`). `catalog.yaml` only routes them to providers; a catalog locale missing from it stops the service. |

### ElevenLabs

| Variable | Default | Description |
|---|---|---|
| `ELEVENLABS_API_KEY` or `TTS_ELEVENLABS_API_KEY` | not set | ElevenLabs API key. Both names work (the unprefixed one is an alias, so the same variable as in `research/` can be reused). If unset, the ElevenLabs provider is disabled. Stored as a secret. |
| `TTS_ELEVENLABS_MODEL` | `eleven_v4` | ElevenLabs model id. `eleven_v4` won the dialect benchmark; do not switch to `eleven_multilingual_v2` or `eleven_v3` for dialects (they got amounts and negations wrong). |
| `TTS_ELEVENLABS_BASE_URL` | `https://api.elevenlabs.io` | API base URL. |
| `TTS_ELEVENLABS_TIMEOUT_S` | `60.0` | HTTP read, write and pool timeout in seconds. The connect timeout is fixed at 10 s. |
| `TTS_ELEVENLABS_SEND_LANGUAGE_CODE` | `true` | Send `language_code` (`de`, `fr`, `it`, `en`, from the spoken locale) with each request. Set to `false` if a model rejects it. Never sent for dialect text (`gsw-*`), see the next line. |
| `TTS_ELEVENLABS_LANGUAGE_CODE_FOR_DIALECTS` | `false` | Also send `language_code=de` for Swiss German dialect text. Off by default: `de` makes the model read dialect as Standard German (pronunciation, normalisation); the dialect voices were measured without it (research/synthetic-dialects). |
| `TTS_ELEVENLABS_SEED` | not set | Fixed seed sent with each request (0 to 4294967295), so the same text, voice and settings give nearly the same audio. Useful for demos, cached prompts and regression listening. research/synthetic-dialects used `42`. |

### Audio

| Variable | Default | Description |
|---|---|---|
| `TTS_LOUDNESS_NORMALIZATION` | `true` | Apply each voice's catalog `gain_db` to its PCM, so every voice plays at about -20 dBFS speech level. Without it, ElevenLabs voices differ by up to 20 dB ("Lea" is about 17 dB quieter than "Thomas"). The gain is a constant per voice, so streaming is not delayed. Peaks the gain pushes past full scale are clipped. |

### Piper (local)

| Variable | Default | Description |
|---|---|---|
| `TTS_PIPER_ENABLED` | `true` | Enable Piper. It is only actually enabled if the `piper` extra is installed (`uv sync --extra piper`). |
| `TTS_PIPER_VOICE_DIR` | `<project>/voices` | Where voice files are downloaded on first use and cached (about 60 MB per dialect). |
| `TTS_PIPER_HF_REPO` | `d41k4n/piper-swissdial` | Hugging Face repository with the SwissDial voices. |
| `TTS_PIPER_HF_REVISION` | `f0a391ebd951ec1b9dae73d1c04c7f0441e08a33` | Pinned revision, the one benchmarked in `research/testing-tts`. Change only together with a new benchmark run. |
| `TTS_ALLOW_NON_COMMERCIAL_VOICES` | `false` | Allow voices with `commercial_use: false` (all Piper SwissDial voices, CC-BY-NC-4.0). **Must be `false` for commercial use.** Refused in `prod`. |

### Governance

| Variable | Default | Description |
|---|---|---|
| `TTS_AUDIT_LOG_PATH` | `<project>/audit/audit.jsonl` | Audit log file (JSON lines, appended). The folder is created if needed. Empty value: write audit lines to stdout only (the Docker image does this). |
| `TTS_AUDIT_LOG_TEXT` | `false` | Also write the spoken text to the audit log. Forbidden in `prod`. |

## Production guardrails

With `TTS_APP_ENV=prod` the service refuses to start (settings validation error) when:

- `TTS_AUTH_ENABLED` is not `true`, or `TTS_API_KEYS` is empty;
- `TTS_ALLOW_NON_COMMERCIAL_VOICES=true`;
- `TTS_AUDIT_LOG_TEXT=true`.

The guardrails do not check the ElevenLabs key. Without it, `prod` has no usable provider (`/healthz`
returns HTTP 503 `degraded`, so the container healthcheck fails). Check it in the release checklist
([GOVERNANCE.md](GOVERNANCE.md#release-checklist)).

Recommended production values:

```bash
TTS_APP_ENV=prod
TTS_AUTH_ENABLED=true
TTS_API_KEYS=<from secret store>
ELEVENLABS_API_KEY=<from secret store>
TTS_ELEVENLABS_MODEL=eleven_v4
TTS_ALLOW_NON_COMMERCIAL_VOICES=false
TTS_AUDIT_LOG_TEXT=false
TTS_AUDIT_LOG_PATH=            # stdout, collected by the platform; or an absolute file path
TTS_CORS_ORIGINS=
```

Behind a reverse proxy, also run uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy ip>` (or set
`FORWARDED_ALLOW_IPS`), so rate limits see real client IPs.

## Pre-downloading Piper voices

Piper downloads a voice the first time it is used. For offline hosts, or to avoid a slow first request,
download all eight voices in advance into `TTS_PIPER_VOICE_DIR` (same repo and revision as the settings):

```bash
cd tts-api
uv run hf download d41k4n/piper-swissdial \
  --revision f0a391ebd951ec1b9dae73d1c04c7f0441e08a33 \
  --include "de/de_CH/swissdial_*/medium/*" --local-dir voices
```

In Docker, run this into a volume mounted at `/app/voices`. On hosts without internet access, also set
`HF_HUB_OFFLINE=1` so the Hugging Face client uses only the local files.

## Regenerating the OpenAPI snapshot

```bash
cd tts-api
TTS_AUDIT_LOG_PATH= uv run python -c "import sys,json; sys.path.insert(0,'src'); \
from tts_api.main import create_app; from tts_api.core.settings import Settings; \
print(json.dumps(create_app(Settings(_env_file=None, audit_log_path=None)).openapi(), indent=2))" \
  > docs/openapi.json
```
