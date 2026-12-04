# Architecture

## Layers

```
            HTTP
             │
   ┌─────────▼──────────┐   middleware (X-Request-ID), deps (API key, rate limit),
   │ api/               │   routes, problem+json, audit record per synthesis
   └─────────┬──────────┘
             │ SpeechRequest
   ┌─────────▼──────────┐   text checks, voice resolution, style parameters,
   │ services/          │   plan, first-chunk prefetch, provider failover. No HTTP here.
   └───┬───────────┬────┘
       │           │ SynthesisJob                PCM chunks
       │   ┌───────▼──────────┐            ┌─────────────────┐
       │   │ providers/       │──────────▶ │ audio/encoders  │──▶ mp3 / wav bytes
       │   │ elevenlabs, piper│            └─────────────────┘
       │   └──────────────────┘
       │
   reads: catalog/ (config/catalog.yaml + ../config/locales.yaml, validated at startup), core/ (settings, models, errors)
   used by api/: governance/ (audit log, rate limiter)
```

Dependencies point downwards only. `core/` and `catalog/` are shared by all layers. Providers know nothing
about HTTP, the catalog or the request model: they receive a `SynthesisJob` and return PCM.

`main.py` builds one `Container` per app (settings, catalog, provider registry, synthesis service, audit
log, rate limiter) and stores it on `app.state.container`. Tests pass their own `ProviderRegistry` to
`create_app`.

## Request flow

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant M as RequestIdMiddleware
    participant R as routes_speech
    participant D as deps.client_id
    participant S as SynthesisService
    participant V as VoiceResolver
    participant P as Provider
    participant E as audio.encoders
    participant A as AuditLog

    C->>M: POST /v1/speech/stream (JSON)
    M->>M: accept or create X-Request-ID
    M->>R: request
    R->>R: validate body (SpeechRequest)
    R->>D: API key check, rate limit
    D-->>R: client fingerprint
    R->>S: plan(request)
    S->>S: prepare_text (NFC, whitespace, length)
    S->>V: resolve(request)
    V-->>S: voice, spoken locale, fallbacks
    S->>S: style_params, warnings_for
    S-->>R: SynthesisPlan (job + X-TTS-* headers)
    R->>S: open_stream(plan)
    S->>P: stream_pcm(job)
    alt provider fails before audio (provider=auto, no voice_id)
        P-->>S: ProviderError
        S->>V: resolve again without the failed provider
        S->>P: stream_pcm(job) on next provider
    end
    P-->>S: first PCM chunk
    Note over R,S: any error up to here becomes problem+json
    S-->>R: (final plan, PCM iterator)
    R-->>C: 200 + headers (X-TTS-*, X-Request-ID)
    loop until done
        P-->>E: PCM chunk
        E-->>C: mp3 / wav bytes
    end
    R->>A: record (status ok, error or aborted; bytes, duration)
