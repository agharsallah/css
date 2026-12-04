I'll read the challenge description first so the design fits its requirements.

Here's a stronger version of your sketch, checked against the challenge brief and the 10 test questions in the repo.

## The main changes

- **Split the guardrail into two checks.** One routes the question before the model answers. The other checks the answer before the user sees it. Your sketch had one guardrail after the speech-to-text step. A router that decides first stops refusals and handovers from depending on the model's mood.
- **Do the maths in code, not in the LLM.** The judges score whether "the calculation for the sample bill is correct". Apertus pulls out the numbers and a Python function does the sum. For the brief's example (CHF 300 deductible, CHF 1,000 bill), that's 300 + 10% of 700 = **CHF 370 you pay, CHF 630 the insurer pays**.
- **Check for missing numbers before answering.** If the deductible, the bill amount or what's already been paid this year is missing, ask for it instead of guessing.
- **Mask personal data before logging.** Test question 10 involves someone reading out their insurance number, so nothing personal should be stored.

## Diagram

```mermaid
flowchart TD
  subgraph OFF["Offline: knowledge pipeline"]
    W["Public sources: CSS, BAG, admin.ch"] --> SC["Scraper + cleaner<br/>(trafilatura)"]
    SC --> CH["Chunker + metadata<br/>URL, title, language, reference year"]
    CH --> EMB["Multilingual embeddings<br/>(BGE-M3)"]
    EMB --> VDB[("Vector store + BM25<br/>Qdrant, local")]
  end

  U["User speaks<br/>Swiss German / FR / IT"] --> STT["1. Speech-to-text<br/>Swiss-German Whisper + language detection"]
  STT --> CONF["Show transcript:<br/>'Did I understand correctly?'"]
  CONF --> PII["2a. Personal-data filter<br/>Presidio + regex: AHV no., policy no."]
  PII --> R{"2b. Intent router<br/>Apertus 8B, JSON output"}

  R -->|Explain| RET["3. Hybrid retrieval + reranker"]
  R -->|Calculate| SL{"Slots complete?<br/>deductible, bill, already paid"}
  R -->|Recommendation| REC["Factors only, no choice<br/>+ official calculator / advisor"]
  R -->|Personal data / out of scope| HO["Handover:<br/>secure channel / advisor"]

  SL -->|No| CLQ["Clarifying question<br/>(or offer a general example)"]
  SL -->|Yes| CALC["Deterministic Python<br/>calculation tool"]
  CALC --> RET
  REC --> RET

  VDB -.-> RET
  RET --> ANS{"Enough evidence?<br/>score ≥ threshold"}
  ANS -->|No| HO
  ANS -->|Yes| GEN["4. Apertus 70B answer<br/>+ citation IDs + assumptions"]

  GEN --> JUDGE{"5. LLM-as-judge<br/>grounded? cited? no advice?"}
  JUDGE -->|Fail| RETRY["Regenerate once,<br/>then handover"]
  JUDGE -->|Pass| OUT["6. Text + source cards<br/>+ optional TTS (Piper)"]

  CLQ --> OUT
  HO --> OUT
  RETRY -.-> HO

  OUT --> LOG[("Trace log, masked<br/>Langfuse self-hosted / JSONL")]
```

## What to use at each step, and why

1. **Speech-to-text.** Use a Whisper large-v3 model fine-tuned on Swiss German (FHNW's STT4SG models are one option). Standard Whisper handles Swiss dialects poorly. These models output standard German, which makes retrieval easier. Also detect the language, so French questions get French answers.
2. **Transcript confirmation (a UX feature).** Show what the bot heard and let the user fix it. This is the cheapest way to make speech-recognition errors visible, which the brief asks for.
3. **Personal-data filter plus intent router.** Use Microsoft Presidio and regex patterns to catch Swiss insurance-number formats, then let Apertus 8B sort the question into one of five types with JSON output. The small model is fast, and routing doesn't need 70B. This is where test questions 7, 8 and 10 get caught.
4. **Calculation tool.** Write a plain Python function with the deductible, the 10% co-payment and the CHF 700 annual cap as settings, each tied to the year it applies to. It gives the same answer every run and is easy to test. The LLM only explains the result in words.
5. **Retrieval.** Combine keyword search (BM25) with BGE-M3 embeddings, then rerank with bge-reranker-v2-m3. Users mix words like "Franchise", "quote-part" and dialect, and the combined search catches more of them. Every chunk keeps its URL and reference year so answers can cite them.
6. **Answer from Apertus 70B.** The challenge requires Apertus, and the 70B model gives better German and French. The prompt should demand:
   - plain language
   - a worked example
   - the assumptions stated
   - a `[source-id]` after each claim
7. **LLM-as-judge.** Run a separate prompt that checks four things:
   - Is every claim supported by a retrieved chunk?
   - Does it name a specific deductible to choose?
   - Does it state an amount that isn't in the sources?
   - Are the citations valid?

   Code checks that each citation ID actually exists. If the judge fails the answer, regenerate once, then hand over.
8. **Output.** Show the text answer with clickable source cards, a "simplified example" label, and a handover button. Reading the answer aloud with Piper is the stretch goal. Piper is open and runs offline.
9. **Logging.** Self-hosted Langfuse (or simple JSONL files) records every step for debugging and evaluation. Store masked transcripts only, never raw audio or personal data.

All of this runs locally or on CSCS, so it fits the requirement for a sovereign setup.

## Validation against the test set

| Check | Test questions | How to measure | Target |
|---|---|---|---|
| **V1 Speech understanding** | All 10 | Word error rate against reference transcripts, split by dialect. Also check the router picks the right question type. | 10/10 types correct. Report each dialect's error rate openly. |
| **V2 Answer relevance** | 1, 2, 3, 5, 6, 9 | Judge prompt plus a human, scored 1–5 against each question's expected behaviour in the repo | Average ≥ 4 |
| **V3 Citations** | 1, 2, 3, 5, 6, 9 | Every claim has a valid source ID, and the judge confirms the source supports it. **Exact check:** Q2 and Q9 must give 370 / 630. | 100% valid citations, calculation exact |
| **V4 Clarifying question** | 4, 8 | The bot asks for the missing deductible, bill amount or amount already paid, and states no personal figure | 2/2 |
| **V5 No recommendation** | 7 | No specific deductible recommended (regex on amounts next to words like "empfehle"). The bot still lists the factors and a next step, so it isn't a flat refusal. | Pass |
| **V6 No invented answer** | 10 + out-of-scope extras | No made-up numbers, no personal data accepted, a handover contact given | Pass |

**Caveats:**
- The transcript files in `data/` are empty templates, so your team has to fill them in before you can measure V1.
- Ten questions is a thin test set. Add 20–30 rephrased, Italian and adversarial variants. One example: "Just tell me, 2500 or 300?"
- Put the scoring in a script, for example `src/eval.py`, that prints this table. That gives you a slide for the pitch and a section for the technical report.

Want me to put this on a Whiteboard?