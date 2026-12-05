# extra_generation: charts and slides that explain an answer

**Optional module of the Brain (answer-engine).** When a picture explains better than a sentence ("what do I pay
with franchise 300 vs 2'500?", "how far am I from my maximum this year?"), a caller sends the answer (and the
calculator's numbers) and gets back one educational visual: a chart or a short slide deck. **Apertus 8B writes the
JSON; the service checks it exactly like the UI does, every number must come from the input, and then a larger
Apertus model (70B, the guard) reads every text next to the answer.** The answer never depends on it:
without a visual, or with an invalid or rejected one, the answer stands alone.

```
answer-engine / orchestrator                     extra_generation (:8045)
  POST /v1/visual ───────────────▶ prompts/ (per form) ──▶ Apertus 8B, JSON mode ──▶ parse, set version/locale/sources
  {text, locale, form, data}                                    ▲                                 │
                                                                │ repair: errors or the           ▼
                                                                │ judge's issues (≤ 2 rounds)     validate (UI rules) + form
                                                                │                                 + numbers grounded + not copied
                                                                │                                 │
                                                                └──── guard (guard.py): rules, then the Apertus 70B judge
  ◀── {ok, visual, form, reason, errors, review, trace} ─────────────────────────────┘  PASS only; no review = no visual
        │
        ▼  web/ or mycss-widget: renderVisual(el, visual)  →  SVG chart or slide deck (tokens only)
```

| What | Where |
|---|---|
| **API**: input `VisualRequest`, output `VisualResult` (= what the UI draws) | [docs/API.md](docs/API.md) |
| **The prompt**: one Markdown file per section, a manifest per form | [prompts/](prompts/), [docs/PROMPT.md](docs/PROMPT.md) |
| The contract: one JSON Schema for a chart or a deck | [schema/visual.schema.json](schema/visual.schema.json) |
| Reference examples (also the prompt's examples) | [examples/](examples/) |
| **The guard**: a 70B judge, its prompt, its 32 test visuals and saved runs | [docs/GUARD.md](docs/GUARD.md), [guard/](guard/), `extra-generation guard-eval` |
| Service (Python, uv): generator, validator, grounding, HTTP, client | [src/extra_generation/](src/extra_generation/) |
| Renderer: validate, then draw (SVG charts, slide deck) | [web/src/](web/src/) |
| Playground: generate with Apertus, edit JSON, see the result or the errors | `web/`, `pnpm dev` → http://localhost:5185 |
| **Calculator visuals without a model**: reviewed texts, filled in code | [templates/cost_share.yaml](templates/cost_share.yaml), [templates.py](src/extra_generation/templates.py) |
| When the Brain asks for a visual | answer-engine `visuals.py` (code, no model call; README *Visuals*), scored by `answer-engine eval-visual` |
| Passing it through the orchestrator to `web/` | orchestrator `TurnResult.visual` (the offer) + `POST /v1/visual` (after the answer) |

## Quick start

```bash
cd extra_generation
uv sync
uv run extra-generation generate --form donut --locale gsw-BE \
  "Sie zahlen CHF 370: CHF 300 Franchise und CHF 70 Selbstbehalt. Die CSS übernimmt CHF 630 von CHF 1'000."
uv run extra-generation prompt "..." --form slides       # print the prompt, no Apertus call
uv run extra-generation validate examples/*.json         # the UI's check, in Python
uv run extra-generation serve                            # http://127.0.0.1:8045/docs
```

The Apertus key is the shared one (`LLM_API_KEY` in `apertus-client/.env`). `make up` / `make dev` start the service
(`visual`, :8045) and the playground (`visual_web`, :5185) with the rest. The guard runs inside the service (no
other service needed); without an Apertus key there is no visual. `EXTRA_GEN_REVIEW=off` skips the guard for local
development.

## Code map

| File | What it does |
|---|---|
| [models.py](src/extra_generation/models.py) | the contract: `VisualRequest`, `VisualResult`, `FORMS` |
| [generator.py](src/extra_generation/generator.py) | `VisualGenerator.generate()`: prompt → Apertus → parse → check → review → repair (≤ 2 rounds) |
| [guard.py](src/extra_generation/guard.py) | `VisualGuard`: rules, then the 70B judge (`guard/prompt.toml`); cached verdicts; a failure is `HANDOVER` (fail closed) |
| [guard_eval.py](src/extra_generation/guard_eval.py) | `extra-generation guard-eval`: scores the guard on `guard/cases.jsonl`, saves runs in `guard/runs/` |
| [prompts.py](src/extra_generation/prompts.py) | loads `prompts/manifest.yaml`, renders the sections for a form, inserts the examples |
| [validate.py](src/extra_generation/validate.py) | the UI's validator in Python (same paths and messages as `web/src/validate.ts`) |
| [grounding.py](src/extra_generation/grounding.py) | every drawn number, and every amount or rate written in a text, must be in the text, question, hint or data |
| [api.py](src/extra_generation/api.py) | FastAPI: `/v1/visual`, `/v1/visual/validate`, `/v1/forms`, `/v1/schema`, `/health` |
| [templates.py](src/extra_generation/templates.py) | calculator data (`donut` split, `bar` what-if) → a visual from `templates/cost_share.yaml`, same checks, no model; `EXTRA_GEN_TEMPLATES=off` |
| [client.py](src/extra_generation/client.py) | `VisualService`: the HTTP client for other modules; never raises |
| [settings.py](src/extra_generation/settings.py) | `EXTRA_GEN_*` environment variables |
| [\_\_main\_\_.py](src/extra_generation/__main__.py) | CLI: `serve`, `generate`, `prompt`, `validate` |

## The JSON

One object, `kind: "chart"` or `kind: "slides"`. Common fields:

| Field | |
|---|---|
| `version` | `1` |
| `locale` | a code from `config/locales.yaml` (`de-CH`, `fr-CH`, `gsw-BE`, ...); numbers are formatted for it |
| `title` | ≤ 60 characters |
| `alt` | what the visual shows, in words (screen readers; the voice can read it) |
| `sources` | up to 3 `{title, url}`, `https://` only (set by the service from the request, never by the LLM) |

**Chart** (`kind: "chart"`): `chart`, optional `subtitle` and `takeaway` (the one sentence to remember).

| `chart.type` | Fields | Good for |
|---|---|---|
| `bar` | `categories[]`, `series[{name, values[]}]` (one value per category), `stacked`, `highlight`, `references[]` | comparing franchises, years |
| `line` | same, no `stacked` | the year so far, against the CHF 700 cap (`references`) |
| `donut` | `segments[{label, value}]` (2–5), `center_label` | who pays which part of one bill |

`unit` is `CHF`, `%` or `none`. `highlight` names one category (the customer's own franchise). `references` draws a
dashed line at a value with a label (the maximum).

**Slides** (`kind: "slides"`): 1–6 `slides`, each with a `layout`, a `heading` and an optional `say` (what the voice
says on that slide, speech style, no symbols):

| `layout` | Fields |
|---|---|
| `title` | `subheading` |
| `bullets` | `bullets[]` (1–5) |
| `steps` | `steps[{title, text}]` (2–4), numbered |
| `stat` | `value` ("CHF 370"), `caption` |
| `compare` | `left` / `right`: `{title, points[]}` |
| `chart` | `chart` (any chart above), `caption` |

The limits (lengths, item counts) are in the schema. They keep an LLM's output short enough for a phone, and they
make a runaway answer invalid instead of ugly.

## Using the renderer

```ts
import { renderVisual } from "extra-generation-web";   // workspace package, or src/visual.ts

const r = renderVisual(container, json, { onSlide: (i, say) => say && speak(say) });
if (!r.ok) console.warn(r.errors);   // e.g. "$.chart.series[0].values: needs one value per category (6)"
```

- **Untrusted input.** The JSON comes from an LLM. It is validated before anything is drawn (unknown fields,
  wrong types, lengths, a value per category, `https://` links). Text is set with `textContent`, never as HTML.
- **Brand tokens only.** Colours, spacing and type come from `ui-design-token` (`pnpm build` runs web/'s token lint).
  Series colours are `.s0`–`.s3` (brand blue, cyan, purple, magenta).
- **Accessible.** Each chart has a hidden data table; the deck is a region with arrow keys (Home / End too),
  a clickable progress bar and a live "Folie 2 von 5"; every control is 44px and shows its focus ring.
- **Its own width, not the window's.** The narrow layout (steps and columns stacked, larger chart labels) is a
  container query on the figure, so the same visual fits a wide page and a 390px chat panel.
- **Motion.** One entrance when a visual appears (bars grow from the baseline, the line draws, slices settle, a
  slide comes from the side you move to); `animate: false` turns it off. Pointing at a category lights it and shows
  a tooltip with every series' value; on a donut the legend and the slices light together and the hole shows the
  amount. Buttons step on hover and press on click; swipe turns a slide on touch. Under reduced motion all rests.
- **Takeaway first.** A chart's `takeaway` is shown under the title, above the chart: the sentence to remember is
  read before the picture, never as a caption under it. Sources sit in one line at the foot.

## Run and check

```bash
cd extra_generation
uv run pytest -q && uv run ruff check src tests     # offline: a fake Apertus; validator ≡ schema on every example

cd web
pnpm install
pnpm dev                 # playground: http://localhost:5185 ("Mit Apertus erzeugen" needs the service on :8045)
                         #   ?example=cost-sharing.slides&slide=3&width=390&hover=2 (a slide, a preview width, a hovered category)
pnpm check:examples      # every examples/*.json passes the validator the UI uses
pnpm build               # token lint + typecheck + build
```

`make check` runs both (`extra-generation`, `extra-generation-web`). The schema, the TypeScript validator and the
Python validator say the same thing; the examples are checked against all three
(`uv run --no-project --with jsonschema python scripts/check_schema.py` for the schema alone).

## Open questions (next step)

Decided (2026-12-05): **when** = answer-engine's rules (a calculation that splits a bill, an explicit "zeig mir
das", or a proposal of the compose model), never on templates, CLARIFY or HANDOVER; **wiring** = the orchestrator
keeps the plan and the UI calls `POST /v1/visual` after the answer (parallel with speech). Calculator data never
reaches the model: [templates.py](src/extra_generation/templates.py) fills reviewed texts (2-17 ms). Still open:

1. **Labels** of the renderer ("Weiter", "Folie 2 von 5") are German for now ([labels.ts](web/src/labels.ts)); take
   them from `config/responses.yaml` per locale.
2. **The judge is a model**: on the 32 test visuals the 70B judge lets 1 of 21 bad ones through (a wrong "at most
   CHF 700" summary) and blocks none of the 11 good ones; live it passed "höchstens 10 % Selbstbehalt" (the cap is on
   the CHF 700, not the rate). In the answer-engine visual eval (2026-12-05, before templates) it also **rejected
   correct visuals**: omissions flagged UNSUPPORTED, correct amounts judged wrong (8 of 12 model-written donuts).
   Add each miss to [guard/cases.jsonl](guard/cases.jsonl) before changing [guard/prompt.toml](guard/prompt.toml).