```

The download endpoint follows the same steps, but collects all audio with `encode_file` (exact WAV header)
before it sends the response.

## Module responsibilities

| Module | Responsibility |
|---|---|
| `main.py` | App factory (`create_app`, `app_factory`). Builds the container, adds CORS if configured, installs error handlers and routers, closes providers on shutdown. |
| `api/routes_speech.py` | Stream and download endpoints. Calls the synthesis service, encodes, sets headers, writes one audit record per request that passed auth (`ok`, `error`, `aborted` or `rejected`). |
| `api/routes_catalog.py` | `GET /v1/locales`, `/v1/voices`, `/v1/styles`. Reports which voices are usable now. |
| `api/routes_health.py` | `GET /healthz`, no auth. |
| `api/deps.py` | Container access. `client_id`: constant-time API key check, rate-limit bucket (`key:<fp>`, `ip:<hash>`, or `authfail:ip:<hash>` for failed auth), client id for the audit log. |
| `api/middleware.py` | Accepts a safe caller `X-Request-ID` or creates one, echoes it on every response. |
| `api/problems.py` | Maps every error (domain, validation, 404/405, unexpected) to RFC 9457 problem+json. Defines the `Problem` schema. |
| `services/synthesis.py` | Builds the `SynthesisPlan`. `open_stream` prefetches the first chunk so errors surface before headers, fails over to the next provider, and returns `(plan, stream)`. `describe` gives the audit-safe error text. |
| `services/voice_resolver.py` | Deterministic voice choice with recorded fallbacks. Licence policy and provider availability. |
| `services/style.py` | Tone + professionalism + speed → provider parameters, with clamping. |
| `services/text.py` | Normalization, length limit, and warnings (Standard German text for a dialect, negation in dialect). |
| `providers/base.py` | `TTSProvider` protocol and `SynthesisJob`. |
| `providers/elevenlabs.py` | Streams `pcm_22050` from `/v1/text-to-speech/{voice}/stream`, keeps int16 samples whole across chunks. |
| `providers/piper.py` | Downloads SwissDial voices from a pinned Hugging Face revision on first use. Synthesis runs on a dedicated 2-thread executor with one lock per voice; yields per sentence; a cancel flag stops work when the client disconnects. |
| `providers/registry.py` | The only place that lists provider classes. Reports enabled status. |
| `audio/encoders.py` | PCM → MP3 (LAME, 64 kbps, mono) or WAV. Streaming mode and file mode. |
| `audio/gain.py` | Per-voice loudness correction (catalog `gain_db`) on the PCM stream, clamped to int16. |
| `catalog/schema.py` | Catalog models and cross-checks: every tone and level defined, no duplicate voice ids, voices reference real locales, dialects have a `safe_fallback`, every routed provider has a voice for the locale. |
| `governance/audit.py` | Appends one JSON line per synthesis. Spoken text only if `TTS_AUDIT_LOG_TEXT=true`. |
| `governance/ratelimit.py` | Sliding 60-second window per key, in memory. |
| `core/settings.py` | All configuration, production guardrails. |
| `core/models.py` | Public request and response models. They define the OpenAPI contract. |
| `core/errors.py` | Domain errors with status, title and problem type. `detail` goes to the client, `internal` only to the audit log. |

## How to add a provider

1. **Implement the protocol** in `providers/<name>.py` (see `providers/base.py`):
   - class attributes `name` and `sample_rate`;
   - an `enabled` property (for example "API key set" or "package installed");
   - `async def stream_pcm(self, job)`, an async generator that yields little-endian int16 mono PCM at
     `sample_rate`. Keep samples whole across chunks (see the `carry` logic in `elevenlabs.py`).
   - Raise `ProviderUnavailableError` when not configured. For any failure raise
     `ProviderError.upstream("<name>", internal, status_code)`: the client sees a generic message, the
     `internal` text goes to the audit log only. Only a `ProviderError` before the first chunk triggers
     failover.
   - Clean up in `finally` (close HTTP streams, stop worker threads): the service closes the generator when
     the client disconnects.
   - Optional `async def aclose()` for clients that need closing.
   - Use a sample rate LAME supports for MP3 (22,050 Hz keeps all providers alike).
2. **Add settings** in `core/settings.py` (`TTS_` prefix, `SecretStr` for keys, read them through one
   method). Add them to `.env.example` and [CONFIGURATION.md](CONFIGURATION.md).
3. **Register** it in `ProviderRegistry.from_settings` (`providers/registry.py`).
4. **Allow the name**: add it to `ProviderName` in `catalog/schema.py` and to `ProviderChoice` in
   `core/models.py`.
5. **Add a style mapping**: a `<Name>Style` model in `catalog/schema.py`, a field for it on `ToneSpec`, and
   a branch in `services/style.py` that applies tone, professionalism and `speed`. If the new field is
   required, every tone in `catalog.yaml` needs values for it.
6. **Add catalog entries**: voices with `provider: <name>`, licence and `commercial_use`, and the provider
   name in the `providers` list of each locale it should serve, in the right position.
7. **Test** with a fake HTTP backend (`respx` is in the dev group) and run the governance checks in
   [GOVERNANCE.md](GOVERNANCE.md) (licence, listening check, round-trip check) before release.

## How to add a locale, dialect or voice

Voices and routing live in `config/catalog.yaml`; locale codes live in the repo-wide `../config/locales.yaml`.
Restart the service to load them; an error in either stops startup with a clear message.

- **Locale or dialect:** first define it in `../config/locales.yaml` (code, `label`, `name`, `language` (one
  of `de`, `fr`, `it`, `en`; another language needs a schema change), `kind`, for dialects a `safe_fallback`,
  and aliases). Dialect codes follow `gsw-<canton>`. Speech-in and the evals pick it up from there. Then add
  `<code>: {providers: [...]}` under `locales` in `catalog.yaml`; every provider listed needs at least one
  voice that lists the locale.
- **ElevenLabs voice:** add an entry under `voices` with the ElevenLabs voice id as `provider_voice_id`,
  `gender`, `registers`, `locales`, `licence` and `commercial_use`. The voice must be usable with the
  account's API key. List it only under the locales where it was measured or checked by ear, and place it in
  the file by quality: the first voice that fits a request wins. Set `gain_db` from a measurement: generate a
  few clips at `pcm_16000` with research/synthetic-dialects (`generate.py` brings each clip to -20 dBFS and
  writes the gain to `gain_db` in its manifest) and take the mean. Leave it at 0 if you have not measured it.
- **Piper voice:** only SwissDial voices work without code changes. The provider builds the download path
  as `de/de_CH/swissdial_<x>/medium/...` from `provider_voice_id: swissdial_<x>`.
- Bump `catalog_version` and follow the change process in [GOVERNANCE.md](GOVERNANCE.md).

## Design decisions

| Decision | Why | Evidence |
|---|---|---|
| ElevenLabs `eleven_v4` is the first provider for every locale | Most intelligible in every tested dialect. Only system with all amounts right, "Franchise" right 12/12, and no lost negation. Older ElevenLabs models misread dialect words and made a serious amount error. | `research/testing-tts/REPORT.md`: average round-trip WER 23% (v4) vs 33% (Piper), 34% (multilingual_v2), 39% (v3). Mia (Swiss) won and is first in the catalog. |
| Piper SwissDial as second provider for dialects | Free, local, about 30× real time on a laptop CPU, native speaker per dialect. But CC-BY-NC and weaker on "Franchise" (6/12). | Same report. |
| Dialect locales expect dialect text | Swiss German has no standard spelling. All systems were tested with dialect text. Standard German read by a dialect voice is not dialect. The API warns (`standard-text-for-dialect`) rather than translating. | Same report, "The big caveat". |
| `safe_mode` speaks Swiss Standard German | In testing, dialect synthesis lost a negation: Piper (Basel) said "eine" for "keine Versichertennummer", and multilingual_v2 (Bern) said "auch eine" for "keine". On the STT side, even the best model dropped a "nicht" in Basel. A negation flip in a privacy refusal is unacceptable. The API also warns (`negation-in-dialect`) when dialect text contains a negation and `safe_mode` is off. | TTS report, "Negations" and recommendation 5. `research/testing-stt/REPORT.md`, "What we learned". |
| PCM as the common internal format | Both providers deliver int16 mono 22,050 Hz (`pcm_22050` is on every ElevenLabs plan; SwissDial voices are "medium", 22.05 kHz). Encoding happens once, in one place, for both streaming and files. A new provider only has to produce PCM. | `providers/base.py`, `audio/encoders.py`. Same output format as the benchmark (`pcm_22050`). |
| Piper revision pinned | The voices served are byte-identical to the ones measured, so the benchmark stays valid. | `TTS_PIPER_HF_REVISION` default `f0a391eb...`, the revision in the TTS run manifest. |
| First-chunk prefetch and failover | Most failures (bad key, unknown voice, provider down) happen before the first audio byte. Waiting for it lets the API return a real status code instead of a broken `200`, and lets it try the next provider for the locale. Licence policy still applies, so in production (no non-commercial voices) dialects have no second provider. | `services/synthesis.py` `open_stream`. |
| Generic provider errors | Provider error bodies can contain account or quota details. Clients get "Upstream TTS provider failed (...)"; the raw text is in the audit log. | `core/errors.py` `ProviderError.upstream`. |
| Catalog as validated data | Voices and routing change more often than code. Cross-checks at startup turn a typo into a failed deploy, not a runtime error. | `catalog/schema.py`. |
| Report every compromise | The voicebot must know when it got a different gender, provider or locale. Silent fallbacks hide quality problems. | `X-TTS-Fallbacks`, `X-TTS-Warnings`, audit log. |

Known trade-off: Piper runs at most two syntheses at a time per instance, and requests for the same voice
run one after the other. See [ROADMAP.md](ROADMAP.md).
