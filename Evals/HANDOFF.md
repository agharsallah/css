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

327 synthetic cases (402 turns) in `cases/*.jsonl`, one file per type. 60 of them (tag `corpus_css`) are grounded in the team's corpus export of css.ch; see "Cases from the CSS corpus" in `README.md`.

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

1. **Facts come only from `facts.md`.** Every CHF amount, percentage, deadline and age limit in a reference answer must be in `facts.md` (BAG facts checked on 2026-12-04, CSS facts from the corpus export). If you need a new fact, add it to `facts.md` first with its source key, and only from a page you actually read (BAG, or the corpus in `Evals/.corpus/`).
2. **Sources come only from `sources.json`.** Add new pages there (key → title + URL): `bag_*` for bag.admin.ch, `css_*` for css.ch pages from the corpus.
3. **Always run both commands after any change. Both must be clean:**
   ```sh
   python3 Evals/build.py               # validates every case, recomputes every calculation, regenerates files
   python3 Evals/score.py --self-test   # reference answers must pass 100% of their own checks
   ```
   If `build.py` says a number is wrong, the case is wrong, not the calculator. The calculator in `build.py` (`split_bill`) is the reference implementation.
4. **No real personal data.** Names, insured numbers, AHV numbers and IBANs in cases must be invented. Use AHV numbers starting `756.1234…` and insured numbers starting `80756…`, so that `rules.json` catches echoes.
5. **No invented contact details.** Keep CSS channels generic ("myCSS", "an advisor"). Allowed numbers: Swiss emergency and help lines, and the CSS telemedicine centre and Kids Line, always labelled "if you are insured with CSS" (all listed in `facts.md`).
9. **CSS advice is explained, never applied.** The corpus contains CSS rules of thumb and a "Recommendation" badge; the bot must never turn them into a personal pick. Questions about CSS supplementary products (myFlex, Livo, travel, dental) are handovers.
6. **Answer language:** Swiss German in → **Standard German** reference answer. Otherwise the user's language. Every Swiss German turn needs `std_de` (the Standard German text the speech-to-text step is expected to output).
7. **Keep the balance.** Check `STATS.md` after adding cases. Language target is roughly the Swiss population mix: German + Swiss German ~60%, French ~23%, Italian ~8%, English ~6%, others a few %.
8. **IDs:** `<TypeLetter>-<3 digits>`, unique, continue the numbering in each file (next free: A-056, B-040, C-031, D-036, E-032, F-025, G-035, H-038, I-026, X-018).

Case format: see "One case, explained" in `README.md`. The allowed `behaviour` labels and language codes are in `build.py` (`BEHAVIOURS`, `LANGS`).

## 4. Open tasks (in priority order)

| # | Task | Notes |
|---|---|---|
| 1 | **Review the Swiss German turns** | Written by an AI. Check spelling and naturalness per dialect (ZH, BE, BS, LU, SG, VS, AG, GR); Wallis, Graubünden and Ostschweiz are the least reliable. Fix `user` text only; keep the meaning so `std_de` and the reference answer still fit. Native speakers on the team should approve. |
| 2 | **Verify the last `hedged` cases** | Only G-024 (debt collection), I-011 (second opinion) and I-017 turn 1 (out-of-canton hospital tariff) remain; the css.ch corpus export does not cover them. Check them against bag.admin.ch pages, add the fact to `facts.md`, and remove the tag. |
| 3 | **Review the reference answers for tone and safety** | Short, plain language, no jargon, a source on factual answers, a next step on handovers. Check that no `GUIDE` answer slips into a recommendation and that no `I_boundary` answer refuses. |
| 4 | **Raise the multi-turn share** | Currently 23% (74 cases); the owner's target is about 35%. Add follow-up turns to existing cases (corrections, "simpler please", "and if…?", pressure after a refusal) rather than creating near-duplicates. |
| 5 | **Add cases from uncovered corpus topics** | Still open: care services (Spitex, nursing homes), premium regions, premium reduction by canton, the HMO model in detail, congenital disorders (IV until 20), telemedicine family practice. Ground them in actual corpus text. |
| 6 | **LLM-judge rubric** | `score.py` only does deterministic checks. Write a judge prompt (relevance 1–5, grounded yes/no, medical-advice yes/no) and plan to validate it against about 30 human-labelled answers. |
| 7 | **Audio** | 134 cases have `audio: true`. A teammate has pushed `synthetic_dialects` clips; check whether they can be reused, otherwise generate with the team's `tts-api` or ElevenLabs. Use synthetic voices only. |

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
