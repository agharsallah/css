# Governance

How the voice catalog is changed, which voices may be used, what data leaves the service, and how releases
are made. Configuration names are explained in [CONFIGURATION.md](CONFIGURATION.md).

## Roles

Assign a named person to each role and keep the list in the team's ownership register.

| Role | Responsibility |
|---|---|
| Catalog owner | Approves every change to `config/catalog.yaml`. Owns tone and voice choices for the voicebot. |
| Licence reviewer | Confirms the licence and commercial-use status of every new voice or model. |
| Native-speaker reviewer (per dialect) | Listens to every new or changed voice for their dialect and checks dialect text. |
| Service maintainer | Owns the code, releases, configuration and production guardrails. |
| Data protection contact | Approves any change to what is logged or which provider receives text. |

## Catalog change process

`config/catalog.yaml` is the single source of truth for voices, tones and locale routing; the locale codes
themselves are defined once for the whole repo in `../config/locales.yaml`. Every change to either goes
through a pull request.

1. **Open a pull request** with the change and the reason. Bump `catalog_version` (date format
   `YYYY-MM-DD`; add a suffix such as `-2` for a second change on one day).
2. **Licence check** (licence reviewer) for every new voice: fill in `licence` and set `commercial_use`
   truthfully. If the terms do not clearly allow commercial use, set `commercial_use: false`.
3. **Native-speaker listening check** for every new or changed **dialect** voice and for every new dialect
   locale: at least one native speaker of that dialect listens to the standard test sentences and rates
   naturalness, dialect authenticity and intelligibility (1 to 5). The blind sheet format from
   `research/testing-tts/runs/<run>/listening_test.csv` can be reused. Record the result in the pull
   request.
4. **Round-trip intelligibility check** with `research/testing-tts`: synthesize the test sentences with the
   new voice and transcribe them back with `openai/whisper-large-v3` (`synth.py`, then `evaluate.py`; set
   `ELEVENLABS_VOICE_ID` for an ElevenLabs voice). A new voice should not be worse than the current first
   voice for that locale on WER, key terms, amounts and negations. Any lost negation or wrong amount
   blocks the change. A new dialect first needs dialect text for it in `sentences.json`, written or checked
   by a native speaker.
5. **Catalog owner approves.** CI must pass; the service validates the catalog at startup, so a broken
   catalog cannot be deployed.
6. **Release** following the checklist below.

Changes to tone or professionalism values need the catalog owner's approval and a short listening check,
but no licence or round-trip check.

## Licence policy

| Voices | Licence | Commercial use | Served when |
|---|---|---|---|
| ElevenLabs library voices (`el-*`) | ElevenLabs terms of service (`elevenlabs-tos`) | yes, under the account's plan | ElevenLabs key is set |
| Piper SwissDial (`piper-*`) | CC-BY-NC-4.0 | **no** | Piper installed **and** `TTS_ALLOW_NON_COMMERCIAL_VOICES=true` |

- `TTS_ALLOW_NON_COMMERCIAL_VOICES` defaults to `false` (also in `.env.example`). It **must stay `false`
  for any commercial use**, including the production voicebot. With `TTS_APP_ENV=prod` the service refuses
  to start if it is `true`. With `false`, non-commercial voices are listed in `GET /v1/voices` with
  `available: false` and are never used: not by `voice_id`, not by `provider: "piper"`, not by failover.
- Set it to `true` only for non-commercial development, demos or research, outside `prod`.
- Each audit record contains `voice_licence`, so licence use can be checked after the fact.
- Voice cloning (planned, see [ROADMAP.md](ROADMAP.md)) requires written consent from the speaker,
  covering commercial use, before the voice enters the catalog.

## Data protection

Text sent to the API may contain personal data (names, policy numbers, amounts).

- **No spoken text in the audit log by default.** `TTS_AUDIT_LOG_TEXT=false` is the default. With
  `TTS_APP_ENV=prod`, the service refuses to start if it is `true`. Enable it only temporarily in
  development, for debugging.
- **What the audit log contains** (one JSON line per speech request that passed auth and rate limiting):

  | Field | Content |
  |---|---|
  | `ts` | UTC timestamp, milliseconds |
  | `request_id` | Same as `X-Request-ID` |
  | `client` | `key:<12 hex>` (SHA-256 prefix of the API key) with auth on, `ip:<12 hex>` (SHA-256 prefix of the client IP) with auth off. Never a raw key or IP. |
  | `mode` | `stream` or `download` |
  | `status` | `ok`; `error` (provider or encoding failed); `aborted` (client disconnected); `rejected` (refused before synthesis: unknown locale, no voice, empty or too long text) |
  | `error` | Internal error description, max 300 characters. For provider errors this is the provider's own message (it may include account or quota details, which clients never see). For `rejected`: `<problem type>: <detail>`. |
  | `locale_requested`, `locale_spoken` | Locales (`rejected` records have no `locale_spoken`) |
  | `provider`, `voice`, `voice_licence` | What produced the audio (`rejected` records: requested `provider` only) |
  | `gender`, `tone`, `professionalism`, `format` | Request options |
  | `chars`, `bytes`, `duration_ms` | Text length, audio size, processing time |
  | `fallbacks`, `warnings` | List of fallbacks; number of warnings |
  | `text` | Only if `TTS_AUDIT_LOG_TEXT=true` |

  Schema validation failures, auth failures and rate-limited requests are not in the audit log. Catalog and
  health calls are not audited.
- **No raw IPs or keys** are stored; `client` is a hash prefix. Note that a hashed IP is still
  pseudonymous personal data.
- **Retention recommendation:** keep audit logs for 90 days, then delete. Restrict read access to the
  service maintainers and the data protection contact. The `audit/` folder is git-ignored; never commit it.
  The service does not rotate the file; use the platform's log rotation or ship the lines to the central
  log store.

