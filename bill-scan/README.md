# bill-scan

The voicebot's image path. The customer photographs a CSS statement or a doctor's bill and asks about it,
spoken or typed. The bot reads the bill, has the user confirm what it read, and explains step by step with
sources. It follows the same architecture as a spoken question ([archi-pt2](../research/architecture-exploration/archi-pt2.md)),
with the same checks. The only difference is that an image goes in instead of a question.

| # | Speech (archi-pt2) | Image (this module) | Code |
|---|---|---|---|
| 1-2 | User speaks; widget sends audio | User photographs the bill and records (or types) the instruction | `api.py` |
| 3 | Speech-in: transcribe, dialect | **Image-in**: local OCR (docTR), mask, Apertus reads the fields, code checks each one. **Speech-in** transcribes the instruction (locale, dialect) | `ocr.py` `privacy.py` `extract.py` `services.py` |
| 4 | text, dialect, confidence | fields, the calculator's check of the statement, a suggested franchise | `bill.py` |
| 5 | "Did I understand you correctly?" (editable) | **"Did I read your bill correctly?"**: a read-back sentence plus editable fields | `readback.py` |
| 6-7 | Safety-in: mask PII, classify | **Safety-in**: privacy-filter and guardrails on the instruction. The slots are the confirmed fields | `safety_in.py` |
| 8-9 | Brain: sources, calculator, answer | **Brain** (answer-engine): the same, plus the calculator's breakdown, CLARIFY when something is missing | `brain.py` |
| 10 | Safety-out: check the draft | **Safety-out**: amounts, result, sources, verdict, privacy. Fails once: the Brain is asked again | `safety_out.py` |
| 11 | text, source cards, Speech-out | text, source cards, the **calculation card**, Speech-out (tts-api). Fails twice: "can't answer reliably" + advisor | `orchestrator.py` `steps.py` |

Follow-up turns, such as the answer to the Brain's clarifying question, go through steps 6-11 again
(`/v1/bill-scan/turn`). The bill's facts stay in the session memory.

## What each step guarantees

- **Image-in.**
  - **OCR stays local.** The photo is read on this machine (docTR, Apache-2.0).
  - **Masking happens first.** The name, insurance and statement numbers, the payout account and its
    holder are masked after their labels, and the name everywhere else on the page. Then privacy-filter runs.
  - **Amounts survive masking.** Each amount gets a "CHF" in front first; privacy-filter would otherwise
    take the table rows ("180.00 180.00 0.00 0.00") for ID numbers.
  - **Apertus copies the fields.** It reads them as JSON at temperature 0.
  - **Every value is checked.** Each number and date must be printed on the bill, or it is dropped and
    listed in `rejected_fields`.
  - **Layout rules catch misreads.** In a "You receive / You pay" overview, a column total copied into
    "co-payment" or "your share" is a misread and is dropped.
  - **The document is treated as data.** Instructions hidden in it are reported (`document_contains_instructions`).
- **Calculator.** This is the answer-engine's calculator, one KVG implementation for the whole bot. It is
  a tool, not the model.
  - It checks the statement line by line and invoice by invoice.
  - When the statement prints no franchise (the CSS overview), it tries every level. If exactly one
    reproduces every invoice, step 5 offers it as "Franchise probably CHF 300". It is used only once the
    user confirms it.
- **Step 5.** The user always sees what the bot will work with before anything is explained.
  `needs_confirmation` marks reads to look at closely:
  - low OCR confidence;
  - a value dropped;
  - a suggestion or a missing field;
  - a statement that differs from the calculator.
- **Safety-in.** The instruction gets the same treatment as every spoken question: privacy-filter, then
  guardrails (EMERGENCY, PII_HANDOVER, MEDICAL_REFER, REFUSE, ..., failing closed). The Brain answers a
  non-PASS verdict with its safe template. The bill itself does not go to the guardrails: it always holds
  identifiers and medical words, so they would hand over every bill. Image-in covers its privacy.
- **Brain.** It gets the confirmed facts, the invoices (number, date, amounts; no names), the calculator's
  breakdown, and the user's masked instruction. It explains in words with sources, and asks when the bill
  amount or the franchise is missing.
- **Safety-out.** It runs in code, on top of the answer-engine's own checks:
  - every CHF amount comes from the bill, the calculator, the KVG parameters or the user;
  - a calculation states the calculator's result or the payout;
  - an explanation cites a source;
  - the answer does not call the statement wrong when the calculator confirms it, or the reverse;
  - no masked placeholder is shown or spoken.

  If a draft fails, the Brain is asked once more. If it fails twice, the bot says "I can't answer this
  reliably" and gives the advisor contact.
