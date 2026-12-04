# privacy-filter

Removes personal data from a transcript before it goes to the rest of the voicebot, so the bot never processes
or stores it (Swiss data protection law, revDSG).

This is **Safety-in** (PII part) in the architecture ([archi-pt2](../research/architecture-exploration/archi-pt2.md)):

```
speech-to-text ──▶ user confirms the transcript on screen ──▶ privacy-filter ──▶ router / Brain (Apertus)
(detection-transcription)                                     clean_text, pii_found
```

The confirmation screen may show the raw transcript (it is the user's own data, on their own screen). Everything
after it, Apertus and every log included, only gets `clean_text`.

## Contract

**Input**: `POST /anonymize`, or `filter_request(...)` from Python

```json
{"text": "Grüezi, ich bin Lea Brunner, meine AHV ist 756.9217.0769.85. Ich habe eine Rechnung über 1'000 Franken.", "language": "de", "trace_id": "a1b2"}
```

The **speech-to-text response can be sent as it is**: `text` is read, the language as `language` (or `lang`),
`trace_id` is passed on, and the other fields (`dialect`, `stt`, `words`, ...) are ignored. Only `text` is required;
the language defaults to `de`.

**Output**

```json
{
  "clean_text": "Grüezi, ich bin [NAME_1], meine AHV ist [AHV_1]. Ich habe eine Rechnung über 1'000 Franken.",
  "pii_found": true,
  "categories": ["AHV", "NAME"],
  "entities": [
    {"type": "AHV", "placeholder": "[AHV_1]", "source": "regex"},
    {"type": "NAME", "placeholder": "[NAME_1]", "source": "llm"}
  ],
  "llm_checked": true,
  "language": "de",
  "trace_id": "a1b2"
}
```

| Field | Meaning for the next module |
|---|---|
| `clean_text` | Use this, never the original text. Amounts, franchise values, months and insurance terms are kept. |
| `pii_found` | `true` if anything was removed. The router can use it to remind the user not to share personal data, or to hand over. |
| `categories` | Types found: `NAME AHV INSURANCE_NUMBER ID_NUMBER IBAN PHONE EMAIL ADDRESS BIRTHDATE HEALTH OTHER` |
| `entities` | One entry per placeholder. The removed values are **never** returned, logged or stored. |
| `llm_checked` | `false` if Apertus was not configured or failed: only the regex layer ran (fail closed, the raw text is never passed on). |
| `language`, `trace_id` | Passed on from the input, for the next module. One log line per request records the trace id and the types found, never text. |

The same value always gets the same placeholder in one text (`[NAME_1] ... [NAME_1]`), and a surname alone
("Frau Brunner") gets the placeholder of the full name.

## How to use it

Apertus is reached through the shared [apertus-client](../apertus-client/), which reads the `.env` at the
**repository root** (`LLM_BASE_URL`, `LLM_API_KEY`). Nothing to configure in this folder.

```sh
uv sync

uv run privacy-filter "Ich bin Lea Brunner, 079 123 45 67"            # one text → JSON
uv run privacy-filter "..." --no-llm                                  # regex layer only
uv run privacy-filter serve                                           # API on http://127.0.0.1:8010 (docs: /docs)
```

From Python (other modules):

```python
from privacy_filter import filter_request, filter_text

result = filter_request(speech_in_response)      # the speech-to-text response as is (dict)
result = filter_text(transcript, lang="de")       # or just a text
result.clean_text, result.pii_found
```

Over HTTP: `POST /anonymize` with the input above; `GET /health` says whether Apertus is configured.

## Settings

All optional, as environment variables or in a `.env` (see [.env.example](.env.example)):

| Variable | Default | |
|---|---|---|
| `PRIVACY_FILTER_MODEL` | `apertus-v1-5-8b` | `apertus-v1-5-70b` for better recall, about 7x slower |
| `PRIVACY_FILTER_PROMPT` | `prompt.toml` | another prompt file |
| `PRIVACY_FILTER_TIMEOUT` | `20` | seconds before giving up on Apertus (then regex rules only) |

## The prompt

The whole prompt is in **[prompt.toml](prompt.toml)**: the instructions, how the transcript is wrapped, and the
worked examples. Change it there, no code change needed, then run `uv run python eval/evaluate.py` to check
nothing got worse. Keep example names different from the ones in `eval/cases.jsonl`, or the score means nothing.

## Results (36 test texts, December 2026)

| Model | Personal data removed | Needed data kept | Time per text |
|---|---:|---:|---:|
| regex rules only | 50 % (all numbers and IDs) | 100 % | instant |
| **apertus-v1-5-8b** (default) | **96 %** | 100 % | ~0.2 s |
| apertus-v1-5-70b | 100 % | 100 % | ~1.4 s |

8B still misses some diagnoses and employers (e.g. "Lungenentzündung", "Bäckerei Huber").

### With real speech-to-text output (the 10 challenge recordings)

[eval/speech_chain.py](eval/speech_chain.py) runs the transcripts that speech-to-text actually produced
(whisper-large-v3, the model detection-transcription uses, and Nemotron for the 8 Swiss German clips; read from the
files those modules saved, no audio is processed) through the filter:

| Check | Regex only | **apertus-v1-5-8b** |
|---|---:|---:|
| A. The 18 transcripts as they are (no personal data): left untouched, every amount and term kept | 18/18 | **18/18** |
| B. Same + one synthetic sentence of personal data (names, address, spelled-out number, phone, birth date, illness): removed | 19/35 (54 %) | **35/35 (100 %)** |
| B. The question still intact (amounts, Franchise, months...) | 18/18 | **18/18** |

Speech-to-text mistakes are not taken for names (Whisper wrote "Saira-Doktorrechnung" and "Alex sagt" for clip 01:
left alone). Numbers read digit by digit ("sieben fünf sechs eins zwei ...") are caught by the regex rules.

```sh
uv run python eval/speech_chain.py           # or --no-llm
```

## How it works

| Step | What | Why |
|---|---|---|
| 1. Regex rules ([regex_rules.py](src/privacy_filter/regex_rules.py)) | AHV (756…, EAN-13 check digit), IBAN (mod-97), insurance-card numbers (80756…), numbers after "Versichertennummer / numéro d'assuré / …", phone, email, birth dates, street addresses, numbers read aloud digit by digit ("sieben fünf sechs Punkt …"), any 8+ digit run | Exact and testable. Runs **first**, so these identifiers never reach the LLM gateway. |
| 2. Apertus ([llm_detector.py](src/privacy_filter/llm_detector.py), prompt in [prompt.toml](prompt.toml)) | Names, addresses, ages, health details, anything indirect | Needs language understanding. Apertus only **lists** findings as JSON (temperature 0, few-shot DE/FR, the transcript wrapped as data against prompt injection). It never rewrites the text. |
| 3. Checks ([anonymize.py](src/privacy_filter/anonymize.py), [allowlist.py](src/privacy_filter/allowlist.py)) | A finding is used only if it is really in the text (whole word) and not on the allowlist (amounts, percentages, months, plus the insurance terms, cantons, dialect regions and CSS/BAG from the shared [config/glossary.yaml](../config/glossary.yaml)) | The model cannot invent content or mask what the calculator needs ("300 Franken"). |

## Tests and evaluation

```sh
uv run pytest -q                       # no network, Apertus replaced by a fake
uv run python eval/evaluate.py         # recall and over-masking on eval/cases.jsonl (uses Apertus if configured)
uv run python eval/evaluate.py --no-llm
```

`eval/cases.jsonl` holds synthetic sentences with the values that must disappear (`remove`) and the ones that must
survive (`keep`), including challenge test cases 2, 9 and 10. Add cases as you find failures.

## Limits

- The regex layer covers Swiss formats only; foreign IDs and phone numbers are left to Apertus.
- Names, health details and addresses depend on Apertus: without it (`llm_checked: false`) they stay in the text.
- Challenge test 10 *offers* an insurance number without saying it, so `pii_found` is `false` there: the router
  must recognise that request itself.
- Data sent: the regex-masked text goes to the configured Apertus endpoint (CSCS gateway or a local vLLM).
  Nothing is stored by this module.
