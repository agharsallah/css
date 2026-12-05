# CSS Voice TTS API

A FastAPI service that turns text into speech for the CSS voicebot. It speaks eight Swiss German dialects,
Swiss Standard German, Standard German, Swiss French, Italian and English. Callers pick a locale, a voice
gender, a tone and a professionalism level, and either stream the audio for live playback or download a
complete file, or start an async job and fetch the audio when it is ready (repeated texts come from an
audio cache: [docs/API.md](docs/API.md#async-jobs-and-the-audio-cache)). Voices, tones and locale routing live in one validated catalog (`config/catalog.yaml`); the
locale codes themselves are shared repo-wide (`../config/locales.yaml`). Two
providers sit behind one interface: ElevenLabs `eleven_v4` (recommended, all locales) and Piper SwissDial
(local, offline, dialects only, non-commercial licence). The provider choice is based on the measurements in
`../research/testing-tts/REPORT.md`; the per-dialect voice choice and the loudness correction come from
the 200 clips of `../research/synthetic-dialects` (see the notes in `config/catalog.yaml`). Every compromise
the service makes, such as a different gender or a safer locale, is reported in `X-TTS-*` response headers.

### Voices per dialect (ElevenLabs)

The first voice that fits a request wins. "WER" is the word error rate when the clip is transcribed back and
rewritten to Standard German (lower = more intelligible), 10 clips per voice and dialect.

| Locale | Female | Male |
|---|---|---|
| `gsw-BS` | Heidi K.I. (standard, professional; 14.8%), Lea (casual; 16.3%) | Amir (casual, standard; 17.4%), Joel (professional; 20.2%) |
| `gsw-BE` | Mia (13.8%), Heidi clear (professional; 15.5%) | Simon (13.8%) |
| `gsw-VS` | Seraina (15.8%) | Sims (6.8%) |
| `gsw-LU` | Heidi K.I. (12.5%), Lea (casual; 13.7%) | Sims (10.0%), Joel (professional; 15.5%) |
| `gsw-ZH`, `-AG`, `-GR`, `-SG` | Mia, Heidi clear (not measured) | Simon (not measured) |
| `de-CH` | Mia, Heidi clear | Simon, Thomas (professional) |
| `fr-CH` | Nathalie (1.7%) | Benoit (standard, professional; 1.3%), Thierry (casual; 0.7%) |

With `gender: any` a dialect request gets the most intelligible measured voice (Sims for Wallis and Luzern).
Thomas now speaks only `de-CH`: reading Bern dialect he had the highest WER (28.5%) and got a number wrong.
Every voice's audio is loudness-matched with its measured `gain_db` (`TTS_LOUDNESS_NORMALIZATION`).

## Supported locales

| Code | Name | Kind | Providers (in routing order) |
|---|---|---|---|
| `de-CH` | Swiss Standard German (Hochdeutsch, Swiss accent) | standard | elevenlabs |
| `de-DE` | Standard German (Germany) | standard | elevenlabs |
| `fr-CH` | French (Switzerland) | standard | elevenlabs |
| `it-CH` | Italian (Switzerland) | standard | elevenlabs |
| `en` | English | standard | elevenlabs |
| `gsw-BS` | Baseldytsch (Basel) | dialect | elevenlabs, piper |
| `gsw-BE` | Bärndütsch (Bern) | dialect | elevenlabs, piper |
| `gsw-VS` | Walliserdütsch (Wallis) | dialect | elevenlabs, piper |
| `gsw-LU` | Lozärnerdütsch (Luzern / Innerschweiz) | dialect | elevenlabs, piper |
| `gsw-ZH` | Züritüütsch (Zürich) | dialect | elevenlabs, piper |
| `gsw-AG` | Aargauerdütsch (Aargau) | dialect | elevenlabs, piper |
| `gsw-GR` | Bündnerdütsch (Graubünden) | dialect | elevenlabs, piper |
| `gsw-SG` | Ostschwiizerdütsch (St. Gallen) | dialect | elevenlabs, piper |

Dialect locales expect **text written in the dialect**. Swiss German has no standard spelling, so Standard
German text read by a dialect voice does not sound like dialect. Every dialect has `de-CH` as its
`safe_fallback`, which is used when you set `safe_mode=true`. Only Basel, Bern, Wallis and Luzern were
measured in the research; see [docs/ROADMAP.md](docs/ROADMAP.md).

## Quick start

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
cd tts-api
uv sync --extra piper          # the piper extra adds the local SwissDial voices; omit it for ElevenLabs only
cp .env.example .env           # then set ELEVENLABS_API_KEY
uv run uvicorn --factory tts_api.main:app_factory --app-dir src --reload
```

- Swagger UI: <http://localhost:8000/docs>
- ReDoc: <http://localhost:8000/redoc>
- OpenAPI JSON: <http://localhost:8000/openapi.json> (a snapshot is in [docs/openapi.json](docs/openapi.json))
- Health: <http://localhost:8000/healthz>

Notes:

- Piper voices are CC-BY-NC (non-commercial). They are off unless you set
  `TTS_ALLOW_NON_COMMERCIAL_VOICES=true`, which is allowed only outside `prod`
  (see [docs/GOVERNANCE.md](docs/GOVERNANCE.md)). With them off and no ElevenLabs key, every request
  returns an error.
- Piper downloads each voice (about 60 MB) from Hugging Face on first use, pinned to a fixed revision, into
  `TTS_PIPER_VOICE_DIR`. The first request per dialect is therefore slow. To work offline, pre-download
  them (see [docs/CONFIGURATION.md](docs/CONFIGURATION.md#pre-downloading-piper-voices)).
- When `TTS_AUTH_ENABLED=true`, add `-H "X-API-Key: <key>"` to every request below.
- Run the tests (offline, fake providers): `uv run pytest`.

## Docker

The `Dockerfile` builds a production image: `python:3.12-slim`, dependencies installed with uv, runs as a
non-root user on port 8000, and has a healthcheck on `/healthz`. It sets `TTS_APP_ENV=prod` and logs audit
records to stdout (`TTS_AUDIT_LOG_PATH=` empty).

```bash
docker build --build-context repo-config=../config -t tts-api .   # brings in the repo-wide locale codes
docker run -p 8000:8000 \
  -e TTS_AUTH_ENABLED=true -e TTS_API_KEYS=key-for-voicebot \
  -e ELEVENLABS_API_KEY=... tts-api
```

Because of `prod`, the container refuses to start without `TTS_AUTH_ENABLED=true` and a key. Piper is
opt-in: `docker build --build-arg WITH_PIPER=true`. Note that `prod` forbids non-commercial voices, so the
Piper voices in such an image are only served if you also run it with `TTS_APP_ENV=dev` and
`TTS_ALLOW_NON_COMMERCIAL_VOICES=true` (non-commercial use only). Mount a volume at `/app/voices` to keep
downloaded voices.

## Examples

Stream a Bern dialect sentence to a file, or play it while it arrives:

```bash
curl -sN http://localhost:8000/v1/speech/stream \
  -H 'Content-Type: application/json' \
  -d '{"text": "Zersch zahlet Dir d Franchise, und när no zäh Prozänt Säubschtbehaut.",
       "locale": "gsw-BE", "gender": "female", "tone": "warm"}' \
  -o bern.mp3

# play live (ffplay comes with ffmpeg)
curl -sN http://localhost:8000/v1/speech/stream \
  -H 'Content-Type: application/json' \
  -d '{"text": "Zersch zahlet Dir d Franchise, und när no zäh Prozänt Säubschtbehaut.", "locale": "gsw-BE"}' \
  | ffplay -nodisp -autoexit -loglevel quiet -
```

Download a complete French WAV file (`-OJ` saves it under the name from `Content-Disposition`):

```bash
curl -s http://localhost:8000/v1/speech -OJ \
  -H 'Content-Type: application/json' \
  -d '{"text": "Bonjour, comment puis-je vous aider ?", "locale": "fr-CH", "gender": "male", "format": "wav"}'
# saved as tts-fr-CH-<request id prefix>.wav
```

Speak a safety-critical Basel sentence in Swiss Standard German with `safe_mode`, and show the headers:

```bash
curl -s http://localhost:8000/v1/speech -D - -o privacy.mp3 \
  -H 'Content-Type: application/json' \
  -d '{"text": "Bitte nennen Sie mir keine Versichertennummer. Ich verbinde Sie mit einer Beraterin.",
       "locale": "gsw-BS", "safe_mode": true, "tone": "serious", "professionalism": "professional"}'
