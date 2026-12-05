# css-config — configuration shared by every module

One place for the values that more than one module needs. The YAML files are the source of truth; the
`css_config` Python package reads and validates them, so a typo fails at startup instead of drifting
silently between modules.

| File | What | Used by |
|---|---|---|
| [locales.yaml](locales.yaml) | Language and dialect codes (`gsw-BS`, `fr-CH`, …), labels, aliases, fallbacks | Speech-in, tts-api, Evals |
| [glossary.yaml](glossary.yaml) | Insurance vocabulary: domain terms, organisations, places, read-back labels, negations, STT prompts | privacy-filter, Speech-in, orchestrator eval |
| [responses.yaml](responses.yaml) | Reviewed messages for blocked and failed turns (per guard verdict and per failure), in de/fr/it/en, with tone for TTS and avatar style; the style of generated answers per behaviour | answer-engine, orchestrator |

## Locale codes

| Code | id (`<label>-<code>`) | Kind |
|---|---|---|
| `gsw-BS` | `Basel-gsw-BS` | dialect |
| `gsw-BE` | `Bern-gsw-BE` | dialect |
| `gsw-VS` | `Wallis-gsw-VS` | dialect |
| `gsw-LU` | `Innerschweiz-gsw-LU` | dialect |
| `gsw-ZH`, `gsw-AG`, `gsw-GR`, `gsw-SG` | `Zürich-gsw-ZH`, … | dialect |
| `gsw` | `Swiss German-gsw` | dialect, region unknown (Speech-in only, not a TTS locale) |
| `de-CH`, `de-DE`, `fr-CH`, `it-CH`, `en` | `German-de-CH`, `French-fr-CH`, … | standard |

- **Store and send the code** (`gsw-LU`). Show the `id` or `label` to people.
- **Accept any spelling on input** and normalise it with `resolve()`: the code, the id, an alias
  (`innerschweiz`, `luzern`, `zg`), the old Speech-in tags (`BS`, `IS`, `CH-DE`) or a bare language (`fr`).
- Dialects always have a standard `safe_fallback` (`de-CH`) for safety-critical output.

## Python

```python
from css_config import glossary, locales, responses

locales.resolve("Innerschweiz-gsw-LU")   # "gsw-LU"   (None if unknown)
locales.get("gsw-LU").id                 # "Innerschweiz-gsw-LU"
locales.get("gsw-LU").language           # "de"
locales.for_language("fr")               # "fr-CH"    (whisper language -> default locale)
locales.dialect_codes()                  # ["gsw-BS", "gsw-BE", "gsw-VS", "gsw-LU", ...]
locales.unknown_dialect()                # "gsw"

glossary.protected_words()               # never masked by privacy-filter
glossary.amount_labels("de")             # read-back: what an amount is
glossary.negations("de")                 # read-back and Speech-in eval: words that flip a sentence
glossary.stt_prompt("fr")                # whisper initial prompt

r = responses.get("EMERGENCY", "fr", emergency_number="145")
r.display, r.speech, r.next_step.label   # texts, placeholders filled
r.behaviour, r.tts.tone, r.tts.safe_mode # "HANDOVER", "serious", True
r.avatar.mood, r.avatar.gesture          # "neutral", "handup"
r.style.as_dict()                        # {"tts": {...}, "avatar": {...}}
responses.key_for("HANDOVER")            # "error": a verdict without its own entry gets the fallback entry
responses.behaviour_style("ANSWER")      # style of a generated answer
```

`locales.load()` / `glossary.load()` / `responses.load()` return the cached, validated objects (`Locales`,
`Glossary`, `Responses`); build them from a dict (`Locales(data)`, `Glossary.from_dict(data)`, `Responses(data)`) to
test with other data.
`locales.codes()` reads only the codes without PyYAML, for scripts that run on a bare `python3`
(`Evals/build.py`).

## Using it from a module

