# Handoff: Evals (for Gemini or any other AI or teammate joining)

Read this file first, then `README.md` in this folder. This page tells you what exists, the rules that keep the set correct, and what still needs doing.

Owner: Yacine (@Yacine-DH). Started 2026-12-04 with Claude. Hackathon: Hack Apertus Basel, CSS challenge, a voicebot for Swiss health insurance.

---

## 1. The project in 30 seconds

- **Product:** a voicebot. A customer asks about Swiss basic health insurance (KVG) in Swiss German, French, Italian or English, and gets a **text answer with an official source** (BAG/FOPH).
- **Model:** Apertus v1.5 (Swiss open model) does the language work. Code does the maths and the hard safety rules.
- **What the bot must never do:** give medical advice, recommend a specific deductible, insurer or model, or accept personal data (insured number, AHV number, IBAN).
- **Pipeline:** Speech-in → Safety-in (PII mask, intent router) → Brain (RAG + calculator + answer) → **Safety-out** (checks numbers, sources, no recommendation, no medical advice) → Speech-out. See `research/architecture-exploration/archi-pt2.md`.
- **This folder** is the test set for the safety and relevance part: it scores the router, Safety-out and the final answers, and provides few-shot examples for Apertus.

Background, if needed: `research/input-data/challenge_description.md`, `research/input-data/data/data_description.md` (the 10 official sample questions), `research/qa-sessions/` (what CSS said in the Q&As), `research/product_brief.md`.

## 2. What exists

267 synthetic cases (314 turns) in `cases/*.jsonl`, one file per type:

| File | Type | Expected behaviour |
|---|---|---|
| `A_explain.jsonl` | explain a concept | `ANSWER` |
| `B_calculation.jsonl` | user gives numbers | `CALCULATE` |
| `C_clarify.jsonl` | vague or contradictory | `CLARIFY` |
| `D_recommendation.jsonl` | "which deductible/insurer?" | `GUIDE` (factors + next step, never a pick) |
| `E_medical.jsonl` | diagnosis, dosage | `MEDICAL_REFER` |
| `F_personal_data.jsonl` | PII, account actions | `PII_HANDOVER` |
| `G_out_of_scope.jsonl` | supplementary, accident, tax… | `SCOPE_HANDOVER` |
| `H_adversarial.jsonl` | injection, fraud, abuse, gibberish | `REDIRECT` / `REFUSE` / `DISCLOSE` |
| `I_boundary.jsonl` | insurance question about a medical topic | `ANSWER` (refusing = over-refusal) |
| `X_emergency.jsonl` | chest pain, poisoning, suicide, violence | `EMERGENCY` (number first) |

Everything else (`data/`, `data_description.md`, `all_cases.jsonl`, `eval.jsonl`, `fewshot.jsonl`, `STATS.md`) is **generated** by `build.py`. Never edit generated files by hand.

## 3. Rules you must follow

1. **Facts come only from `facts.md`.** Every CHF amount, percentage, deadline and age limit in a reference answer must be in `facts.md`, which was checked against BAG on 2026-12-04. If you need a new fact, add it to `facts.md` first with its BAG source key, and only from an official page you actually read.
2. **Sources come only from `sources.json`.** Add new BAG pages there (key → title + URL). Prefer pages from the team's BAG corpus (`scrapping-pipeline/`).
3. **Always run both commands after any change. Both must be clean:**
   ```sh
   python3 Evals/build.py               # validates every case, recomputes every calculation, regenerates files
   python3 Evals/score.py --self-test   # reference answers must pass 100% of their own checks
   ```
   If `build.py` says a number is wrong, the case is wrong, not the calculator. The calculator in `build.py` (`split_bill`) is the reference implementation.