# X-TTS-Locale-Requested: gsw-BS
# X-TTS-Locale-Spoken: de-CH
# X-TTS-Fallbacks: safe_mode:gsw-BS->de-CH
```

Get PCM plus word timings for an avatar's lip sync (`words: null` when Piper spoke):

```bash
curl -s http://localhost:8000/v1/speech/timed \
  -H 'Content-Type: application/json' \
  -d '{"text": "Si zahle 370 Franke.", "locale": "gsw-BS"}' | jq '{sample_rate, duration_ms, words, wtimes}'
```

More examples (JavaScript, Python, error handling): [docs/API.md](docs/API.md).

## Response headers

Audio responses from both speech endpoints carry these headers. They are exposed to browsers when CORS is
enabled.

| Header | Always present | Meaning |
|---|---|---|
| `X-Request-ID` | yes (all responses) | Correlation id. Echoes the caller's `X-Request-ID` if it is 1 to 64 characters of `A-Z a-z 0-9 - _`, otherwise a new UUID. Also in the audit log and in error bodies. |
| `X-TTS-Provider` | yes | Provider that produced the audio: `elevenlabs` or `piper`. |
| `X-TTS-Voice` | yes | Catalog voice id used, e.g. `el-mia-ch`. |
| `X-TTS-Locale-Requested` | yes | The `locale` from the request. |
| `X-TTS-Locale-Spoken` | yes | The locale actually spoken. Differs from the requested one only with `safe_mode` on a dialect. |
| `X-TTS-Fallbacks` | only if any | Compromises, separated by `; `. Examples: `safe_mode:gsw-BS->de-CH`, `provider_skipped:elevenlabs` (not enabled), `provider_failed:elevenlabs` (failed, next provider used), `gender:male->female`, `professionalism:professional->casual,standard`. |
| `X-TTS-Warnings` | only if any | Non-blocking warnings, separated by ` \| `. Each starts with a code: `standard-text-for-dialect` or `negation-in-dialect`. |

The download endpoint also sends `Content-Disposition: attachment; filename="..."`. A `429` response sends
`Retry-After`.

## Project layout

```
tts-api/
├── config/catalog.yaml             voices, tones, professionalism, locale routing (codes: ../config/locales.yaml)
├── src/tts_api/
│   ├── main.py                     app factory: wires settings, catalog, providers, middleware and routes
│   ├── api/
│   │   ├── routes_speech.py        POST /v1/speech/stream, /v1/speech, /v1/speech/timed; writes the audit record
│   │   ├── routes_jobs.py          POST /v1/speech/jobs, GET …/{id}, GET …/{id}/audio (async + audio cache)
│   │   ├── routes_catalog.py       GET /v1/locales, /v1/voices, /v1/styles
│   │   ├── routes_health.py        GET /healthz (no auth)
│   │   ├── deps.py                 service container access, API key check and rate limit
│   │   ├── middleware.py           X-Request-ID handling
│   │   └── problems.py             RFC 9457 problem+json error responses
│   ├── services/
│   │   ├── synthesis.py            request -> plan -> PCM stream (or PCM + timings), with provider failover
│   │   ├── alignment.py            character timings -> word timings (words, wtimes, wdurations, wchars)
│   │   ├── voice_resolver.py       picks the voice and records every fallback
│   │   ├── style.py                tone + professionalism + speed -> provider parameters
│   │   └── text.py                 text normalization, length limit, dialect and negation warnings
│   ├── providers/
│   │   ├── base.py                 TTSProvider protocol and SynthesisJob
│   │   ├── elevenlabs.py           ElevenLabs client: streaming (raw PCM) and with-timestamps (PCM + timings)
│   │   ├── piper.py                Piper SwissDial voices, local, pinned revision, 2 worker threads
│   │   └── registry.py             the one place that lists provider classes
│   ├── audio/encoders.py           PCM -> MP3 (LAME, 64 kbps) or WAV, streaming and file modes
│   ├── audio/gain.py               per-voice loudness correction (catalog gain_db)
│   ├── catalog/schema.py           catalog schema and startup cross-checks
│   ├── governance/
│   │   ├── audit.py                JSON-lines audit log (no spoken text by default)
│   │   └── ratelimit.py            in-memory sliding-window limit per key or client IP
│   └── core/
│       ├── settings.py             configuration from TTS_* environment variables and .env
│       ├── models.py               public request/response models (the OpenAPI contract)
│       └── errors.py               domain errors and their HTTP status and problem type
├── tests/                          pytest suite (offline: fake providers, respx for HTTP)
├── docs/                           documentation (below)
├── Dockerfile                      production image (Piper opt-in with --build-arg WITH_PIPER=true)
└── .env.example                    configuration template
```

## Documentation

| Document | For |
|---|---|
| [docs/API.md](docs/API.md) | Request fields, voice selection, tones, streaming vs download, errors, client examples |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Layers, request flow, adding providers, locales and voices, design decisions |
| [docs/CONFIGURATION.md](docs/CONFIGURATION.md) | Every setting, defaults, production guardrails |
| [docs/GOVERNANCE.md](docs/GOVERNANCE.md) | Catalog change process, licences, data protection, security, versioning, release checklist |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Known limitations and next steps |
| [docs/openapi.json](docs/openapi.json) | OpenAPI 3 snapshot of the current version |
