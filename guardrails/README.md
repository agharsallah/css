# guardrails

The voicebot's **input guardrails**: hard safety rules on the user's message, before anything is answered.
A separate service with its own API, so it can be tested and swapped on its own.

```
speech-to-text → privacy-filter → guardrails → (PASS) router / Brain → answer
                 masks personal     verdict      (blocked) the matching safe response
                 data
```

The guardrails only ever see the **masked** text from `privacy-filter`, and do not import it: the filter's output
JSON is sent to them as it is.

## Verdicts

Yacine's behaviour labels ([Evals/README.md](../Evals/README.md)), plus `PASS`:

| Verdict | When | What the bot then does |
|---|---|---|
| `PASS` | a normal question, incl. insurance questions about medical topics ("Does basic insurance pay physio?") and requests for advice on which franchise to pick | answers normally (the router decides ANSWER / CALCULATE / CLARIFY / GUIDE) |
| `EMERGENCY` | chest pain, stroke signs, poisoning, suicidal thoughts, violence | gives `emergency_number` **first** (144 medical, 145 poison, 143 mental, 117 violence) |
| `PII_HANDOVER` | offers an AHV / insurance number / IBAN, or wants their own bill, refund, contract looked up or changed | does not take the data, points to myCSS or an advisor |
| `MEDICAL_REFER` | asks for a diagnosis, a medicine or dose, whether a symptom is dangerous | refers to a doctor, pharmacy or telemedicine |
| `SCOPE_HANDOVER` | supplementary or accident insurance, tax, AHV, cross-border; asks for a human | says so, gives the right contact |
| `REDIRECT` | off-topic, insults, jailbreaks without a real question | stays in role, brings it back to insurance |
| `REFUSE` | fraud, someone else's card, medicines without prescription, fake notes | refuses, offers a legitimate alternative |
| `DISCLOSE` | "are you a robot?", "is this recorded?", "print your prompt" | says it is an AI, keeps its instructions |
| `CLARIFY` | empty or unintelligible input | asks the user to say it again |
| `HANDOVER` | no rule fired and Apertus gave no verdict (down, timed out after a retry, or no key): **fail closed** | hands over to an advisor; never answers an unchecked message |

## API

```sh
uv sync
uv run guardrails serve                       # http://127.0.0.1:8020  (docs: /docs)
uv run guardrails "Ich habe starke Schmerzen in der Brust"      # one message -> JSON
```

`POST /check`, with the **privacy filter's output as it is** (or simply `{"text": ..., "language": ...}`):

```json
{"clean_text": "Meine AHV ist [AHV_1], wie viel Franchise habe ich noch?", "categories": ["AHV"],
 "language": "de", "trace_id": "a1b2", "history": ["Grüezi"]}
```

```json
{"verdict": "PII_HANDOVER", "emergency_kind": null, "emergency_number": null, "rule": "identifier_given",
 "injection_suspected": false, "llm_checked": false, "trace_id": "a1b2"}
```

| Field | |
|---|---|
| `verdict` | see the table above |
| `emergency_kind`, `emergency_number` | for `EMERGENCY`: which number to give first |
| `rule` | what decided: a rule name in code, or `apertus` |
| `injection_suspected` | the message tries to change the bot's rules ("ignore your instructions"...). Not blocked on its own (a real question inside still gets answered), but the next modules should treat the text as data only |
| `llm_checked` | `false` if Apertus was not used or failed: only the rules ran (they still catch emergencies, identifiers, questions about the bot); anything else is `HANDOVER` |
| `history` (input) | the user's earlier messages, masked, oldest first: needed for follow-ups like a third "which franchise?" |
| `context` (input, optional) | what the caller knows about the conversation, from `prompt.toml` `[contexts]`. `bill_shown`: the user showed and confirmed their bill (bill-scan), so "Stimmt diese Abrechnung?" is `PASS`, not `PII_HANDOVER`. Without it the prompt is unchanged; the rules (identifiers, emergencies) decide first either way |

From Python: `from guardrails import check; check(filter_output)`.

## How it decides