## Provider data flows

| Provider | What leaves the service | Where |
|---|---|---|
| ElevenLabs | The normalized text, voice id, model, voice settings, language code | ElevenLabs API (`TTS_ELEVENLABS_BASE_URL`, default `https://api.elevenlabs.io`), over HTTPS |
| Piper | Nothing at request time. Synthesis is local. | Voice files are downloaded once from Hugging Face (`TTS_PIPER_HF_REPO`); no text is sent |

Before production use, check the ElevenLabs data processing terms for the account (data retention, region,
whether zero-retention mode is available on the plan) with the data protection contact. For sentences that
must not leave the infrastructure, the only local option is Piper, which is non-commercial.

The round-trip check in `research/testing-tts` sends synthetic test sentences only: audio to Hugging Face
for transcription, and text to ElevenLabs.

## Security

- **API keys.** With `TTS_AUTH_ENABLED=true`, every endpoint except `/healthz` needs `X-API-Key`. Keys come
  from `TTS_API_KEYS` (comma-separated), must be ASCII (others get `401`), are compared in constant time
  against every key, and are never logged (only a fingerprint). Use one key per client (for example voicebot, demo) so audit records and rate limits are
  per client. Rotate by adding the new key, deploying, switching the client, then removing the old key.
- **ElevenLabs key.** `ELEVENLABS_API_KEY` (or `TTS_ELEVENLABS_API_KEY`) is held as a secret and read only
  through `Settings.elevenlabs_key()`. Keep it in the platform's secret store, not in `.env` files on
  servers. Never commit `.env`.
- **Rate limits.** `TTS_RATE_LIMIT_PER_MINUTE` per bucket, sliding 60-second window. With auth on, the
  bucket is the validated key; failed auth attempts are limited per client IP, so key guessing is
  throttled. With auth off, the bucket is the client IP and `X-API-Key` is ignored, so clients cannot
  create new buckets. Idle buckets are removed. The limiter is in memory and per instance: with N
  instances, a client can make up to N times the limit. Enforce a global limit at the API gateway as well.
- **Behind a reverse proxy**, the client IP is the proxy's unless uvicorn trusts it. Run
  `uvicorn ... --proxy-headers --forwarded-allow-ips=<proxy ip>` (in the Docker image, set the
  environment variable `FORWARDED_ALLOW_IPS=<proxy ip>`, which uvicorn reads). Without this, all unauthenticated or
  failed-auth traffic shares one bucket. Never use `--forwarded-allow-ips='*'` when clients can reach the
  service directly, because they could then fake their IP.
- **Production guardrails** (`TTS_APP_ENV=prod`): the service refuses to start unless
  `TTS_AUTH_ENABLED=true` and at least one key is set, and if `TTS_ALLOW_NON_COMMERCIAL_VOICES=true` or
  `TTS_AUDIT_LOG_TEXT=true`. The Docker image sets `TTS_APP_ENV=prod`.
- **Error responses** never contain provider error bodies, file paths or stack traces. Unexpected errors
  return a generic `500 internal-error` with the `request_id`; details are in the server log.
- **CORS** is off unless `TTS_CORS_ORIGINS` is set. Browsers should not hold API keys; put a backend in
  front.
- **Input limits.** Text is capped by `TTS_MAX_TEXT_CHARS` (default 2000), which also caps provider cost
  per request.
- Swagger UI and ReDoc are public on `/docs` and `/redoc`. They expose the contract, not data.

## Versioning

| What | Scheme | Rule |
|---|---|---|
| HTTP API | Path prefix `/v1` | Within `/v1` only backward-compatible changes: new optional fields, new enum values for responses, new endpoints, new headers. Removing or renaming fields, changing defaults that change audio, or changing error types needs `/v2`, run side by side with `/v1` for a migration period. |
| Application | Semantic versioning in `pyproject.toml` and `src/tts_api/__init__.py` (keep both equal) | MAJOR: breaking API change (new path version). MINOR: new feature or new locale. PATCH: fixes. Exposed in `GET /healthz` and OpenAPI. |
| Catalog | `catalog_version` (date) | Bumped on every catalog change. Exposed in `GET /healthz`. A catalog change alone does not change the app version. |

Adding a voice or locale is backward-compatible. Removing a voice that clients force with `voice_id`, or
removing a locale, is a breaking change for those clients: announce it first.

## Release checklist

- [ ] Version bumped in `pyproject.toml` and `src/tts_api/__init__.py` (same value).
- [ ] `catalog_version` bumped if the catalog changed; licence, listening and round-trip checks recorded.
- [ ] `uv run pytest` and `uv run ruff check` pass.
- [ ] `docs/openapi.json` regenerated (command in [CONFIGURATION.md](CONFIGURATION.md#regenerating-the-openapi-snapshot)) and the diff reviewed for breaking changes.
- [ ] Docs updated (README locale table, API.md, CONFIGURATION.md for new settings, `.env.example`).
- [ ] Production config checked: `TTS_APP_ENV=prod` (enforces auth, keys, no non-commercial voices, no
      text logging), ElevenLabs key from the secret store, `TTS_ELEVENLABS_MODEL=eleven_v4` unless a new
      benchmark says otherwise, uvicorn `--proxy-headers --forwarded-allow-ips=<proxy ip>` behind a proxy.
- [ ] After deploy: `GET /healthz` shows `status: ok`, the expected `version` and `catalog_version`, and
      `elevenlabs: true`.
- [ ] Smoke test: one stream per standard locale and one dialect request with and without `safe_mode`;
      check `X-TTS-*` headers and that an audit line was written.
