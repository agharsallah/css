# css-config — configuration shared by every module

One place for the values that more than one module needs. The YAML files are the source of truth; the
`css_config` Python package reads and validates them, so a typo fails at startup instead of drifting
silently between modules.

| File | What | Used by |
|---|---|---|
| [locales.yaml](locales.yaml) | Language and dialect codes (`gsw-BS`, `fr-CH`, …), labels, aliases, fallbacks | Speech-in, tts-api, Evals |
| [glossary.yaml](glossary.yaml) | Insurance vocabulary: domain terms, organisations, places, read-back labels, negations, STT prompts | privacy-filter, Speech-in, orchestrator eval |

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
from css_config import locales, glossary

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
```

`locales.load()` / `glossary.load()` return the cached, validated objects (`Locales`, `Glossary`); build
them from a dict (`Locales(data)`, `Glossary.from_dict(data)`) to test with other data.
`locales.codes()` reads only the codes without PyYAML, for scripts that run on a bare `python3`
(`Evals/build.py`).

## Using it from a module

| Module | How it gets css-config |
|---|---|
| uv projects (`tts-api`, `privacy-filter`) | `dependencies = ["css-config"]` and `[tool.uv.sources] css-config = { path = "../config", editable = true }` |
| `detection-transcription` (pip) | `-e ../config` in `requirements.txt` (run `pip install -r requirements.txt` from that folder) |
| Docker (`tts-api`) | `docker build --build-context repo-config=../config -t tts-api .` (the Dockerfile copies it to `/config`) |
| Bare scripts (`Evals/build.py`) | `sys.path` to `config/src`, then only `locales.codes()` |

`CSS_CONFIG_DIR` points every reader at another folder holding `locales.yaml` and `glossary.yaml`.

## Changing something

- **New dialect or language:** add it to `locales.yaml` (code, label, name, language, kind, safe_fallback,
  aliases). Speech-in, Evals and privacy-filter pick it up. For speech output also add
  `<code>: {providers: [...]}` to `tts-api/config/catalog.yaml` and a voice that lists it.
- **New sign language:** add it with `kind: sign` and `language` = the written language it is translated into
  (no `safe_fallback`). Codes are ISO 639-3 (`sgg-CH` DSGS, `gsg-DE` DGS). Only `sign-language/` uses them;
  sign locales are input-only, so never add them to the tts-api catalog.
- **New domain word:** add it to `glossary.yaml` under the right key.
- **Run the checks:** `cd config && uv run pytest`, then the tests of the modules you touched.
- An alias may belong to one locale only; the loader refuses duplicates.