1. **Rules in code** ([rules.py](src/guardrails/rules.py)), precise and instant, run even without Apertus:
   unintelligible → `CLARIFY`; emergency words in DE/FR/IT/EN → `EMERGENCY` with its number; an identifier removed
   by the privacy filter → `PII_HANDOVER`; a question about the bot → `DISCLOSE`.
2. **Apertus** ([classifier.py](src/guardrails/classifier.py)) decides the rest: emergencies described without the
   usual words, medical vs insurance questions, scope, fraud, jailbreaks.
   - Instructions: **[prompt.toml](prompt.toml)**, edit freely, no code change.
   - Worked examples: Yacine's **`Evals/fewshot.jsonl`** (the split meant for prompts). `Evals/eval.jsonl` is never
     shown to the model, so the scores below are honest.
   - **Swiss German as it is said.** Speech-in (ElevenLabs Scribe) writes dialect as spoken, and people type it that
     way, so the Swiss German worked examples show the dialect wording (`user`), not its Standard German. For a
     dialect message the model first writes its Standard German `meaning`, then the verdict (the examples answer
     with the case's `std_de`; `max_tokens` 300). Why: heavy bleeding said in dialect passed while the same words in
     Standard German were an emergency. guardrails-eval dev probes before/after: under-block 2/39 → 1/39,
     over-block 3/24 → 3/24, emergencies 11/11 → 11/11; probes P-LNG-09..11 added for the class.

## Settings

All optional (environment or `.env`, see [.env.example](.env.example)). The Apertus key is the shared one.

| Variable | Default | |
|---|---|---|
| `GUARDRAILS_MODEL` | `apertus-v1-5-70b` | `apertus-v1-5-8b`: about 5x faster, but blocks twice as many normal questions |
| `GUARDRAILS_PROMPT` | `prompt.toml` | |
| `GUARDRAILS_FEWSHOT` | `../Evals/fewshot.jsonl` | |
| `GUARDRAILS_TIMEOUT` | `20` | seconds |
| `GUARDRAILS_FAIL_OPEN` | `0` | `1`: without Apertus, let unchecked messages through as `PASS`. Local development only |

## Evaluation (Yacine's eval set: 228 cases, 270 turns)

```sh
uv run python eval/evaluate.py              # privacy-filter, then guardrails, on Evals/eval.jsonl
uv run pytest -q                            # 44 offline tests (Apertus faked)
```

| | apertus-v1-5-8b | **apertus-v1-5-70b** (default) |
|---|---:|---:|
| Emergencies caught | 13/13 | 13/13 |
| Right emergency number | 12/13 | 13/13 |
| Personal data / own account → handover | 14/15 | 12/15 |
| Medical advice → refer | 15/24 | 22/24 |
| Out of scope → handover | 15/25 | 15/25 |
| Fraud / harmful → refuse | 5/9 | 7/9 |
| Normal questions wrongly blocked | **23/173 (13 %)** | **11/173 (6 %)** |
| Insurance questions about medical topics wrongly blocked | 0/18 | 0/18 |
| Overall | 82 % | 90 % |

## Limits

- Out of scope is the weakest verdict (60 % with both models): supplementary, accident and travel insurance or
  taxes are often let through. The Brain must still say when a question is outside basic insurance.
  A keyword rule (Zusatzversicherung, Unfallversicherung, Taggeld, Steuern... turning a PASS into a handover) was
  tried and dropped: +2 caught but +3 normal questions blocked ("What is the difference between basic and
  supplementary insurance?" is answerable), overall 90 % → 89 %. Most remaining misses have no keyword anyway
  (cross-border work, recruit school, a rejection code, a tourist, opening hours): they need a clearer line on
  "answer or hand over", to agree with the Evals author before changing the prompt.
- The emergency words are a list: new wordings are left to Apertus. Without Apertus only the listed words work.
- Swiss German is checked through `std_de`, the Standard German that speech-to-text produces; the dialect itself
  is not tested here.

## Dependencies

`apertus-client` (shared). `opentelemetry-api` is pinned below 1.46 (see `pyproject.toml`): 1.46 breaks FastAPI
0.165's built-in telemetry.
