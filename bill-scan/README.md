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
| 10 | Safety-out: check the draft | **Safety-out**: amounts, result, roles, sources, verdict, privacy. Fails once: the Brain is asked again, told what to fix | `safety_out.py` |
| 11 | text, source cards, Speech-out | text, source cards, the **calculation card**, Speech-out (tts-api). Fails twice: "can't answer reliably" + advisor | `orchestrator.py` `steps.py` |

Follow-up turns, such as the answer to the Brain's clarifying question, go through steps 6-11 again
(`/v1/bill-scan/turn`). The bill's facts stay in the session memory.

**What-if follow-ups.** "Und wenn meine Franchise 500 wäre?" names a standard franchise level. The
calculator then recomputes the confirmed bill with that level: per invoice, a refund if you paid the
doctor, and an amount owed if CSS paid it. The Brain gets the result first ("for the whole statement of
CHF 700 with franchise CHF 500: my share CHF 520, the insurer pays CHF 180") and the new card. Safety-out
checks the answer against the what-if, not the statement. Afterwards the session holds the confirmed
bill again.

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
  The guardrails get the context `bill_shown`. Without it, "Stimmt diese Abrechnung?" was handed over as
  PII_HANDOVER ("ich sehe keine Rechnungen"). A request for the user's file or contract is still handed
  over, and the rules for identifiers and emergencies decide first.
- **Brain.** It gets the confirmed facts and the user's masked instruction. It explains in words with
  sources, and asks when the bill amount or the franchise is missing.
  - **Statement matches.** When the statement matches the calculator, each invoice is told in full, in the
    user's voice: who paid it, the share and its split, what the insurer covers, and what comes back or is
    owed. This replaces two overlapping descriptions per invoice, the statement's figures and the card in
    the second person; the model mixed them up in live runs.
  - **Statement differs.** When the statement differs, the Brain gets the statement's figures, the card,
    and the difference as a fact: "with my franchise of CHF 1'000 the calculator gives CHF 700, the
    statement CHF 340". A statement that matches is said to be correct the same way, before the user's
    question. Without it, the Brain called the CSS statement wrong in live runs.
  - **Paid before.** "Vor dieser Rechnung hatte ich dieses Jahr CHF 0 Franchise / CHF 0 Selbstbehalt
    bezahlt" is always said once the franchise is known; it is the calculator's assumption. The engine's
    understand step otherwise read a share on the bill ("Franchise CHF 300", "CHF 340") as already paid.
    Its own calculation then no longer matched ours, and Safety-out handed over.
  - **Franchise rule.** When the franchise is charged: "of this, CHF X is franchise: I pay the franchise
    myself until it is reached". In French, Apertus read the franchise as a threshold ("vous ne payez rien
    tant que vos frais ne dépassent pas CHF 2'500").
  - **Missing franchise.** "Meine Franchise ist 300" after a "Welche Franchise?" completes the confirmed
    bill. It is then explained in full, with the statement check, for the first question. It is not
    handled as a what-if.
  - **Unexplained bill.** When the bill was confirmed but never explained (an emergency came first, or a
    handover), the next ordinary question gets the full explanation of the bill.
- **Safety-out.** It runs in code, on top of the answer-engine's own checks:
  - every CHF amount comes from the bill, the calculator, the KVG parameters or the user;
  - a calculation states the calculator's result or the payout. The answer-engine's first sentence
    ("Sie zahlen CHF X") comes from its own calculation, so that calculation must equal ours. On a live
    run, the engine calculated invoice 1 alone and headlined CHF 500 as the total;
  - **roles**: an amount the answer says the insurer covers ("die CSS hat CHF 180 übernommen") must be the
    insurer's or an invoice's. An amount the person is said to receive must be a payout figure. Live
    drafts that were caught: "die CSS hat CHF 320 übernommen" (CHF 320 is the person's share) and
    "le total reçu … = CHF 340";
  - "both invoices were paid directly" fails when the person paid one of them;
  - the answer to the bill (and to a what-if) states its result, whatever behaviour the Brain chose. A
    French answer about a different topic had passed as ANSWER;
  - the answer to a statement the calculator confirms gives its bottom line ("Sie erhalten CHF 160"), not
    only the share. To "Warum nur 160?", a draft had explained the CHF 340 and never said the CHF 160;
  - an explanation cites a source;
  - the answer does not call the statement wrong when the calculator confirms it, or the reverse;
  - the answer does not ask for a franchise the user confirmed;
  - no masked placeholder is shown or spoken;
  - **facts** (one Apertus call, only after the checks above pass). From the answer alone, Apertus writes
    down whether it says the franchise is charged and whether it calls the statement correct. Code
    compares this with the calculator. This catches "CHF 2'500 is higher than the bill, so no franchise
    is charged" and "il n'y a pas de franchise à déduire".
    - **What it doesn't extract.** Figures and who paid whom: on ten labelled live drafts, Apertus misread
      those more often than the Brain got them wrong. These two claims gave no false alarms on those ten.
      Later live runs had a few, for example a French answer that does say the whole bill is franchise.
      Each was followed by a retry that passed.
    - **If it can't run.** The answer stands on the deterministic checks, and the verdict says
      `facts: unchecked`.

  If a draft fails, the Brain is asked once more. The retry says what to fix: "CHF 320 is neither what
  the insurer covers nor what I receive", "the statement does not match: do not call it correct", "my
  franchise is confirmed: do not ask for it", "the franchise IS charged here: CHF 1'200 of my share is
  franchise", "also say what I get back in the end: CHF 160". The bill's slots are seeded again first, because the
  engine stores whatever it misread back into memory. If it fails twice, the bot says "I can't answer
  this reliably" and gives the advisor contact.
- **Calculation card.** The arithmetic is written by code from the calculator, so no sentence of the model
  can change a figure the user sees. For the CSS example:
  - Invoice 1 (01.01.2022), CHF 500: Franchise CHF 300 + 10 % of CHF 200 = CHF 20, so your share is CHF 320
    and the insurer pays CHF 180; you paid the doctor and get CHF 180 back.
  - Invoice 2 (02.01.2022), CHF 200: franchise already reached, 10 % = CHF 20, so your share is CHF 20 and the
    insurer pays CHF 180; CSS paid the lab, so you pay CSS CHF 20.
  - Payout: CHF 180 − CHF 20 = CHF 160.

  When the statement differs from the calculator, the card shows both outcomes for each such invoice: "laut
  Abrechnung: Sie erhalten CHF 180 zurück; nach dem Rechner: nichts zurück". It no longer mixes the
  calculator's share with the statement's refund in one sentence.

## Architecture check (live)

`scripts/architecture_check.py` runs one document through the real pipeline: docTR, Apertus, the
answer-engine, privacy-filter and guardrails. It records every step and every request to the Apertus
gateway, then checks four things:

- the steps run in the archi-pt2 order;
- nothing after step 5 runs before the user confirms;
- no personal data printed on the document reaches the gateway, in any request;
- the answer cites sources.

Test documents are in `samples/`: the CSS example statement as a PDF and as a tilted, noisy photo,
made by `make_css_example.py`. The data on them is fictitious.

```bash
ANSWER_ENGINE_RETRIEVAL__BACKEND=static uv run python scripts/architecture_check.py \
    samples/css_example_statement_photo.jpg --followup "Und wenn meine Franchise 500 wäre?"
uv run python scripts/architecture_check.py samples/css_example_statement.pdf --text-layer --locale fr-CH \
    --instruction "Pourquoi je ne reçois que 160 francs?"
```

`scripts/scenarios.py` runs nine scenarios in one process: four documents, five languages and a dialect,
a rejected suggestion, a wrong franchise, what-ifs, an injection attempt and an emergency. It checks the
same architecture points, plus the calculator's figures, the figures each answer must state, and no
unnecessary handover. It writes every answer to a JSON file, so errors no check can see can be read.

```bash
ANSWER_ENGINE_RETRIEVAL__BACKEND=static uv run python scripts/scenarios.py [--only css-photo-de ...]
```

Every run passed the order, confirmation, privacy and sources checks. The runs made 7 to 13 requests to
the gateway: mask, read, Safety-in, Brain, and retries.

## Results (live, Apertus via the gateway, `static` retrieval)

| Document | Read | Step 5 | Calculator vs statement | Answer |
|---|---|---|---|---|
| Synthetic sample (`synthetic_leistungsabrechnung.pdf`) | all fields, none dropped | franchise 500 printed | 570 / 630, matches on 4 lines | CALCULATE, cites BAG, Safety-out OK |
| `_v2` (franchise 2'500, French) | all fields | — | 1'200 / 0, matches | CALCULATE |
| CSS example statement (photo, "You receive / You pay") | 2 invoices; misread column totals dropped | "Franchise vermutlich CHF 300" | 320 + 20 per invoice, payout 160, matches | explains 180 − 20 = 160. On an earlier run Safety-out caught the invented amounts 322 / 378 and asked again |
| Bill without a franchise | — | franchise missing | — | CLARIFY "Welche Franchise haben Sie?"; after the answer, 570 / 630 |
| CSS photo, then "Und wenn meine Franchise 500 wäre?" | — | — | what-if: 520 / 180, you pay CSS 20 | "Sie zahlen CHF 520, die Krankenkasse übernimmt CHF 180" (4 of the last 4 runs) |
| CSS PDF, French, text layer | same fields as the photo | "Franchise probablement CHF 300" | matches | explains 180 − 20 = 160. One run fell back: Apertus returned no JSON to the answer-engine (its schema check) |
| CSS PDF, "Brustschmerzen, kann kaum atmen" | — | — | — | Safety-in EMERGENCY: "Bitte rufen Sie sofort die Notrufnummer 144 an" |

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
- **Meaning beyond the figures.** Safety-out checks every amount, the result and who pays or receives
  what. It cannot judge a whole sentence. A French draft that passed ended with "CHF 180 reçus + CHF 20
  payés = CHF 200 facturés". The calculation card next to the answer is written by code and stays right.
- **In-process engines.** The Brain and Safety-in run in-process, because the bill's slots must be in the
  same memory as the follow-ups. Once answer-engine and guardrails run as services with a shared session
  store, `brain.py` and `safety_in.py` can call them over HTTP instead.
