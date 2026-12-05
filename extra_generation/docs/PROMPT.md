# The generation prompt

The prompt is not in the code: it is a set of Markdown sections in [prompts/](../prompts/), put together per
requested form by [prompts/manifest.yaml](../prompts/manifest.yaml) and rendered with Jinja2 (strict: a missing
variable fails, it is never left empty). To see exactly what Apertus gets for a request, without calling it:

```bash
cd extra_generation
uv run extra-generation prompt "Sie zahlen CHF 370, die CSS übernimmt CHF 630." --form donut --locale gsw-BE
```

## The sections

| File | What it says | Used for |
|---|---|---|
| [role.md](../prompts/role.md) | what the job is: re-show the answer, add no facts; the renderer throws away anything off-contract | every form |
| [rules.md](../prompts/rules.md) | the 9 hard rules: numbers only from the input, language and formal address, plain text, lengths, how amounts are written, `alt`, no sources, one object, no own conclusions | every form |
| [choose.md](../prompts/choose.md) | which form fits which shape of numbers; with `auto`: "no amounts → slides" | `auto`, `chart` |
| [forms/bar.md](../prompts/forms/bar.md) | the exact bar-chart object, field by field, and a reference example | `bar`, `chart`, `auto`, `slides` |
| [forms/line.md](../prompts/forms/line.md) | line chart: one point per data row, no extra points, the cap as a reference | `line`, `chart`, `auto`, `slides` |
| [forms/donut.md](../prompts/forms/donut.md) | donut: parts of one total, who pays | `donut`, `chart`, `auto`, `slides` |
| [forms/slides.md](../prompts/forms/slides.md) | the 6 layouts and their fixed fields, `say` in spoken style, no stat/chart slide without amounts | `slides`, `auto` |
| [output.md](../prompts/output.md) | the top-level object for the kind asked for; "one JSON object, nothing else" | every form |
| [user.md](../prompts/user.md) | the user message: QUESTION, ANSWER, DATA, **NUMBERS you may draw**, hint, what to make | every request |
| [repair.md](../prompts/repair.md) | the next message when the JSON was rejected: the errors (path: message) or the judge's issues (path: VERDICT: problem) and what each verdict asks for (UNSUPPORTED: rewrite from the answer or remove; the others: remove), "remove the whole slide/segment/category, not only the number", with `auto`: "or send slides" | a rejected attempt |

A specific form gets only its own section (a `donut` request never reads about bars), so the model has one
structure in front of it. `slides` also gets the three chart forms, for a `chart` slide.

## Why the JSON comes out well structured

1. **One structure per request.** The system prompt describes exactly the object that was asked for, with its
   limits (from [validate.py](../src/extra_generation/validate.py) `LIMITS`, so the prompt and the check never
   disagree).
2. **Real reference files.** `{{ example("bar") }}` inserts a file from [examples/](../examples/) (named in the
   manifest), without its `sources`. Those files pass the UI's validator (`pnpm check:examples`, `uv run pytest`),
   so the model never copies a broken shape. The slides reference depends on the input: a deck without amounts
   ([doctor-bill.slides](../examples/doctor-bill.slides.json)) when the caller sends no `data`, the cost-sharing
   deck with a stat and a chart slide when it does. With only the second, the model copied its bill (CHF 370) into
   decks that had no bill.
3. **The allowed numbers are listed.** `user.md` lists every number found in the answer, question, hint and data
   ("NUMBERS you may draw: 10, 300, 700"), or says there are none ("make no chart and no stat slide").
4. **JSON mode** at the gateway, temperature 0.2.
5. **We set what the model must not decide:** `version`, `locale` and `sources` are overwritten after parsing.
6. **Up to two repair rounds** with precise errors (`$.chart.series[1].values: needs one value per category (6)`)
   or the judge's reason, the rejected JSON in the conversation, and how to fix a number that is not allowed.
7. **What the prompt cannot enforce is checked after it**: a sentence copied from a reference example
   (`generator.copied_errors`), an amount written in a text that is not in the input (grounding), and every text
   against the answer by the guard's 70B judge
   ([guard/prompt.toml](../guard/prompt.toml), its own prompt, scored with `extra-generation guard-eval`: [GUARD.md](GUARD.md)).
   A copied bullet or point is removed in code when its list keeps an item (no repair round needed).

## Changing the prompt

1. Edit the `.md` file; keep each rule short and concrete (a bad example and its fix beat an adjective).
2. A new reference example: add it to `examples/`, check it (`cd web && pnpm check:examples`), name it in
   `manifest.yaml` under `examples`.
3. A new form or layout: the contract first ([schema](../schema/visual.schema.json), `web/src/validate.ts`,
   `src/extra_generation/validate.py`, the renderer), then its section in `prompts/forms/`, then the manifest.
4. Bump `version` in the manifest when the meaning changes. Every result's `trace.prompt_version` is that version
   plus a hash of the files used, so a change is visible in the traces even without a bump.
5. `uv run pytest` (renders every form, checks sections and examples), then try it live on the cases below.

## Live checks (December 2026, apertus-v1-5-70b as the writer, before the review)

| Request | Result |
|---|---|
| donut, bill CHF 1'000 / franchise 300, `gsw-BE` | valid at attempt 1 (15 s), written in de-CH, numbers from the text |
| bar, three franchises with calculator rows | valid at attempt 1 (21 s), stacked franchise + co-payment |
| line, `year_timeline` of 5 bills | valid at attempt 1 (15 s), one point per bill, cap reference at 1'000 |
| slides, cost sharing, no data | valid at attempt 2: attempt 1 had a title over 60 characters |
| auto, fr-CH, "franchise 300 or 2'500, premium higher or lower" | attempt 1 drew invented premiums (rejected by grounding), attempt 2 a `compare` deck |

In one deck a bullet summarised "so you pay at most CHF 700" (it is franchise + 700); rule 9 was added for that.

## Live checks with the review (December 2026, 8B writes, 70B judges)

| Request | Result |
|---|---|
| donut, bill CHF 1'000 / franchise 300 | PASS at attempt 1, 2.3 s (review 0.6 s) |
| slides, Tiers garant / payant, no data | before the copy check: the reference deck's "Gut zu wissen" tips copied in, and the judge passed them. Since: copy check in code + "tips the answer does not give are UNSUPPORTED" in the judge's prompt; PASS at attempt 1, 2.6 s |
| slides, franchise + 10 % up to CHF 700, children CHF 350 | one run: an invented franchise of CHF 1'000, flagged by the judge twice, PASS at attempt 3 (13 s), now also caught by grounding; two more runs: PASS at attempt 1, 2.6-2.8 s |

8B alone as the judge was too lenient (59 % on the test visuals, 12 of 21 bad ones shown), so the writer is the
small model and the judge the large one.