| Module | How it gets css-config |
|---|---|
| uv projects (`tts-api`, `privacy-filter`) | `dependencies = ["css-config"]` and `[tool.uv.sources] css-config = { path = "../config", editable = true }` |
| `detection-transcription` (pip) | `-e ../config` in `requirements.txt` (run `pip install -r requirements.txt` from that folder) |
| Docker (`tts-api`) | `docker build --build-context repo-config=../config -t tts-api .` (the Dockerfile copies it to `/config`) |
| Bare scripts (`Evals/build.py`) | `sys.path` to `config/src`, then only `locales.codes()` |

`CSS_CONFIG_DIR` points every reader at another folder holding `locales.yaml`, `glossary.yaml` and `responses.yaml`.

## Safe responses (`responses.yaml`)

One entry per guardrails verdict (`EMERGENCY`, `PII_HANDOVER`, `MEDICAL_REFER`, `SCOPE_HANDOVER`, `REDIRECT`,
`REFUSE`, `DISCLOSE`, `CLARIFY`) and per failure (`error`, `checks_failed`, `service_unavailable`,
`speech_in_unavailable`, `not_understood`, `tts_unavailable`). Each entry has:

| Field | |
|---|---|
| `behaviour` | the Brain's behaviour label for the message (`HANDOVER`, `CLARIFY`, ...) |
| `tts` | `{tone, professionalism, safe_mode}`: tts-api's values. `safe_mode: true` speaks a dialect locale in Swiss Standard German (safety-critical messages) |
| `avatar` | `{mood, gesture}`: TalkingHead's values (table in `avatar/README.md`) |
| `de`, `fr`, `it`, `en` | `display` (screen), `speech` (spoken: no brackets, no URLs), `next_step: {type, label}` |

`behaviours:` gives the style of generated answers (`ANSWER`, `CALCULATE`, `GUIDE`, `CLARIFY`, `HANDOVER`), so TTS
and the avatar never need a verdict table of their own. The file is checked when it is loaded: every entry has
all four languages, only the placeholders listed under `placeholders` (`{emergency_number}`, default `144`), and
only known behaviours, tones, professionalism levels, moods, gestures and next-step types. A mistake fails at
startup, not in the middle of a conversation.

**Scenarios.** `CSS_RESPONSES_FILE=<overlay.yaml>` merges an overlay into the catalogue: it replaces single entries
or single fields and keeps the rest. The merged catalogue is validated like the file itself; an overlay may change
`responses`, `behaviours`, `placeholders` and `version`, nothing else. Restart the services (or call
`responses.load.cache_clear()`) to read it.

```yaml
# formal.yaml: a more formal refusal, a demo text for a failure
version: formal
responses:
  REFUSE:
    tts: {professionalism: professional}
    de: {display: "Dabei darf ich Ihnen leider nicht behilflich sein."}
  service_unavailable:
    de: {display: "Der Dienst ist gleich wieder für Sie da."}
```

Texts in this file are reviewed messages: never put an eval case's sentence or reference answer into them
(E2E_PLAN.md, *No overfitting*).

## Changing something

- **New dialect or language:** add it to `locales.yaml` (code, label, name, language, kind, safe_fallback,
  aliases). Speech-in, Evals and privacy-filter pick it up. For speech output also add
  `<code>: {providers: [...]}` to `tts-api/config/catalog.yaml` and a voice that lists it.
- **New sign language:** add it with `kind: sign` and `language` = the written language it is translated into
  (no `safe_fallback`). Codes are ISO 639-3 (`sgg-CH` DSGS, `gsg-DE` DGS). Only `sign-language/` uses them;
  sign locales are input-only, so never add them to the tts-api catalog.
- **New domain word:** add it to `glossary.yaml` under the right key.
- **New safe response:** add an entry to `responses.yaml` with all four languages, a behaviour, `tts` and `avatar`.
  A new language: add it to `languages` and to every entry.
- **Run the checks:** `cd config && uv run pytest`, then the tests of the modules you touched.
- An alias may belong to one locale only; the loader refuses duplicates.
