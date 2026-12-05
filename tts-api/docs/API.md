# API reference

This page covers what Swagger (`/docs`) does not explain well: how fields interact, how a voice is chosen,
what tones change, how streaming behaves on errors, and the full error catalogue. The machine-readable
contract is [openapi.json](openapi.json).

## Endpoints

| Method and path | Auth and rate limit | Purpose |
|---|---|---|
| `POST /v1/speech/stream` | yes | Stream audio as it is synthesized (chunked transfer). Use for live playback. |
| `POST /v1/speech` | yes | Synthesize everything, then return one file (`Content-Disposition: attachment`). |
| `POST /v1/speech/jobs` | yes | Start synthesis in the background: `202` with `{id, status, cached, audio_url}` and a `Location` header. The same text and settings come from the audio cache at once (`cached: true`). |
| `GET /v1/speech/jobs/{id}` | key, not rate-limited | Job status: `queued`, `running`, `done` (with `audio_url`) or `error`. Jobs are kept 10 minutes. |
| `GET /v1/speech/jobs/{id}/audio` | key, not rate-limited | The audio of a finished job, with the same `X-TTS-*` headers as `/v1/speech`. |
| `POST /v1/speech/timed` | yes | Synthesize everything, return JSON: 16-bit PCM (base64) plus word timings for lip sync. See [Timed speech](#timed-speech-word-timings). |
| `GET /v1/locales` | yes | Locales with kind, providers, `safe_fallback` and the number of voices usable now. |
| `GET /v1/voices` | yes | Voices. Query filters: `locale`, `gender`, `professionalism`, `available_only` (default `false`). |
| `GET /v1/styles` | yes | Tone and professionalism names with descriptions. |
| `GET /healthz` | no | HTTP 200 with `status: ok` if at least one provider is enabled; HTTP 503 with `status: degraded` if none is (container healthchecks fail). Also `version`, `catalog_version`, provider status. |

"Auth" means the `X-API-Key` header is required when `TTS_AUTH_ENABLED=true`. Every call to these
endpoints, including catalog calls, counts towards the rate limit:

- auth on: per valid API key. Requests with a missing or wrong key are limited per client IP, so repeated
  key guessing gets `429` instead of `401`.
- auth off: per client IP. An `X-API-Key` header is ignored.

## Speech request body

Both speech endpoints take the same JSON body (`SpeechRequest`). Unknown fields are ignored.

| Field | Type | Default | Allowed values | Notes |
|---|---|---|---|---|
| `text` | string | required | 1 to 10000 characters (schema), then at most `TTS_MAX_TEXT_CHARS` (default 2000) | Normalized first: Unicode NFC, runs of whitespace collapsed to one space, trimmed. `TTS_MAX_TEXT_CHARS` applies after normalization. For `gsw-*` locales, write it in the dialect. |
| `locale` | string | `de-CH` | a code from `GET /v1/locales` | See the locale table in the [README](../README.md#supported-locales). |
| `gender` | enum | `any` | `female`, `male`, `any` | A preference. Relaxed if no voice matches (reported in `X-TTS-Fallbacks`). |
| `tone` | enum | `neutral` | `neutral`, `warm`, `calm`, `cheerful`, `empathetic`, `serious` | See [Tones](#tones). |
| `professionalism` | enum | `standard` | `casual`, `standard`, `professional` | Picks a voice tagged with this register and adjusts delivery. |
| `voice_id` | string or null | `null` | a catalog voice id from `GET /v1/voices` | Forces one voice. `gender` and `professionalism` are then not used for selection (professionalism still adjusts delivery). |
| `speed` | number | `1.0` | 0.7 to 1.3 | Multiplied with the tone and professionalism speed, then clamped to the provider range (see below). |
| `format` | enum | `mp3` | `mp3`, `wav` | MP3 is 64 kbps mono. WAV is 16-bit mono PCM. Both at 22,050 Hz. |
| `provider` | enum | `auto` | `auto`, `elevenlabs`, `piper` | `auto` follows the locale's routing order. A forced provider is used even if the locale does not list it, as long as one of its voices covers the locale. |
| `input_variety` | enum | `dialect` | `dialect`, `standard` | Only matters for dialect locales. `standard` means the text is Standard German; the API still speaks it but adds the `standard-text-for-dialect` warning. |
| `safe_mode` | boolean | `false` | | For dialect locales, speak the locale's `safe_fallback` (`de-CH`) instead. No effect on standard locales. Use for privacy refusals, handovers and amounts. |

Text is not translated. With `safe_mode=true`, write the text in Standard German, because it will be read
by a Swiss Standard German voice.

## How the voice is chosen

The rules live in `services/voice_resolver.py`. The result is deterministic: the same request and
configuration always give the same voice.

1. **Locale.** An unknown `locale` returns `422 unknown-locale`.
2. **Safe mode.** If `safe_mode=true` and the locale is a dialect, the spoken locale becomes its
   `safe_fallback`. Fallback `safe_mode:<requested>-><spoken>` is recorded. All later steps use the spoken
   locale.
3. **Forced voice.** If `voice_id` is set, that voice is used or the request fails. It must exist, cover the
   spoken locale, belong to the forced `provider` (if any), be allowed by the licence policy, and its
   provider must be enabled. Note: with `safe_mode=true` the voice must cover `de-CH`, so Piper voices fail.
4. **Providers.** The provider list is the spoken locale's `providers` (for `auto`) or the single forced
   provider. Providers that are not enabled are removed and recorded as `provider_skipped:<names>`. If none
   is left, the request fails with `503 provider-unavailable`.
5. **Candidate pool.** All voices of the remaining providers that cover the spoken locale and are allowed by
   the licence policy, in provider order, then catalog order (the catalog lists the best-measured voice for
   each dialect first, so the order is a quality ranking). An empty pool returns `422 voice-not-found`;
   the message says whether the provider has no voice for the locale or its voices are disabled by the
   licence policy.
6. **Preference.** The first voice in the pool that matches:
   1. gender and professionalism;
   2. gender only (records `professionalism:<requested>-><voice registers>`);
   3. anything (records `gender:<requested>-><voice gender>`).
7. **Runtime failover.** If `provider` is `auto` and `voice_id` is not set, and the chosen provider fails
   before the first audio chunk (`provider-error`), the provider is excluded and steps 4 to 6 run again.
   Each failed provider is recorded as `provider_failed:<name>`. If no provider is left (or none has an
   allowed voice), the original `502` is returned. A forced `provider` or `voice_id` never fails over.

A voice is "allowed by the licence policy" if it has `commercial_use: true`, or if
`TTS_ALLOW_NON_COMMERCIAL_VOICES=true`. A provider is "enabled" if ElevenLabs has an API key, or if Piper
is installed (`--extra piper`) and `TTS_PIPER_ENABLED=true`.

In practice, ElevenLabs covers every gender and register for every dialect, so Piper is only used when
ElevenLabs has no key, when ElevenLabs fails and failover applies, or when you send `provider: "piper"`, and
in each case only if non-commercial voices are allowed. Each Piper dialect has one speaker, so asking Piper
for the other gender gives a `gender:` fallback. Standard locales have only ElevenLabs, so they cannot fail
over.

## Tones

A tone sets provider parameters. Values come from `config/catalog.yaml`.

| Tone | Description | ElevenLabs stability | style | speed | Piper length_scale | noise_scale | noise_w_scale |
|---|---|---:|---:|---:|---:|---:|---:|
| `neutral` | Plain, informative | 0.55 | 0.00 | 1.00 | 1.00 | 0.667 | 0.80 |
| `warm` | Friendly and welcoming | 0.45 | 0.30 | 1.00 | 1.02 | 0.75 | 0.85 |
| `calm` | Slow, reassuring | 0.75 | 0.10 | 0.92 | 1.12 | 0.55 | 0.70 |
| `cheerful` | Upbeat, positive | 0.35 | 0.50 | 1.06 | 0.95 | 0.85 | 0.90 |
| `empathetic` | Understanding, for complaints or bad news | 0.50 | 0.35 | 0.95 | 1.06 | 0.70 | 0.80 |
| `serious` | Formal, for legal or privacy notices | 0.80 | 0.05 | 0.97 | 1.03 | 0.50 | 0.70 |

What the parameters do:

- ElevenLabs `stability`: lower is more expressive and variable, higher is steadier. `style`: amount of
  style exaggeration. `speed`: speaking rate.
- Piper `length_scale`: above 1 is slower. `noise_scale`: prosody variation. `noise_w_scale`: rhythm
  variation.

## Professionalism

Professionalism does two things: it prefers voices whose `registers` include the level, and it adjusts the
tone parameters.

| Level | Description | stability_delta | style_delta | speed_factor |
|---|---|---:|---:|---:|
| `casual` | Relaxed, everyday | -0.10 | +0.10 | 1.03 |
| `standard` | Polite customer service | 0.00 | 0.00 | 1.00 |
| `professional` | Formal, composed, broadcast-like | +0.15 | -0.10 | 0.97 |

How the final parameters are computed (`services/style.py`):

| Provider | Parameter | Formula | Clamped to |
|---|---|---|---|
| ElevenLabs | `stability` | tone.stability + stability_delta | 0.0 to 1.0 |
| ElevenLabs | `style` | tone.style + style_delta | 0.0 to 1.0 |
| ElevenLabs | `speed` | tone.speed × speed_factor × request `speed` | 0.7 to 1.2 |
| ElevenLabs | `similarity_boost`, `use_speaker_boost` | fixed 0.75 and `true` | |
| Piper | `length_scale` | tone.length_scale ÷ (speed_factor × request `speed`) | 0.6 to 1.8 |
| Piper | `noise_scale` | tone.noise_scale × (1 − stability_delta) | 0.0 to 1.2 |
| Piper | `noise_w_scale` | tone.noise_w_scale × (1 − stability_delta) | 0.0 to 1.2 |

Because of the clamp, ElevenLabs cannot go faster than 1.2 even if you send `speed: 1.3`.

## Streaming vs download

| | `POST /v1/speech/stream` | `POST /v1/speech` |
|---|---|---|
| When audio starts | After the first chunk is synthesized | After the whole text is synthesized and encoded |
| Transfer | Chunked, no `Content-Length` | One body with `Content-Length` |
| WAV header | "Unknown length" (`0xFFFFFFFF`); most players accept it | Exact length |
| `Content-Disposition` | not sent | `attachment; filename="tts-<spoken locale>-<first 8 chars of request id>.<format>"` |
| Errors after audio started | Stream ends early (see below) | Not possible: errors always return problem+json |

**First-chunk prefetch.** Before the stream endpoint sends any HTTP headers, it validates the body, checks
the API key and rate limit, resolves the voice, starts the provider, and waits for the first chunk of
audio (trying the next provider if failover applies). So everything that usually fails (bad input, no
voice, provider down, wrong provider key, provider HTTP error) returns a normal `4xx`/`5xx` problem+json
response, and the headers describe the provider that actually produced the audio.

**Errors after the first chunk.** The status `200` and headers are already sent, so the code cannot change.
The server stops the stream and closes the connection without finishing the chunked body. There is no
error marker inside the audio. Most HTTP clients report this as an incomplete body (httpx raises
`httpx.RemoteProtocolError`; browsers reject `reader.read()`). Treat that as a failure. The audit log
records the request with `status: "error"` and the error, under the same `X-Request-ID`. If the client
disconnects, synthesis stops (Piper stops at the next sentence) and the request is recorded as
`status: "aborted"`.

Piper yields audio sentence by sentence, so streaming starts after the first sentence. ElevenLabs streams
as it synthesizes.

## Async jobs and the audio cache

For a web or phone front end that should not hold a request open during synthesis: `POST /v1/speech/jobs` returns
at once, the client polls the status (a few hundred ms apart; polling and fetching the audio do not count towards
the rate limit, starting a job does), then fetches `audio_url`. Finished audio is kept in an in-process cache
(64 MB, least recently used first), keyed by the whole request (text, locale, voice settings, format). Frequent
answers, which the answer-engine also caches, are then spoken without any synthesis. The cache and the job
store are per process; with several workers, use sticky sessions or move them to a shared store.

```sh
curl -s -X POST localhost:8000/v1/speech/jobs -H 'Content-Type: application/json'   -d '{"text": "Zersch zahlet Dir d Franchise.", "locale": "gsw-BE", "format": "mp3"}'
# {"id": "3f…", "status": "queued", "cached": false, "audio_url": null, "error": null}
curl -s localhost:8000/v1/speech/jobs/3f…          # … "status": "done", "audio_url": "/v1/speech/jobs/3f…/audio"
curl -s -o answer.mp3 localhost:8000/v1/speech/jobs/3f…/audio
```

## Timed speech (word timings)

`POST /v1/speech/timed` takes the same `SpeechRequest` (`format` is ignored) and answers once the whole text
is synthesized, as JSON (`TimedSpeechOut`), for an avatar that moves its mouth with the words:

```json
{"audio_b64": "<base64 of little-endian 16-bit mono PCM>", "encoding": "pcm_s16le", "sample_rate": 22050,
 "duration_ms": 2380,
 "words": ["Si", "zahle", "370", "Franke."], "wtimes": [0, 300, 900, 1300], "wdurations": [200, 500, 300, 700],
 "wchars": [[0, 100], [300, 400, 500, 600, 700], [900, 1000, 1100], [1300, 1400, 1500, 1600, 1700, 1800, 1900]]}
```

- `words`, `wtimes` (start, ms), `wdurations` (ms) and `wchars` (each letter's start, ms) come from ElevenLabs'
  `with-timestamps` call: its character timings (the normalized ones, i.e. the text as spoken) are grouped
  into words at whitespace (`services/alignment.py`). Punctuation stays with its word.
- **Piper has no timings:** `words`, `wtimes`, `wdurations` and `wchars` are `null`. Spread the words evenly over
  `duration_ms` instead.
- Voice choice, failover (a failover to Piper gives `words: null`), the per-voice loudness correction, the
  `X-TTS-*` headers and the audit record (`mode: "timed"`) are the same as for the other speech endpoints.
  Errors are the same problem+json responses.
- The body is about 1.4 times the size of a WAV file of the same audio; use the stream endpoint when no word
  timings are needed.

## Errors

Every error is `application/problem+json` ([RFC 9457](https://www.rfc-editor.org/rfc/rfc9457)):

```json
{
  "type": "https://docs.tts-api.local/problems/unknown-locale",
  "title": "Unknown locale",
  "status": 422,
  "detail": "Unknown locale 'gsw-XX'. Supported: de-CH, de-DE, ...",
  "instance": "/v1/speech",
  "request_id": "3f2c..."
}
```

The `type` URI is an identifier, not a page that resolves. Match on the last path segment. `detail` is
always a string that is safe to show or log. Validation problems add an `errors` array of
`{"loc": [...], "msg": "..."}`. The schema is `Problem` in [openapi.json](openapi.json).

| Problem type | Status | When |
|---|---:|---|
| `validation-error` | 422 | The body does not match the schema: missing or empty `text`, `text` over 10000 characters, unknown enum value, `speed` outside 0.7 to 1.3, invalid JSON. `detail` is `"Request validation failed."`; see `errors`. |
| `empty-text` | 422 | `text` contains only whitespace. |
| `text-too-long` | 422 | Text is longer than `TTS_MAX_TEXT_CHARS` after normalization. Split it into sentences. |
| `unknown-locale` | 422 | `locale` is not in the catalog. |
| `voice-not-found` | 422 | Unknown `voice_id`; the voice does not cover the spoken locale; the voice belongs to a different forced `provider`; the voice is non-commercial and disabled by policy; the provider has no voice for the locale; or its voices for the locale are disabled by the licence policy. |
| `unauthorized` | 401 | Auth is enabled and `X-API-Key` is missing, not ASCII, or not in `TTS_API_KEYS`. |
| `rate-limited` | 429 | More than `TTS_RATE_LIMIT_PER_MINUTE` requests in the last 60 seconds in this bucket (key, or IP). `Retry-After` gives the seconds to wait. |
| `provider-error` | 502 | The provider failed and no failover was possible: HTTP error from ElevenLabs (bad key, unknown voice, quota), network error or timeout, no audio, or a Piper failure (including a failed voice download). `detail` is generic, e.g. `"Upstream TTS provider failed (elevenlabs, status 401)."`. The provider's own message is only in the audit log. |
| `provider-unavailable` | 503 | No enabled provider for the spoken locale (for example a standard locale without an ElevenLabs key), or the forced voice's provider is not enabled. |
| `not-found` | 404 | Unknown path. |
| `method-not-allowed` | 405 | Wrong HTTP method for the path. |
| `http-error` | other 4xx | Any other HTTP-level error raised by the framework. |
| `internal-error` | 500 | Unexpected server error. Logged server-side with the `request_id`; quote it when reporting. |

## Client examples

### Browser (JavaScript)

Do not put API keys in browser code. Call the API from your backend, or through a proxy that adds
`X-API-Key`. If a browser calls the API directly, add its origin to `TTS_CORS_ORIGINS`; the `X-TTS-*`
headers are then readable from JavaScript.

Download and play (works everywhere):

```js
async function speak(body) {
  const res = await fetch("/tts/v1/speech", {           // your backend proxy
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ format: "mp3", ...body }),
  });
  if (!res.ok) {
    const p = await res.json();                          // problem+json
    throw new Error(`${p.title} (${p.status}): ${JSON.stringify(p.detail)} [request ${p.request_id}]`);
  }
  const warnings = res.headers.get("X-TTS-Warnings");
  if (warnings) console.warn(warnings);
  const url = URL.createObjectURL(await res.blob());
  const audio = new Audio(url);
  audio.addEventListener("ended", () => URL.revokeObjectURL(url), { once: true });
  await audio.play();                                    // needs a prior user gesture (autoplay policy)
}

speak({ text: "Grüezi, wie chan i Ihne hälfe?", locale: "gsw-LU", tone: "warm" });
```

Stream and play while it arrives, with MediaSource and MP3 (Chrome, Edge, Firefox; on iOS Safari use the
download variant or `ManagedMediaSource`):

```js
async function speakStreaming(body) {
  const res = await fetch("/tts/v1/speech/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...body, format: "mp3" }),
  });
  if (!res.ok) throw new Error((await res.json()).title);

  const mediaSource = new MediaSource();
  const audio = new Audio(URL.createObjectURL(mediaSource));
  mediaSource.addEventListener("sourceopen", async () => {
    const buffer = mediaSource.addSourceBuffer("audio/mpeg");
    const reader = res.body.getReader();
    try {
      for (;;) {
        const { done, value } = await reader.read();     // rejects if the server cut the stream
        if (done) break;
        await new Promise((resolve) => {
          buffer.addEventListener("updateend", resolve, { once: true });
          buffer.appendBuffer(value);
        });
      }
      mediaSource.endOfStream();
    } catch (err) {
      mediaSource.endOfStream("network");                // stream ended early: treat as failed
      console.error("TTS stream failed", res.headers.get("X-Request-ID"), err);
    }
  }, { once: true });
  await audio.play();
}
```

### Python (httpx)

```python
import httpx

BASE = "http://localhost:8000"
body = {
    "text": "Zersch zahlet Dir d Franchise, und när no zäh Prozänt Säubschtbehaut.",
    "locale": "gsw-BE",
    "tone": "warm",
    "format": "mp3",
}

timeout = httpx.Timeout(10.0, read=60.0)
with httpx.Client(base_url=BASE, headers={"X-API-Key": "key-for-voicebot"}, timeout=timeout) as client:
    with client.stream("POST", "/v1/speech/stream", json=body) as resp:
        if resp.status_code != 200:
            resp.read()
            problem = resp.json()
            raise RuntimeError(f"{problem['title']}: {problem['detail']} (request {problem['request_id']})")

        print("voice:", resp.headers["X-TTS-Voice"], "provider:", resp.headers["X-TTS-Provider"])
        if "X-TTS-Fallbacks" in resp.headers:
            print("fallbacks:", resp.headers["X-TTS-Fallbacks"])
        if "X-TTS-Warnings" in resp.headers:
            print("warnings:", resp.headers["X-TTS-Warnings"])

        try:
            with open("bern.mp3", "wb") as f:
                for chunk in resp.iter_bytes():
                    f.write(chunk)              # or feed an audio player / telephony stream here
        except httpx.RemoteProtocolError:
            # The server ended the stream after it started: the audio is incomplete.
            raise RuntimeError(f"stream cut, request {resp.headers['X-Request-ID']}") from None
```

The async version is the same with `httpx.AsyncClient`, `async with client.stream(...)` and
`async for chunk in resp.aiter_bytes()`.
