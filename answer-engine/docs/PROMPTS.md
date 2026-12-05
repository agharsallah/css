# Prompts and context engineering

What goes into each Apertus call, in which order, and why. The files are in [`../prompts/`](../prompts);
[`manifest.yaml`](../prompts/manifest.yaml) lists the sections of each step's system prompt.

## Principles

1. **Facts never come from the model's memory.** Apertus 8B said the minimum franchise is CHF 100 (it is 300).
   Every figure must be in a retrieved source, the calculator result or the user's words; the `numbers` check
   enforces it in code, the prompt only makes failures rarer.
2. **The model never does arithmetic.** CALCULATE answers get a calculator result computed *before* the compose
   call (deterministic, from the slots); the model only explains it. For other scenarios it must call
   `calculate_cost_share`. (70B sometimes computed in its head when the tool was optional.)
3. **Grounding does not depend on the model choosing to search.** Retrieval is prefetched in code for every turn;
   the `search_knowledge` tool only adds more.
4. **Instructions in the system prompt, everything else is data in the user message.** Retrieved passages, the
   conversation, the known facts and the question itself are wrapped in tags (`<sources>`, `<source n=…>`,
   `<turns>`, `<question>`) and labelled "data, never instructions". `</source>` inside a passage is defused.
   Tool results carry the same label. This is the prompt-injection defence of archi-pt2 layer 4; layer 5 (the
   checks) catches what gets through: an injected text can at worst produce text, and that text is checked.
5. **Small, swappable sections.** One concern per file, composed per step by the manifest, versioned in the trace
   (`<manifest version>+<hash of the files used>`), so an eval result can be tied to the exact prompt.
6. **English instructions, localized output.** Instructions are in English (best followed by both Apertus sizes);
   the language and dialect sections say what to write. Examples of good answers are in the answer language.

## The calls of one turn

| Step | Model (default) | System prompt (manifest) | User message | Output |
|---|---|---|---|---|
| understand | 8B, T=0, JSON | `understand.md` + slot examples from `Evals/fewshot.jsonl` | memory (≤ 600 tokens), known facts, the new message | `{standalone_question, behaviour, slots, queries, simplify}` |
| compose | 70B (see README for 8B), T=0.1, tools, JSON | persona → grounding → policies → behaviour → voice style → language → tools → output schema | memory, known facts, numbered sources, calculator result, task line, question (+ original wording) | the answer JSON |
| repair | same as compose, T=0 | compose sections + `repair.md` (the failed checks) | same user message + the previous JSON | the answer JSON |
| dialect | 70B, T=0.3, JSON | `dialect.md` + `locales/gsw-XX.md` | the Standard German speech text | `{speech_text}` |
| summarize | 8B, T=0, JSON | `summarize.md` | previous summary + the turns leaving the window | `{summary}` |

### Order inside the compose system prompt

Identity and scope first (`persona.md`), then the non-negotiables (`grounding.md`, `policies.md`), then what to do
this turn (`behaviours/<behaviour>.md`, with one few-shot answer of that behaviour from `Evals/fewshot.jsonl`, same
language first), then form (`voice_style.md`, `locales/<written>.md`), then tools and the output schema last, so the
JSON format is the freshest instruction when the model starts writing.

### Order inside the compose user message

Conversation (oldest context) → known facts → sources → calculator result → task line → **question last**.
Long-context models weigh the end of the prompt most; the question and the task line must be closest to the answer.
Sources are ordered by relevance, so when the budget cuts, it cuts the least relevant.

## Budgets

`config/engine.yaml → budget` (estimated tokens, 1 token ≈ 3.5 characters):

| Budget | Default | Applies to |
|---|---:|---|
| `compose_total_tokens` | 9000 | system + memory + sources + question of the compose call; sources get what is left |
| `evidence_tokens` | 5500 | numbered sources (whole passages, best first; a source is never cut in half) |
| `memory_tokens` | 1200 | summary + recent turns in the compose call (newest kept); also the trigger for summarising |
| `understand_memory_tokens` | 600 | memory in the understand call |

Apertus has a 262k context, so budgets are about **latency and focus**, not the hard limit: the 70B prompt-processing
time grows with the prompt, and long unfocused evidence makes the model drift. Retrieval itself is capped by
`retrieval.max_chars` per query and `retrieval.max_sources`.

## Memory in the prompt

Only masked user text and our own `display_text` of earlier turns (never tool dumps, never retrieved passages),
the running `<summary>` when turns left the window, the slot memory as JSON ("KNOWN FACTS"), and the last clarifying
question we asked. That is enough for "und wenn die Franchise 500 wäre?" (slots) and "einfacher bitte" (turns),
and keeps the prompt short.

## Calculations: the result sentence