- **Calculation card.** The arithmetic is written by code from the calculator, so no sentence of the model
  can change a figure the user sees. For the CSS example:
  - Invoice 1 (01.01.2022), CHF 500: Franchise CHF 300 + 10 % of CHF 200 = CHF 20, so your share is CHF 320;
    you paid the doctor and get CHF 180 back.
  - Invoice 2 (02.01.2022), CHF 200: franchise already reached, 10 % = CHF 20; CSS paid the lab, so you pay
    CSS CHF 20.
  - Payout: CHF 180 − CHF 20 = CHF 160.

## Results (live, Apertus via the gateway, `static` retrieval)

| Document | Read | Step 5 | Calculator vs statement | Answer |
|---|---|---|---|---|
| Synthetic sample (`synthetic_leistungsabrechnung.pdf`) | all fields, none dropped | franchise 500 printed | 570 / 630, matches on 4 lines | CALCULATE, cites BAG, Safety-out OK |
| `_v2` (franchise 2'500, French) | all fields | — | 1'200 / 0, matches | CALCULATE |
| CSS example statement (photo, "You receive / You pay") | 2 invoices; misread column totals dropped | "Franchise vermutlich CHF 300" | 320 + 20 per invoice, payout 160, matches | explains 180 − 20 = 160. On an earlier run Safety-out caught the invented amounts 322 / 378 and asked again |
| Bill without a franchise | — | franchise missing | — | CLARIFY "Welche Franchise haben Sie?"; after the answer, 570 / 630 |

## Run

```bash
uv sync --extra ocr                      # docTR + torch (CPU is fine; ~180 MB of models on first use)
uv run bill-scan ocr bill.jpg            # OCR only, offline
ANSWER_ENGINE_RETRIEVAL__BACKEND=static uv run bill-scan scan ../research/input-data/data/synthetic_leistungsabrechnung.pdf \
    --say "Wieso muss ich 570 Franken bezahlen?" [--audio instruction.wav] [--locale gsw-BS] \
    [--yes] [--edit franchise_level=300] [--speak answer.mp3] [--chat]
uv run bill-scan serve                   # http://127.0.0.1:8040
uv run pytest && uv run ruff check src tests   # offline: no OCR model, no Apertus, no services
```

| Setting | |
|---|---|
| Apertus key | `apertus-client/.env` |
| Retrieval | the answer-engine's settings: knowledge-api at `KNOWLEDGE_API_URL`, or `static` |
| `SPEECH_IN_URL` | detection-transcription, for a recorded instruction (default `http://127.0.0.1:8001`) |
| `TTS_API_URL`, `TTS_API_KEY` | tts-api, for the spoken answer (default `http://127.0.0.1:8000`) |
| `BILL_SCAN_EXTRACT_MODEL` | the reading model (default `apertus-v1-5-70b`) |
| `--text-layer` | a PDF's text instead of the OCR (development only; a photo always goes through the OCR) |

## API

```
POST /v1/bill-scan/read     multipart: image, audio?, instruction?, locale, session_id?, trace_id?
  -> {scan_id, session_id, locale, instruction, instruction_source, readback, fields[{key,label,value,source}],
      document, rejected_fields, check, suggestion, needs_confirmation, ocr, privacy, warnings}

POST /v1/bill-scan/confirm  {scan_id, edits?: {franchise_level: 300}, instruction?, accept_suggestion?, speak?}
POST /v1/bill-scan/turn     {session_id, text, locale, dialect?, speak?}
  -> {session_id, trace_id, safety_in{verdict, rule, ...}, calculation, question,
      answer (the answer-engine's AnswerResult: display_text, speech_text, citations, behaviour, ...),
      safety_out[{ok, failed, detail}], steps{title, lines}, speech{text, locale, audio_mp3_base64?}}
```

- **Fail closed.** If Apertus or Speech-in is unavailable during the read, the API returns 503, and a
  bill is never explained half-read.
- **Expiry.** A read expires after 30 minutes unconfirmed. The read stores only masked fields; the image,
  the audio and the raw OCR text are never stored or logged.

## Limits

- **Testing.** Only the synthetic samples and the CSS example (fictitious data) were tested. No real bill
  was used, and none should be committed.
- **Already paid.** "Already paid before this bill" is the yearly total minus this bill. If the statement
  prints neither, the Brain states its assumption ("nothing paid yet this year"). The franchise suggestion
  assumes the same.
- **Ambiguous rows.** An invoice row with 0 received and 0 to pay is read as "you paid it all
  (franchise)". The check marks it uncertain, not wrong.
- **Supplementary insurance** (VVG) bills are not split. The KVG rules do not apply.
- **Umlauts.** docTR's default recogniser drops umlauts. The amounts are not affected.
- **Brain wording.** The Brain's wording is the answer-engine's. On the CSS example it sometimes adds a
  second clarifying question after the franchise was confirmed.
- **In-process engines.** The Brain and Safety-in run in-process, because the bill's slots must be in the
  same memory as the follow-ups. Once answer-engine and guardrails run as services with a shared session
  store, `brain.py` and `safety_in.py` can call them over HTTP instead.
