# privacy-filter

Removes personal data from a transcript before it goes to the rest of the voicebot, so the bot never processes
or stores it (Swiss data protection law, revDSG).

```
speech-to-text ──text──▶ privacy-filter ──clean_text + pii_found──▶ router / retrieval / Apertus answer
```

## Contract

**Input**

```json
{"text": "Grüezi, ich bin Lea Brunner, meine AHV ist 756.9217.0769.85. Ich habe eine Rechnung über 1'000 Franken.", "lang": "de"}
```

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
  "llm_checked": true
}
```

| Field | Meaning for the next module |
|---|---|
| `clean_text` | Use this, never the original text. Amounts, franchise values, months and insurance terms are kept. |
| `pii_found` | `true` if anything was removed. The router can use it to remind the user not to share personal data, or to hand over. |
| `categories` | Types found: `NAME AHV INSURANCE_NUMBER ID_NUMBER IBAN PHONE EMAIL ADDRESS BIRTHDATE HEALTH OTHER` |
| `entities` | One entry per placeholder. The removed values are **never** returned, logged or stored. |
| `llm_checked` | `false` if Apertus was not configured or failed: only the regex layer ran (fail closed, the raw text is never passed on). |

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
from privacy_filter import filter_text

result = filter_text(transcript, lang="de")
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

## How it works

| Step | What | Why |
|---|---|---|
| 1. Regex rules ([regex_rules.py](src/privacy_filter/regex_rules.py)) | AHV (756…, EAN-13 check digit), IBAN (mod-97), insurance-card numbers (80756…), numbers after "Versichertennummer / numéro d'assuré / …", phone, email, birth dates, street addresses, numbers read aloud digit by digit ("sieben fünf sechs Punkt …"), any 8+ digit run | Exact and testable. Runs **first**, so these identifiers never reach the LLM gateway. |
| 2. Apertus ([llm_detector.py](src/privacy_filter/llm_detector.py), prompt in [prompt.toml](prompt.toml)) | Names, addresses, ages, health details, anything indirect | Needs language understanding. Apertus only **lists** findings as JSON (temperature 0, few-shot DE/FR, the transcript wrapped as data against prompt injection). It never rewrites the text. |
| 3. Checks ([anonymize.py](src/privacy_filter/anonymize.py), [allowlist.py](src/privacy_filter/allowlist.py)) | A finding is used only if it is really in the text (whole word) and not on the allowlist (amounts, percentages, insurance terms, months, cantons, CSS/BAG) | The model cannot invent content or mask what the calculator needs ("300 Franken"). |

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
