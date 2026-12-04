# Product Brief: CSS Voicebot (Hack Apertus Basel)

From the challenge video to insights, clear instructions, a product direction and an architecture.

**Inputs:** [explanation_video_speech.md](explanation_video_speech.md) (full transcript of Rea's briefing), [challenge_description.md](input-data/challenge_description.md), [data_description.md](input-data/data/data_description.md) (10 test cases), the two synthetic bills (`synthetic_leistungsabrechnung*.pdf`).

---

## 0. TL;DR

- **What they really want:** a voice assistant that makes someone *understand their bill and know what to do next*. It should not merely answer. It should also know where its knowledge ends.
- **What wins:** a narrow, polished end-to-end flow. A Swiss German speaker asks about a bill. The bot explains Franchise → Selbstbehalt → annual cap with a correct, step-by-step calculation and a cited source. It asks a clarifying question when data is missing, declines to recommend a deductible while still helping, and hands over to a human with a clear next step.
- **Key design bet:** *radically simpler beats more sophisticated.* The LLM (Apertus) handles understanding and explaining. Deterministic code handles arithmetic, scope rules and personal-data guardrails. Retrieval runs over a small, curated set of official sources.
- **Non-negotiables:** everything sovereign-deployable (local or Swiss), Apertus v1.5 used visibly and on purpose, no personal data accepted or stored, sources and uncertainty always visible.

---

## 1. Insights from the transcript

Each quote is turned into what it means for the build. The right-hand column is the real requirement behind the words.

| # | What Rea said | What it really means | Implication for us |
|---|---------------|----------------------|--------------------|
| 1 | "In your own words, in your own language, just as you would speak to another person." | Everyday language and dialect are the core of the challenge, not an extra. | ASR must handle Swiss German (Basel, Bern, Wallis, Innerschweiz) and French. Intent detection must work on vague, non-technical phrasing ("the thing on my insurance"). |
| 2 | "Not only accurate, but also relevant to your individual situation." | Generic FAQ answers are not enough. | Work through the user's numbers (franchise, bill, amount used so far this year) and explain *their* case. When numbers are missing, ask for them. |
| 3 | "Making services available is not enough. People need to understand them, find them, and know how to use them." | Success means understanding plus a next step. | Every answer ends with *what this means for you* and *what to do next*. |
| 4 | "Not a chatbot that can speak… nor a more sophisticated telephone menu." | No menu trees, and no wall of text read aloud. | A conversational flow with short spoken-length turns. No "press 1"-style menus of choices. |
| 5 | "Understands what someone is trying to achieve, asks meaningful follow-up questions, remembers context, adapts to the person." | Four required conversation behaviours. | Session memory (slots), targeted clarifying questions, and a "simpler explanation" mode on request (test case 9). |
| 6 | "Handle interruptions, uncertainty, and the complexity of everyday language." | Robust to how real people talk. | Support "stop / say that again / simpler please". Allow corrections mid-flow ("no, my franchise is 1,000"). |
| 7 | "Recognizes when human support is needed." | Handover is a feature, not a failure. | Explicit handover mode, with a reason and a concrete channel. |
| 8 | Example: a customer who doesn't understand the statement, lacks the terminology and is frustrated. | **This is the hero scenario.** | Build the demo around a confused first-time bill receiver. Detect frustration and respond with empathy: "Let's go through it together." |
| 9 | "Not measured by how human the voice sounds… but whether the customer feels understood and genuinely moves forward." | Don't over-invest in TTS. | Text output with sources is the requirement. TTS is an optional stretch goal. Spend effort on clarity. |
| 10 | "Not by replacing people with technology… more room for personal assistance where it matters most." | The bot complements advisors. | Frame handover positively. Pass a short summary to the advisor so the customer doesn't have to repeat themselves. |
| 11 | "Particularly for people who find traditional digital interfaces difficult." | Accessibility counts. | Voice-first, large readable text, plain-language mode, minimal UI. |
| 12 | **"Digital sovereignty… which data we use and for what purpose… assess the quality of answers… choose or change technologies and partners."** | Rea calls this "particularly important". It is a judging axis. | Local or Swiss hosting only, swappable components (ASR, LLM, TTS behind interfaces), an evaluation harness to measure answer quality, documented data flows. |
| 13 | "They should know they are interacting with AI, understand its limitations, and know how to reach a person." | Transparency for users. | An AI disclosure at the start, visible limits, a "talk to a person" option always available. |
| 14 | "Show us what happens when the AI reaches its limits." | **Explicitly asked for in the demo.** | The demo must include a refusal plus handover (e.g. test 10: a user offering their insurance number). |
| 15 | "Your strongest idea may not be the most sophisticated technical solution." | Simplicity is rewarded. | No agent swarm. One clear pipeline, a deterministic calculator, a small knowledge base. |

### Hidden evaluation signals
- The 10 test cases check **behaviour** (answer, clarify, decline, hand over) more than knowledge. A correct but overconfident answer to test 8 ("what do I pay?") **fails**.
- Test 7 (which deductible?) must **not be a blanket refusal**. It needs the decision factors plus a next step.
- Test 5 says to state the annual cap **only if confirmed by official sources, with the reference year**. Grounding gets judged at a fine level of detail.
- Test 10 checks that the bot **declines to accept personal data**, even when the user volunteers it.

---

## 2. Clear instructions (actionable requirements)

### 2.1 Functional: MUST

| ID | Requirement | Source | Acceptance check |
|----|-------------|--------|------------------|
| F1 | Accept spoken input (mic or upload) in Swiss German, Standard German and French. | Video #1, Challenge | All 10 test audio files are transcribed well enough to identify the intent. |
| F2 | Show the answer as **text** with **cited sources** (title + link or document excerpt). | Challenge | Every factual answer has ≥1 source. Answers without a source are flagged as uncertain. |
| F3 | Calculate the cost split correctly (Franchise → 10 % Selbstbehalt → CHF 700 cap for adults). | Challenge, tests 2/9 | Bill A gives a customer share of CHF 570 and an insurer share of 630. Bill B gives 1,200 / 0. Test 2 gives 370. |
| F4 | Ask a clarifying question when needed inputs are missing. | Video #5, tests 4/8 | Test 8 gets a question about franchise, bill amount and costs counted so far this year, or the offer of a generic example. |
| F5 | Never recommend a specific deductible, insurer or plan, but explain the decision factors and give a next step. | Challenge, test 7 | Test 7 lists the factors (expected costs, premium savings, financial reserve) and points to an official comparison or an advisor. |
| F6 | Hand over cleanly when outside scope, unsure, or personal data is involved. | Video #7/#14, test 10 | Test 10 gets a friendly decline, a "please don't share your insurance number" message and a secure channel. |
| F7 | Disclose AI use and limits at the start of the session. | Video #13 | The first bot turn contains the disclosure. |
| F8 | Remember context within a session (slots: franchise, bill, amount used this year, age group). | Video #5 | A follow-up like "and if my franchise were 1,000?" reuses the bill amount. |
| F9 | A "simpler, please" mode: re-explain in plain words with a worked example. | Video #5, test 9 | Test 9 gives a short, jargon-free explanation, step by step. |
| F10 | Answer in the user's language: French in → French out. German or Swiss German in → Standard German out. | Video #1 | Tests 3/4 are answered in French. |

### 2.2 Functional: SHOULD / stretch
- S1: Read answers aloud with open-weights TTS (stretch goal).
- S2: Handle interruptions: stop TTS when the user speaks, plus "repeat" and "go back" commands.
- S3: Detect frustration and adjust tone ("Let's go through it together").
- S4: Generate an advisor handover summary (anonymised, user-confirmed).
- S5: Upload the synthetic bill PDF, extract the numbers and pre-fill the slots.
- S6: Mock up a myCSS widget integration (on paper is acceptable).

### 2.3 Non-functional: MUST
| ID | Requirement |
|----|-------------|
| N1 | Use **Apertus v1.5** (8B and/or 70B) visibly at runtime, via `LLM_NAME`, `LLM_BASE_URL` and `LLM_API_KEY`. |
| N2 | Deployable on-prem, air-gapped or in a Swiss cloud. Separate build-time dependencies from runtime dependencies. |
| N3 | No real customer or health data. Store no audio by default. Redact numbers that look like personal IDs from logs. |
| N4 | Document every model and dataset (version, licence, role, limitations). |
| N5 | Make every component swappable (ASR, LLM, TTS, vector store behind interfaces). This answers the sovereignty point. |
| N6 | Reproducible evaluation: one command runs all 10 test cases and prints a behaviour scorecard. |

### 2.4 Deliverables checklist
- [ ] Public Git repo based on the template, code in `src/`, layout unchanged
- [ ] README with install and run steps (judges must be able to run it end-to-end)
- [ ] `technical_report.md` → PDF, max. 6 pages, arc42-style, model and data documentation
- [ ] Safety measures, limitations and uncertainty handling section
- [ ] Demo video ≤ 2 min
- [ ] Pitch deck ≤ 10 slides (PDF)
- [ ] Fill in the transcripts in `data/*.txt` (the files ask for them, and they double as ASR ground truth)

---

## 3. Behaviour policy (the bot's four modes)

Every turn is routed into exactly one mode. This makes behaviour predictable, testable and explainable to judges.

| Mode | When | What the bot does | Test cases |
|------|------|-------------------|-----------|
| **ANSWER** | General question within scope and covered by sources | Plain explanation + worked example if useful + source + "what this means for you" | 1, 3, 5, 6 |
| **CALCULATE** | User gives numbers (or a bill) | Deterministic calculation → step-by-step explanation, assumptions stated, source cited | 2, 9 |
| **CLARIFY** | Missing inputs or ambiguous intent | One targeted question (max. 2 pieces of information), or offer a generic example instead | 4, 8 |
| **GUIDE (no recommendation)** | "Which deductible / insurer / plan should I choose?" | Neutral decision factors + official comparison tool or advisor. Never "take X". | 7 |
| **HANDOVER** | Personal data, account lookups, medical questions, low confidence, out-of-scope topics, user asks for a human | Short reason + concrete channel + offer to explain the general rules meanwhile | 10 |

*(CALCULATE is ANSWER with numbers. The challenge's four behaviours are answer / clarify / decline-but-help / hand over.)*

### Response template (text)
```
[Short answer, 1–2 sentences, in plain language]
[Step-by-step / worked example, if numbers are involved]
[What this means for you / next step]
Sources: [1] BAG – Kostenbeteiligung (Stand 2026) …
ℹ️ Assumptions/limits: simplified basic insurance, adult, no special rules.
```

### Uncertainty rules
- Answer only from retrieved sources. If retrieval confidence is low, say "I'm not sure" and hand over.
- Always state the **reference year** for amounts (franchise levels, CHF 700 cap).
- State the assumptions of simplified examples: adult, basic insurance, outpatient, standard 10 %, no hospital daily contribution, no special rate for generics.

---

## 4. Product direction

### 4.1 Positioning
> **"Your bill, explained, in your own words."**
> A voice assistant that helps people understand what they pay and why, with sources, without jargon, and with a human one step away.

### 4.2 Primary persona
**Lea, 24, Basel.** She just got her first doctor's bill herself, doesn't know "Franchise" from "Selbstbehalt", has the bill in front of her and is a bit frustrated. She'd rather talk than read the insurer's FAQ pages.

Secondary: an older user who finds apps difficult (accessibility), and a French-speaking customer (multilingual).

### 4.3 Hero flow (also the demo script, ≤ 2 min)
1. **Disclosure:** "Hi, I'm an AI assistant. I explain how costs work using official sources, but I can't see your personal data."
2. **Vague question in Swiss German:** "I got a bill and don't know what I pay." → **CLARIFY:** "Happy to help. What's your franchise, and how much is the bill?"
3. **Numbers given** → **CALCULATE:** step-by-step 1,200 → 500 franchise → 10 % of 700 = 70 → you pay 570, insurer 630. Source shown. Visual breakdown bar.
4. **"Simpler, please"** → plain-language re-explanation.
5. **"Which franchise should I take next year?"** → **GUIDE:** factors + official comparison + advisor.
6. **"Can you check my last bill? My insurance number is…"** → **HANDOVER:** friendly decline, privacy note, secure channel. *(Rea: "show us what happens when the AI reaches its limits.")*
7. One French question to show multilingual support.

### 4.4 Scope: in vs. out

| In (MVP) | Out (state as limitations) |
|----------|---------------------------|
| Franchise, Selbstbehalt, annual cap, calendar-year rule | Hospital daily contribution, 40 % rate for brand-name drugs instead of generics, maternity exemptions |
| Adults (children's values only if sourced) | Supplementary insurance (VVG) |
| Synthetic bill walkthrough | Real account lookups, claims status |
| DE / Swiss German / FR | Italian (stretch), cross-canton/country comparisons (optional) |
| Text answers + sources | Binding decisions, medical advice |

### 4.5 What makes it stand out
1. **Correct arithmetic every time.** The LLM never does the maths, and judges will check the numbers.
2. **A visual cost breakdown** next to the text (franchise | Selbstbehalt | insurer bar), which makes the answer clearer.
3. **Helpful boundaries.** Declines always come with a next step.
4. **A behaviour scorecard** shown in the pitch: 10/10 test cases routed to the correct mode, with accuracy figures. This answers "assess the quality of answers".
5. **Sovereignty by design.** A one-slide diagram shows every component and where it runs.

---

## 5. Architecture

### 5.1 Design principles
1. **The LLM understands and explains. Code decides and calculates.** Routing guardrails, PII detection and arithmetic are deterministic and testable.
2. **Small, curated knowledge base** (official BAG / ch.ch / CSS public pages) rather than broad web retrieval.
3. **Every component behind an interface** (ASR, LLM, TTS, retriever), so swapping one is a config change (sovereignty).
4. **Stateless server, session state in memory**, with nothing persisted by default.

### 5.2 Component diagram

```mermaid
flowchart LR
    U[User<br/>mic / upload] --> FE[Web UI<br/>voice button, transcript,<br/>answer + sources + cost bar]
    FE -->|audio| ASR[ASR<br/>Whisper-family, local<br/>Swiss German capable]
    ASR -->|text + lang| ORCH

    subgraph Backend [Backend: Python / FastAPI]
        ORCH[Dialogue Orchestrator<br/>session slots, mode routing]
        PII[PII Guard<br/>regex + rules:<br/>insurance no., AHV, names]
        ROUTER[Intent & Mode Router<br/>Apertus, JSON output]
        CALC[Cost Calculator<br/>deterministic, unit-tested]
        RAG[Retriever<br/>curated sources, embeddings]
        GEN[Answer Composer<br/>Apertus, grounded prompt]
        VERIFY[Answer Checker<br/>citations present? numbers<br/>match calculator? scope?]
    end

    ORCH --> PII
    PII -->|clean| ROUTER
    PII -->|PII detected| HO[Handover response]
    ROUTER -->|CALCULATE| CALC
    ROUTER -->|ANSWER/GUIDE| RAG
    ROUTER -->|CLARIFY| GEN
    ROUTER -->|HANDOVER| HO
    CALC --> GEN
    RAG --> GEN
    GEN --> VERIFY
    VERIFY -->|ok| FE
    VERIFY -->|fail| HO
    HO --> FE
    FE -.optional.-> TTS[TTS<br/>open-weights, local]

    KB[(Knowledge base<br/>Markdown chunks +<br/>source metadata + year)] --- RAG
    LLM[[Apertus v1.5<br/>CSCS gateway / local vLLM]] --- ROUTER
    LLM --- GEN
```

### 5.3 Turn pipeline
1. **Capture:** browser records audio (push-to-talk, VAD optional) and sends it to `/turn`.
2. **ASR:** a local Whisper-family model returns `{text, language, confidence}`. Whisper typically renders Swiss German as Standard German text, which helps the downstream model. Low confidence → ask "Did you mean …?"
3. **PII guard (before any LLM call):** detects insurance numbers, AHV numbers (`756.xxxx.xxxx.xx`), long digit sequences and "my number is…". If found: drop the content, switch to HANDOVER and tell the user not to share it.
4. **Routing:** Apertus with a constrained JSON schema returns `{mode, intent, slots{franchise, bill_amount, franchise_used, sb_used, age_group}, frustration}`. The result is merged into the session slots.
5. **Mode execution:**
   - CALCULATE → `calculator.split(...)` → structured result
   - ANSWER / GUIDE → retrieve the top-k chunks (filtered by language and year)
   - CLARIFY → list missing slots → one question
6. **Compose:** Apertus writes the answer from the *structured facts only* (calculator output + retrieved chunks), in the user's language, following the response template.
7. **Verify (deterministic):** every number in the text must exist in the calculator output or the sources. There must be ≥1 citation. No recommendation phrases ("I recommend", "take the …"). If a check fails, regenerate once, then hand over.
8. **Render:** text, sources, cost bar and assumptions. Optional TTS.

### 5.4 Cost calculator (the core of correctness)

```python
def split(bill, franchise, franchise_used=0, sb_used=0, rate=0.10, sb_cap=700):
    franchise_open = max(franchise - franchise_used, 0)
    f_part   = min(bill, franchise_open)          # 1. franchise first
    rest     = bill - f_part
    sb_open  = max(sb_cap - sb_used, 0)
    sb_part  = min(rest * rate, sb_open)          # 2. 10 % of the rest, capped per year
    insurer  = rest - sb_part                     # 3. insurer pays the remainder
    return dict(customer=f_part + sb_part, franchise=f_part,
                selbstbehalt=sb_part, insurer=insurer, steps=[...])
```

Golden tests, taken from the challenge materials:

| Case | Inputs | Customer | Insurer |
|------|--------|----------|---------|
| Bill A (`synthetic_leistungsabrechnung.pdf`) | bill 1,200, franchise 500, used 0 | **570** (500 + 70) | **630** |
| Bill B (`…_v2.pdf`) | bill 1,200, franchise 2,500, used 0 | **1,200** | **0** (1,300 of the franchise still open) |
| Test 2 / 9 | bill 1,000, franchise 300 | **370** (300 + 70) | **630** |
| Cap check | bill 20,000, franchise 300 | 300 + **700** (capped) = 1,000 | 19,000 |
| Franchise already reached (test 5) | bill 400, franchise 300, used 300 | 40 | 360 |

The rate, the cap and the franchise levels live in a **versioned config tied to a source and a year**, so the bot can say "as of 2026, according to BAG".

### 5.5 Knowledge base
- **Content:** public pages from BAG (Kostenbeteiligung, Franchise, Selbstbehalt, calendar-year rule), ch.ch, CSS public FAQ and the challenge-provided excerpts. DE and FR versions.
- **Chunk metadata:** `source_title, url, publisher, language, valid_year, topic`.
- **Retrieval:** multilingual embedding model (local) + BM25 hybrid. The knowledge base is tiny, so it fits in memory (FAISS or plain numpy). No vector DB server needed.
- **Licence check:** confirm each source's reuse terms. Keep the excerpts in the repo only if redistribution is allowed.

### 5.6 Model choices (to validate in the first hours)

| Role | Default | Why | Fallback |
|------|---------|-----|----------|
| LLM (route + compose) | **Apertus v1.5 70B** via CSCS gateway | Best quality and multilingual. Required by the challenge. | Apertus 8B (local vLLM) for routing or air-gapped mode |
| ASR | Whisper large-v3 / turbo (local), evaluate Swiss German fine-tunes from HF | Open weights, runs on-prem, handles dialect reasonably well | Smaller Whisper for CPU-only setups |
| Embeddings | A multilingual open embedding model (local) | DE/FR retrieval | BM25 only |
| TTS (stretch) | An open-weights TTS with DE/FR voices (local) | Read-aloud goal | Text-only |

Pick ASR by **measuring** on the 10 test files: transcribe them, fill in `data/*.txt` as ground truth, compare intent accuracy. Don't pick based on reputation.

### 5.7 Deployment and sovereignty

| Component | Runs where | Network at runtime |
|-----------|-----------|--------------------|
| Web UI + FastAPI | Docker container (on-prem / Swiss cloud) | none external |
| ASR, embeddings, TTS | Same host, local weights | none |
| Apertus | CSCS / Swiss gateway, or local vLLM for air-gapped mode | Swiss endpoint only |
| Knowledge base | Files in the image | none |

- Build time: download model weights and source pages. Runtime: no internet except the Apertus endpoint (and none at all in air-gapped mode).
- Logs: transcripts redacted by the PII guard. No audio is persisted. A session ends and its memory is gone.
- Configuration through the environment variables `LLM_NAME`, `LLM_BASE_URL` and `LLM_API_KEY` (template requirement).

### 5.8 Evaluation harness (answers "assess the quality of answers")
`python -m eval.run` →
1. Run ASR on all 10 audio files → WER against the filled-in transcripts.
2. Run the full pipeline → check `mode == expected` per case (ANSWER / CALCULATE / CLARIFY / GUIDE / HANDOVER).
3. Check numbers against the calculator's golden values, ≥1 citation, no recommendation phrases, correct answer language.
4. Print a scorecard table. Use it in the pitch deck and the technical report.

Add 10–20 extra synthetic paraphrases (including adversarial ones like "just tell me which franchise is cheapest!") to avoid tuning only to the official set.

### 5.9 Suggested repo layout (inside the template's `src/`)
```
src/
  app/            # FastAPI: /turn, /session, static UI
  ui/             # minimal web UI (mic button, transcript, answer card, cost bar)
  asr/            # ASR interface + whisper impl
  llm/            # Apertus client (OpenAI-compatible), prompts, JSON schemas
  dialogue/       # orchestrator, slots, mode router, response templates
  calc/           # cost calculator + config (rates, caps, year, source)
  rag/            # ingestion, chunking, retriever
  guard/          # PII guard, answer checker
  tts/            # optional
  kb/             # curated source markdown + metadata
  eval/           # harness, golden cases, paraphrases
```

---

## 6. Execution plan (hackathon timeline)

| Phase | Goal | Done when |
|-------|------|-----------|
| **1. Skeleton (first ~3 h)** | End-to-end path: audio → ASR → Apertus → text in the UI | One test file produces an answer on screen |
| **2. Correctness (next ~4 h)** | Calculator + golden tests, knowledge base ingested, citations rendered | Bill A/B and test 2 numbers are correct, with sources shown |
| **3. Behaviour (next ~4 h)** | Router modes, CLARIFY slots, GUIDE, PII guard, HANDOVER | Eval harness shows the correct mode for 10/10 cases |
| **4. Polish (next ~3 h)** | Cost bar, "simpler please", disclosure, French answers, optional TTS | Hero flow runs smoothly twice in a row |
| **5. Deliver (last ~3 h)** | Demo video, pitch deck, technical report, README run instructions | A fresh clone runs following the README |

Parallel tracks for the team: **(A)** voice + UI, **(B)** dialogue + Apertus prompts, **(C)** calculator + knowledge base + evaluation, **(D)** report, deck and video (from phase 3 on).

---

## 7. Risks and mitigations

| Risk | Mitigation |
|------|------------|
| ASR quality on Wallis / Innerschweiz dialects | Measure early. Add an "I understood: …, correct?" confirmation when confidence is low. Disclose dialect limitations (an explicit ethics requirement). |
| LLM hallucinates numbers or rules | Calculator-only numbers, the answer checker, answers grounded only in retrieved chunks. |
| Over-refusal on test 7 | GUIDE mode template with factors and a next step. The eval checks that it is *not* a blanket refusal. |
| Apertus gateway latency or outage at the demo | Cache demo responses for the video. Keep a local 8B fallback. Record the video early. |
| Source licence unclear | Link to the sources rather than redistributing them. Keep only short quotes in the repo. |
| Scope creep (TTS, myCSS, cantons) | Strictly after phase 4. They are stretch goals. |

## 8. Open questions for the team / organisers
1. Gateway access details for Apertus v1.5: 8B, 70B or both? Rate limits?
2. Exact location and licence of the "public CSS / BAG excerpts" the challenge says it provides.
3. Is the CHF 700 cap with reference year 2026 confirmed in the provided sources? (Test 5 requires a sourced statement.)
4. Do the judges run the repo on GPU hardware? This decides the local ASR model size.
5. What handover channel should we name (hotline, myCSS contact form, branch)? Use something generic unless CSS specifies one.