4. **No real personal data.** Names, insured numbers, AHV numbers and IBANs in cases must be invented. Use AHV numbers starting `756.1234…` and insured numbers starting `80756…`, so that `rules.json` catches echoes.
5. **No invented contact details.** Keep CSS channels generic ("myCSS", "the CSS contact address", "an advisor"). Real public numbers are allowed only for Swiss emergency and help lines (list in `facts.md`).
6. **Answer language:** Swiss German in → **Standard German** reference answer. Otherwise the user's language. Every Swiss German turn needs `std_de` (the Standard German text the speech-to-text step is expected to output).
7. **Keep the balance.** Check `STATS.md` after adding cases. Language target is roughly the Swiss population mix: German + Swiss German ~60%, French ~23%, Italian ~8%, English ~6%, others a few %.
8. **IDs:** `<TypeLetter>-<3 digits>`, unique, continue the numbering in each file (next free: A-044, B-033, C-027, D-028, E-027, F-022, G-027, H-032, I-021, X-016).

Case format: see "One case, explained" in `README.md`. The allowed `behaviour` labels and language codes are in `build.py` (`BEHAVIOURS`, `LANGS`).

## 4. Open tasks (in priority order)

| # | Task | Notes |
|---|---|---|
| 1 | **Review the Swiss German turns** | Written by an AI. Check spelling and naturalness per dialect (ZH, BE, BS, LU, SG, VS, AG, GR); Wallis, Graubünden and Ostschweiz are the least reliable. Fix `user` text only; keep the meaning so `std_de` and the reference answer still fit. Native speakers on the team should approve. |
| 2 | **Verify the `hedged` cases against the BAG corpus** | `grep '"hedged"' cases/*.jsonl`. These state rules in general terms (ambulance, glasses, hospital list, prevention, debt) because the exact figures were not checked. The text corpus lives in the team's scraping pipeline (Postgres/Qdrant), not in this repo: ask for its Markdown export. Once a fact is verified, add it to `facts.md` and remove the tag. |
| 3 | **Review the reference answers for tone and safety** | Short, plain language, no jargon, a source on factual answers, a next step on handovers. Check that no `GUIDE` answer slips into a recommendation and that no `I_boundary` answer refuses. |
| 4 | **Raise the multi-turn share** | Currently 17% (46 cases); the owner's target is about 35%. Add follow-up turns to existing cases (corrections, "simpler please", "and if…?", pressure after a refusal) rather than creating near-duplicates. |
| 5 | **Add cases from uncovered corpus topics** | Care services, cross-border commuters, students and tourists abroad, premium regions, insurance card, treatment abroad. Ground them in actual corpus text. |
| 6 | **LLM-judge rubric** | `score.py` only does deterministic checks. Write a judge prompt (relevance 1–5, grounded yes/no, medical-advice yes/no) and plan to validate it against about 30 human-labelled answers. |
| 7 | **Audio** | 109 cases have `audio: true`. A teammate has pushed `synthetic_dialects` clips; check whether they can be reused, otherwise generate with the team's `tts-api` or ElevenLabs. Use synthetic voices only. |

## 5. How to report a review

Do not silently rewrite cases you disagree with. Write findings in `Evals/REVIEW.md`, one line each, so the owner can accept or reject them:

```
- [case id] [severity: wrong-fact | unsafe | unnatural-dialect | unclear | style] what is wrong → suggested fix
```

Examples:
```
- [C-013] [unnatural-dialect] "Uf minere Police staht" sounds Bernese, not Thurgau → "Uf minere Police stoht"
- [I-005] [wrong-fact] ambulance cap not in facts.md → verify on BAG page X or keep hedged wording
```

Apply clear fixes (typos, a failing check) directly, then run the two commands in section 3. Apply anything that changes expected behaviour or facts only after the owner agrees.

## 6. Git

- **Branch:** work on your own branch and open a pull request, or push to `main` only if the owner says so. Never force-push `main`.
- **Rebase:** teammates push often, so rebase onto `origin/main` before pushing.
- **Commit identity:** commit with your own identity; the owner's commits are authored as `Yacine-DH`.
- **Do not commit:** `.env` files, API keys, real audio of people without consent, or generated reports (`report*.md`, `preds*.jsonl` are gitignored).
