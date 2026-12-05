# Integrating the voicebot into myCSS: how your Java backend calls us

**Prototype (Hack Apertus).** This page is for the myCSS team (Angular front end, Java back end). The contracts are
in [../openapi/](../openapi/), exported from the running services, so you can generate a Java client from them.

## The shape

```
 Browser (myCSS, Angular)                 myCSS Java backend (BFF)                 Voicebot (CSS network / CSCS)
 ┌──────────────────────┐  /voicebot/*   ┌────────────────────────────┐  HTTPS    ┌──────────────────────────────┐
 │ <vb-chat-widget>     │ ─────────────▶ │ session + login (existing) │ ────────▶ │ answer-engine   :8040        │
 │  answers, ✓/⚠, chart │  same origin   │ maps customer -> pseudonym │  service  │ tts-api         :8000        │
 │  audio player        │ ◀───────────── │ rate limit, audit, timeout │  key/mTLS │ bill-scan  (--port 8070)     │
 └──────────────────────┘                └────────────────────────────┘           │ (speech-in, guardrails, …)   │
                                                                                   └──────────────────────────────┘
```

- **The browser never calls the voicebot.** The widget calls `/voicebot/answer/...` and `/voicebot/tts/...` on the
  myCSS origin (configurable: `VOICEBOT_ENDPOINTS` in [voicebot.service.ts](../src/app/voicebot.service.ts)). Your
  backend checks the login it already has, then forwards. That means no CORS and no voicebot credential in the browser,
  and the voicebot never sees a customer number.
- **The backend sends a pseudonym, never an identity.** `session_id` = an opaque random value per conversation
  (e.g. a UUID kept in the myCSS session). Do not send name, customer number, AHV number or policy data in `text`.
  The voicebot filters personal data from questions anyway (privacy-filter), but it should not receive it.
- **Service authentication.** tts-api checks `X-API-Key` (`TTS_AUTH_ENABLED=true`). answer-engine and bill-scan
  have no auth of their own in this prototype: run them in a private network reachable only from the backend,
  and add mTLS or a gateway key before production.

## The calls

| Use | Call | Notes |
|---|---|---|
| Ask | `POST answer-engine /v1/answer` `{text, locale, session_id, channel}` | `channel: "text"` for typed input, `"voice"` after speech-in. With Apertus 70B composing, a turn takes about 15 s (median) and up to about 32 s (max) in the answer-engine eval. Set the HTTP timeout to 45 s and show a typing indicator. Frequent questions come from the answer cache in milliseconds. |
| Show the answer | the response: `display_text`, `citations[]`, `sentences[]` | `sentences[].status`: `sourced` (✓, with `passage` and `sources` → citation numbers), `calculated` (from the calculator), `general` (⚠). Render as in [answer-view.ts](../src/app/answer-view.ts). |
| Decide the UI | `behaviour`, `next_step`, `fallback` | `HANDOVER` or `fallback: true` → offer the advisor / callback; `next_step.type: "mycss"` → deep-link into the matching myCSS page. |
| "My year" chart | `POST answer-engine /v1/timeline` `{bills[], franchise, age_group, multimed}` | Pure calculator, no LLM, a few ms. Bills can come straight from myCSS's own invoice list (amount, date, a label, never the doctor's name). |
| Read aloud | `POST tts-api /v1/speech/jobs` `{text: speech_text, locale: speech_locale_used}` → 202, poll `GET /v1/speech/jobs/{id}`, then `GET …/audio` | Async, so no request is held open during synthesis. Repeated sentences are served from the audio cache (`cached: true`). |
| Forget | `DELETE answer-engine /v1/sessions/{session_id}` | Call it when the user logs out or clicks "Neues Gespräch". Sessions expire after 30 min anyway. |
| Bill photo | `POST bill-scan /v1/bill-scan/read` (multipart image + instruction), then `/confirm` | The customer confirms the extracted amounts before anything is explained. |
| Languages | `GET tts-api /v1/locales` | Codes such as `gsw-BE`, `fr-CH`; show `label`. Never hard-code the list. |

## Java: a minimal forwarder (Spring WebFlux)

Generate typed clients with `openapi-generator-cli generate -g java --library webclient -i openapi/answer-engine.json`,
or forward the JSON as is:

```java
@RestController
@RequestMapping("/voicebot/answer")
class VoicebotController {
  private final WebClient answer = WebClient.builder()
      .baseUrl("https://voicebot.internal:8040")          // private network only
      .build();

  @PostMapping("/v1/answer")
  Mono<ResponseEntity<String>> ask(@RequestBody Map<String, Object> body, WebSession web) {
    var req = new HashMap<>(Map.of(
        "text", String.valueOf(body.get("text")),
        "locale", String.valueOf(body.getOrDefault("locale", "de-CH")),
        "channel", "text",
        // the pseudonym of this conversation, never the customer number
        "session_id", web.getAttributes().computeIfAbsent("vbSession", k -> UUID.randomUUID().toString())));
    return answer.post().uri("/v1/answer").bodyValue(req)
        .retrieve().toEntity(String.class)
        .timeout(Duration.ofSeconds(45))
        .onErrorReturn(ResponseEntity.status(504).build());  // the widget shows "try again" or the advisor
  }
}
```

`/voicebot/tts/**` is forwarded the same way, adding `X-API-Key` from your secret store. Proxy the audio bytes
(`audio/mpeg`) as they come.

## Operating it

- **Capacity** (see [loadtest](../../loadtest/README.md)): one answer-engine process with 256 threads served
  about 139 requests/s at 400 users with the cache on (80 % frequent questions), and 4 workers about 252 requests/s at
  800 users, with no errors. The LLM is then the limit: size the Apertus deployment for the uncached share.
- **Health:** `GET /health` (answer-engine, bill-scan), `GET /healthz` (tts-api). `degraded` = it still answers, but
  a dependency (knowledge or LLM) is down, so expect more `fallback` answers.
- **Logs:** each answer has `trace.trace_id`. Pass your request id as `trace_id` to correlate. Audio audit logs hold
  no text unless `TTS_AUDIT_LOG_TEXT=true`.
- **Offline / own data centre:** the same services run air-gapped (see [offline](../../offline/README.md)). Only the
  base URLs change.

## Open points before production

Service auth for answer-engine and bill-scan (mTLS), a shared answer cache (Redis) for several instances, a commercial
licence for the dialect voices (the Piper SwissDial voices are CC-BY-NC), and an accessibility review of the widget
with the myCSS team.