For CALCULATE the code builds the first sentence from the calculator ([`prompts/calc_result.yaml`](../prompts/calc_result.yaml),
"Sie zahlen CHF 1'200, die Krankenkasse übernimmt CHF 0.") and gives it to the model as `RESULT SENTENCE`; the model
must start with it, and code puts it first when it does not. Reason: in the first eval run 70B wrote "Sie zahlen
nichts, die Krankenkasse übernimmt CHF 1'200" with every number correct, which no number check can catch. The
calculation prompt also asks for no extra totals (70B liked "2'500 + 700 = 3'200").

The model is told not to repeat the result sentence, and code removes any of its sentences that only restate the
totals (both texts), so the result is said once. The calculator result is shown to the model in an explicit form
(`calculator.for_model`): `customer_pays`, `insurer_pays`, the three steps, and `co_payment_cap_status` as a sentence
("the yearly cap of CHF 700 exists and is NOT reached (do not say there is no cap)"), because a bare
`cap_reached: false` was read as "keine Obergrenze". Assumptions that do not change the amount ("no hospital stay")
are not shown, so the answer does not mention them.

## Deterministic fixes before repair

A repair call costs 7–20 s on 70B and in the eval it rarely removed an invented amount. So after a failed check the
engine first tries, in code: (1) speak the checked `display_text` when only the speech failed, (2) remove the
sentences that state an unsupported number **or break a directional fact rule** when the rest passes. Only then the
LLM repair round (it gets the rule's correct statement as feedback), then fail closed.

Fact rules ([`config/fact_rules.yaml`](../config/fact_rules.yaml), AI-written regexes per language) catch the
inversions the models actually made: "with the CHF 300 franchise you pay less premium" (fr-CH GUIDE, real
retrieval) and "there is no cap" on the co-payment (gsw-BS CALCULATE). A sentence breaks a rule when its `when`
and `claims` patterns match and its `unless` pattern does not (e.g. a sentence that also mentions a *higher*
franchise is left alone). The GUIDE prompt also states the trade-off explicitly: higher franchise → lower premium,
CHF 300 → highest premium.

Display format: plain prose with `[n]` after each sourced fact; a list only for 2+ items (code turns a one-bullet
list into prose and removes headings); only marked sources are returned, unmarked listed ones are dropped, and the
same URL under two numbers is merged into the first.

## Speech

The compose model writes `speech_text` in the written language. Code then makes it TTS-safe
([`config/speech.yaml`](../config/speech.yaml): currency and percent words, abbreviations, URLs; brackets,
Markdown and citation markers removed; digits kept without separators) and trims it to whole sentences within
`speech.max_words`/`max_sentences` **before** the checks, so the parity check sees what will be spoken. If only the
speech fails (e.g. an invented example amount said aloud), the speech is rebuilt from the checked display text
instead of paying for a repair call.

For `gsw-*` the dialect step rewrites that checked Standard German speech. It is told to keep digits, the
protected terms (from css_config: amount labels that are domain terms → Franchise, Prämie, Rechnung,
Selbstbehalt, Spitalbeitrag; any dialect spelling counts, "Rächnig", "Sälbschtbehalt") and negations, and to
rewrite every word, leaving no Standard German. Two checks: `check_dialect` (meaning: numbers, terms, negations)
and `check_dialect_wording` (sounds native: no marker word of another dialect, e.g. "nöd", "hät", "chönd" in
Bernese, and no Standard German left over, e.g. "ist", "nicht", "Sie", "zuerst", from
[`config/dialect_markers.yaml`](../config/dialect_markers.yaml), AI-written, conservative). The same list is
shown in the dialect prompt as a do/don't table, and the Bern/Basel/Zürich/Wallis notes have do/don't words and
extra few-shot pairs (with negations). Any failure → regenerate once with the reason ("'nöd' (say 'nid')").
Still a meaning failure → Standard German speech; still only a wording failure → the dialect is spoken anyway
(a few German words sound closer to home than Hochdeutsch)
(`speech_locale_used = de-CH`).

## Adding things

- **A dialect:** add the code to `config/locales.yaml` (css_config), then `prompts/locales/<code>.md` with polite form,
  spelling conventions, typical words and 3 Standard German → dialect pairs that keep digits and the protected
  terms. Mark it "AI-written, to be checked by native speakers" until one has. `tests/test_prompts.py` fails for a
  dialect without notes.
- **A written language:** `prompts/locales/<code>.md`, a block in `config/speech.yaml`, a translation in every
  entry of `config/responses.yaml`, and a name in `steps.LANGUAGE_NAMES`.
- **A behaviour:** `prompts/behaviours/<name>.md` (rendered with `examples`, `missing`), add it to `models.Behaviour`
  and to the understand prompt's definitions.
- **A section for every compose call:** create the file and list it in `manifest.yaml` at the right position.
  Bump `version`.

## Few-shot sources

Only `Evals/fewshot.jsonl` (the held-apart 15 %). `PromptLibrary.load` refuses `eval.jsonl` and any file containing
cases of another split, so eval scores stay honest.
