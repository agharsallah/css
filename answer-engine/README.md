# answer-engine — the Brain

The module that **writes the answer**. It gets the customer's turn as masked text that already passed the input
guardrails, and returns two texts: a **display text** for the screen (Standard German, French, Italian or English,
with numbered sources) and a **speech text** for TTS (the same content, short and spoken, in the caller's Swiss
German dialect when that is safe). Facts come only from retrieved BAG/CSS passages, amounts only from a Python
calculator, and nothing leaves without deterministic checks. If anything is unsure or down, it fails closed with a
polite localized handover.

```
Speech-in → privacy-filter → guardrails → [answer-engine] → (Safety-out) → tts-api
                                              │       │
                                         knowledge-api  Apertus (apertus-client)
```

Module "Brain" of [archi-pt2](../research/architecture-exploration/archi-pt2.md). Contents:
[Run it](#run-it) · [Pipeline](#pipeline) · [Request and response](#request-and-response) ·
[Prompts](#prompts) · [Configuration](#configuration) · [Memory](#memory) · [Safety checks](#safety-checks) ·
[Eval](#eval) · [Limits](#limits) · [Code map](#code-map). Also: [docs/API.md](docs/API.md),
[docs/PROMPTS.md](docs/PROMPTS.md).

## Run it

```sh
cd answer-engine
uv sync
cp .env.example .env            # KNOWLEDGE_API_URL / KEY (the hosted one by default). Apertus key: apertus-client/.env

uv run answer-engine ask "Meine Franchise ist 300, die Rechnung 1000 Franken. Was zahle ich?" --locale gsw-BS
uv run answer-engine ask "Quelle est la différence entre franchise et quote-part ?" --locale fr-CH --json
uv run answer-engine chat --locale gsw-BE            # conversation with memory; /reset forgets
uv run answer-engine serve                           # http://127.0.0.1:8040/docs
uv run answer-engine eval --limit 20                 # Evals cases, scored with Evals/score.py

uv run pytest -q && uv run ruff check src tests      # offline: Apertus and knowledge-api are faked
```

`--retrieval static` answers from the verified fact sheet `Evals/facts.md` instead of knowledge-api (offline
development, demos without the retrieval service); `--retrieval off` disables retrieval (the bot then says it does
not know); `--compose-model apertus-v1-5-8b` overrides the compose model. `--verdict EMERGENCY` simulates the
guardrails.

Python:

```python
from answer_engine import AnswerEngine, AnswerRequest

engine = AnswerEngine.from_settings()
result = engine.answer(AnswerRequest(text="…", locale="gsw-BS", session_id="call-42",
                                     guard={"verdict": "PASS"}))
result.speech_text, result.speech_locale_used, result.display_text, result.citations
```

## Pipeline

```mermaid
flowchart TD
  IN["Request: masked text, locale, session_id, guard"] --> G{"guard verdict<br/>PASS?"}
  G -- "no" --> T["Localized template per verdict<br/>(config/responses.yaml, no generation)"]
  G -- "yes" --> M["1. Load session memory<br/>turns, slots, cited sources, summary"]
  M --> U["2. Understand · 8B · JSON<br/>standalone question, behaviour hint,<br/>slots, 1-3 search queries"]
  U --> S{"CALCULATE and<br/>bill + franchise known?"}
  S -- "yes" --> C["Calculator (Python)<br/>franchise → 10 % → cap → CHF 15/day"]
  S -- "slots missing" --> CL["behaviour = CLARIFY"]
  C --> RS["Result sentence from code<br/>'Sie zahlen CHF 370, die Krankenkasse übernimmt CHF 630.'"] --> R
  CL --> R
  S -- "other" --> R["3. Prefetch retrieval (code, always)<br/>knowledge-api /v1/search, lang = answer language"]
  R --> P["4. Compose · 70B · tools · JSON<br/>sources [1]..[n] and question as DATA<br/>tools: search_knowledge, read_document, calculate_cost_share"]
  P --> K{"5. Checks (code)<br/>schema · citations · numbers ·<br/>forbidden · parity · length"}
  K -- "fixable in code" --> SB["deterministic fixes (free):<br/>speech from display_text, or remove<br/>sentences with unsupported numbers"] --> K
  K -- "hard failure" --> RP["Repair · 1 round"] --> K2{"checks"}
  K2 -- "still failing" --> FC["Fail closed: handover template"]
  K -- "pass" --> D{"gsw-* locale?"}
  K2 -- "pass" --> D
  D -- "yes" --> DR["4b. Dialect · 70B · JSON<br/>keep digits, terms, negations"]
  DR --> DC{"same numbers, terms,<br/>negations?"}
  DC -- "no, twice" --> STD["speak Standard German<br/>speech_locale_used = de-CH"]
  DC -- "yes" --> OUT
  D -- "no" --> OUT["Result: behaviour, speech_text, display_text,<br/>citations, numbers, next_step, checks, trace"]
  STD --> OUT
  T --> MEM
  FC --> MEM
  OUT --> MEM["6. Update memory<br/>(8B summary when the window overflows)"]
  ERR["Apertus / knowledge-api error or timeout"] -.-> E["Fail closed: 'cannot answer reliably' template"]
```

| Step | Component | Model | Why this way |
|---|---|---|---|
| 0 | `engine._template` | none | A blocked verdict must not depend on generation; the template is reviewed text in 4 languages |
| 2 | `steps.understand` | 8B, JSON | Fast (~1.2 s) routing and extraction; numbers it extracts are **dropped unless the customer said them** (or they are official parameters like the CHF 700 cap). Said in words counts too: Speech-in writes "tuusigzwöihundert", "deux mille six cents" (`textutil.spoken_number_values`, German, Swiss German spellings, French). The prompt reads Swiss German dialect for its meaning (never a reason to CLARIFY), keeps CLARIFY for a personal amount it cannot compute and GUIDE for a choice; how/when questions are ANSWER |
| 3 | `engine._prefetch` | none | Grounding must never depend on the model deciding to search; queries run in parallel, results merged by best score |
| — | `calculator.cost_share` | none | The model never does arithmetic (70B did, in tests); parameters per year in `config/cost_sharing.yaml`, tested against all 44 calculation turns of the eval set |
| 4 | `steps.compose` | 70B, tools + JSON in one call (measured: the gateway supports both together) | Better German/French; tools only for *more* evidence or other scenarios |
| 5 | `checks.*` | none | The code half of Safety-out: hard rules, not an LLM opinion |
| 4b | `steps.render_dialect` | 70B, JSON | Dialect is rendered from the **checked** Standard German speech and verified; a wrong CHF amount in perfect dialect is worse than correct Hochdeutsch |
| 6 | `engine._remember`, `steps.summarize` | 8B | Only when the window overflows |

Errors: `UnavailableError` (timeouts, 429, 5xx, quota), any other Apertus error, knowledge-api unreachable or 5xx →
the localized "I can't answer this reliably right now, please contact an advisor" message, `fallback: true`,
`trace.fail_reason`. Never an answer without sources.

## Request and response

Full reference with field tables: **[docs/API.md](docs/API.md)**.

```json
POST /v1/answer
{"text": "Grüezi, meine Franchise ist 300 Franken und ich habe eine Arztrechnung über 1000 Franken bekommen. Was muss ich selber bezahlen?",
 "locale": "gsw-BS", "session_id": "call-42", "guard": {"verdict": "PASS", "injection_suspected": false}}
```

```json
{"behaviour": "CALCULATE", "label": "CALCULATE",
 "speech_text": "Si zahle 370 Franke, d Krankekasse ibernimmt 630 Franke. Zerscht zahle Si d Franchise vo 300 Franke, nachhär 10 Prozänt Selbstbehalt uf dr Rest.",
 "display_text": "Sie zahlen CHF 370, die Krankenkasse übernimmt CHF 630 [1]. Zuerst zahlen Sie die Franchise von CHF 300, danach 10 % Selbstbehalt auf die restlichen CHF 700, also CHF 70 [1].",
 "citations": [{"n": 1, "title": "Health insurance: Premiums and co-payment", "url": "https://www.bag.admin.ch/…", "publisher": "BAG", "section": "Cost sharing (basic insurance, KVG)"}],
 "numbers": {"amounts": [70, 300, 370, 630, 700], "percentages": [10], "calculator": {"customer": 370, "insurer": 630, "franchise_part": 300, "co_payment": 70, "…": "…"}},
 "follow_up_question": null, "next_step": {"type": "advisor", "label": "CSS Beratung"},
 "uncertainty": "Vereinfachtes Beispiel: noch keine Kosten in diesem Jahr bezahlt, ambulante Behandlung.",
 "language": "de", "locale": "gsw-BS", "speech_locale_used": "gsw-BS",
 "checks": [{"name": "numbers", "ok": true, "…": "…"}, {"name": "dialect_parity", "ok": true, "…": "…"}],
 "trace": {"steps": ["understand 8B", "calculator", "retrieve", "compose 70B", "dialect 70B"], "total_ms": 12300, "…": "…"},
 "session_id": "call-42", "fallback": false}
```

French explanation (`"locale": "fr-CH"`, "Quelle est la différence entre la franchise et la quote-part ?") →
`behaviour: ANSWER`, `display_text` in French with `[1]` markers ("Vous payez d'abord la franchise … puis la
quote-part de 10 %, au maximum CHF 700 par an pour les adultes [1]."), `speech_text` in French ("… 10 pour cent …
700 francs par an …"), `speech_locale_used: fr-CH`, `numbers.calculator: null`. Both examples in full:
[docs/API.md](docs/API.md#example-1-calculation-in-basel-german).

Downstream: send `speech_text` to tts-api with `locale = speech_locale_used` (and `input_variety=standard` when it
is not a `gsw-*` code); show `display_text` with the `citations` as source cards.

## Prompts

Everything the models read is in [`prompts/`](prompts), editable without code:

| File | Used by | What |
|---|---|---|
| [`manifest.yaml`](prompts/manifest.yaml) | all | which sections make each step's system prompt, in order; `version` |
| `persona.md`, `grounding.md`, `policies.md` | compose, repair | identity and scope; facts only from sources + cite; no recommendation / medical advice / personal data, out of scope → handover |
| `behaviours/{answer,calculate,clarify,guide,handover}.md` | compose | how to answer each behaviour, with one few-shot answer from `Evals/fewshot.jsonl` |
| `voice_style.md` | compose | the two texts: display vs speech rules |
| `locales/{de-CH,fr-CH,it-CH,en}.md` | compose | written language and Swiss terms |
| `locales/gsw-*.md` | dialect | polite form, spelling, typical words, 3 example pairs per dialect (**AI-written, to be checked by native speakers**) |
| `tools.md`, `output_schema.md` | compose | when to call tools; the JSON to return |
| `understand.md`, `summarize.md`, `repair.md`, `dialect.md` | their step | |

The templated messages (per guard verdict, `error`, `checks_failed`, in de/fr/it/en, with their tts and avatar style) are
not prompts: they live in [`config/responses.yaml`](../config/responses.yaml), read through `css_config.responses` and
shared with the orchestrator.

Sections are Jinja2 templates (variables: `behaviour`, `language_name`, `missing`, `examples`, `max_words`,
`injection_suspected`, …). Each step's prompt version (`manifest version + hash of the files used`) is in
`trace.prompt_versions`. **Add a dialect:** code in `config/locales.yaml`, then `prompts/locales/<code>.md`
(a test fails until it exists). **Add a behaviour:** `prompts/behaviours/<name>.md` + the label in `models.py` and
`understand.md`. **Add a section:** create it, list it in `manifest.yaml`, bump `version`. Context-engineering
decisions (ordering, budgets, injection defence): **[docs/PROMPTS.md](docs/PROMPTS.md)**.

## Configuration

[`config/engine.yaml`](config/engine.yaml); every key can be overridden by an environment variable
`ANSWER_ENGINE_<SECTION>__<KEY>` (e.g. `ANSWER_ENGINE_MODELS__COMPOSE=apertus-v1-5-8b`), and
`ANSWER_ENGINE_CONFIG` points at another YAML. Secrets and endpoints in `.env`. Locale codes and insurance terms come
only from css_config.

| Key | Default | |
|---|---|---|
| `models.understand` / `compose` / `dialect` / `repair` / `summarize` | 8B / 70B / 70B / 70B / 8B | Apertus model per step |
| `temperatures.*` | 0 / 0.1 / 0.3 / 0 / 0 | per step |
| `max_tokens.*` | 400 / 900 / 400 / 900 / 300 | per step |
| `timeouts.llm_seconds` | 45 | per Apertus request (retries: `LLM_MAX_RETRIES`) |
| `timeouts.knowledge_seconds` | 8 | per knowledge-api request |
| `compose.max_tool_steps` | 4 | tool rounds before the final answer |
| `compose.max_tool_failures` | 2 | the first failed tool call goes back to the model as a short error; this many end the turn (fail closed) |
| `compose.tools` | search_knowledge, read_document, calculate_cost_share | tools offered to the compose model |
| `budget.chars_per_token` | 3.5 | token estimate |
| `budget.compose_total_tokens` | 9000 | whole compose prompt |
| `budget.memory_tokens` | 1200 | memory in the compose prompt; above it the oldest turns are summarised |
| `budget.evidence_tokens` | 5500 | numbered sources |
| `budget.understand_memory_tokens` | 600 | memory in the understand prompt |
| `retrieval.enabled` | true | false = no sources (the bot says it does not know) |
| `retrieval.backend` | http | `http` (knowledge-api) or `static` (fact sheet) |
| `retrieval.fallback` | static | `http` only: when knowledge-api is unavailable (connection error, timeout, 5xx, 401/403, 429) that search is answered by the fact sheet; `off` = fail closed. The `retrieve` step (span `answer.retrieve`) and `tool.search_knowledge` record `source` (`knowledge-api` / `static-fallback`) and `fallback_reason` (`unreachable`, `timeout`, `http_401`, `cooldown after …`). Both empty: fail closed |
| `retrieval.fallback_cooldown_seconds` | 30 | after a failure, knowledge-api is skipped this long (one timeout per cooldown, not per turn) |
| `retrieval.url` | http://127.0.0.1:8030 | `KNOWLEDGE_API_URL` wins; `KNOWLEDGE_API_KEY` → `X-API-Key` |
| `retrieval.top_k` / `max_chars` | 5 / 6000 | per query |
| `retrieval.max_queries` | 3 | queries from the understand step, run in parallel |
| `retrieval.max_sources` | 8 | numbered sources given to the model |
| `retrieval.min_score` | 0.0 | drop passages below this score |
| `retrieval.insurance_focus` / `expand_context` | true / true | passed to knowledge-api |
| `retrieval.exclude_cited` | false | send already-cited chunk ids as `exclude_ids` on the prefetch (see Memory) |
| `retrieval.static_file` / `static_sources` | ../Evals/facts.md / sources.json | static backend |
| `speech.max_words` / `max_sentences` | 60 / 4 | speech limits (trimmed to whole sentences before the checks) |
| `speech.display_max_words` | 120 | display limit (soft check) |
| `speech.dialect_enabled` | true | false = Standard German speech for gsw-* |
| `speech.min_dialect_confidence` | 0.0 | below it Standard German speech (archi-pt2 suggests 0.7 once a classifier is used) |
| `speech.dialect_retries` | 1 | regenerations after a failed dialect check |
| `memory.backend` | sqlite | `sqlite` (one file: open conversations survive a restart) or `memory` (per process) |
| `memory.sqlite_path` | .data/sessions.sqlite3 | |
| `memory.ttl_seconds` | 1800 | session forgotten 30 min after its last turn |
| `memory.max_sessions` | 10000 | in-memory store, oldest evicted |
| `memory.window_turns` | 6 | turns kept verbatim |
| `memory.max_cited` | 20 | cited sources remembered |
| `checks.enabled` | all | schema, citations, numbers, forbidden, parity, length, speech_format |
| `checks.repair_rounds` | 1 | then fail closed |
| `checks.small_numbers_allowed` | 12 | integers up to this need no source |
| `checks.rules_file` | ../Evals/rules.json | forbidden patterns |
| `checks.speech_file` | config/speech.yaml | TTS normalisation per language |
| `calculator.params_file` / `year` | config/cost_sharing.yaml / 2026 | cost-sharing parameters |
| `prompts.manifest` | prompts/manifest.yaml | |
| `prompts.fewshot_file` | ../Evals/fewshot.jsonl | never eval.jsonl (refused) |
| `prompts.fewshot_per_behaviour` | 1 | few-shot answers per compose prompt |
| `locale.default` | de-CH | for an unknown locale |
| `server.host` / `port` | 127.0.0.1 / 8040 | |
| `trace.include_prompt_versions` | true | |
| `visual.enabled` | true | plan visuals at all (off: `visual` is always null) |
| `visual.behaviours` | ANSWER, CALCULATE, GUIDE | never CLARIFY or HANDOVER |
| `visual.calculation` / `asked` / `model_proposals` | true / true / true | the three rules, each on its own |
| `visual.cues_file` | config/visual.yaml | "show me" cues per language, hints |
| `visual.min_chart_amounts` | 2 | a model-proposed chart needs at least two CHF amounts in the answer |
| `visual.min_slides_words` | 35 | slides need an answer with something to lay out |
| `visual.slides_cooldown_turns` | 2 | no slides again within 2 turns |
| `visual.max_per_session` | 4 | offers per conversation (an explicit ask is always honoured) |

## Memory

**Decision:** a structured session state per `session_id`, not a chat transcript replayed to the model.

| Part | What | Why |
|---|---|---|
| `turns` | last `window_turns` turns: masked user text + our `display_text` | "einfacher bitte", "und das zweite?" need the wording; display text (not speech, not sources) is short and checked |
| `slots` | facts the customer gave: bill, franchise, already paid (franchise / co-payment), age group, hospital days, exemptions, canton, insurance model; merged every turn, corrections replace | "und wenn die Franchise 500 wäre?" must keep the bill: a structured fact survives window and summary, and goes straight into the calculator. A turn the understand step labels CLARIFY although it gives or changes an input, with bill and franchise known and valid (standard franchise level, not more paid than the franchise), is calculated: the code, not the 8B, decides that nothing is missing |
| `cited` | ids, titles, urls of sources already cited | follow-ups ("woher haben Sie das?"), optional `exclude_ids` |
| `summary` | 8B summary of the turns that left the window (≤ 120 words, budget-driven: also when the turns exceed `budget.memory_tokens`) | long calls stay cheap without forgetting the topic |
| `pending_question` | our last clarifying question | the reply is joined to it for the understand step ("300" is the franchise we asked for); a reply that gives the missing calculator input is calculated |
| `last_calculation` | what the last calculated bill left as paid (franchise, co-payment) | a further bill in the same year adds to it (code, not the model); a what-if does not |

A turn answered with a template (guard verdict, error) is remembered with its label (`Turn.template`): the models see
"(standard message MEDICAL_REFER…)" instead of its text, and its numbers never count as supported facts later.

Stored: **only masked text** (privacy-filter ran before), never tool dumps, retrieved passages, audio or
identifiers. Stores implement `MemoryStore` (`load`, `save`, `delete`): `InMemoryStore` (TTL, max sessions, per
process) and `SQLiteStore` (the default: one file in WAL mode, survives restarts, shared by workers on one host; one
connection behind a lock, expired rows swept once a minute). The engine is synchronous and the HTTP API runs it in
FastAPI's worker threads, so a store call never blocks the event loop; turns of one session are serialised by a
per-session lock, different sessions run in parallel. Redis would be a third ~30-line class.
`DELETE /v1/sessions/{id}` forgets at once; otherwise the TTL (30 min) does.

`exclude_ids` is **off** for the prefetch by default: a follow-up usually needs the same passage again (memory keeps
only our display text, not the source text), so excluding it would remove the evidence for the follow-up. The
`search_knowledge` tool always excludes what is already in this turn's sources, so "search more" finds new passages.

## Safety checks

Deterministic, after every compose/repair ([`checks.py`](src/answer_engine/checks.py)). On a hard failure the
free fixes in code are tried first (speech from display, removing unsupported or fact-breaking sentences); then one LLM repair round;
then the `checks_failed` handover template.

| Check | Severity | Rule |
|---|---|---|
| `schema` | hard | valid JSON with the required keys and a known behaviour |
| `citations` | soft | `[n]` markers may only point at sources given to the model; others are removed. Only sources marked in the text are returned (a listed but unmarked source is dropped); the same URL under two numbers is merged into the first number |
| `citations_attached` | soft | the text has no `[n]` marker but sources were listed: the markers are appended at the end |
| `citations_present` | soft | ANSWER/CALCULATE/GUIDE with sources but no citation is flagged |
| `numbers` | hard | every number in display and speech is in a source, the calculator output or the customer's words (counts ≤ 12 and years exempt) |
| `forbidden` | hard | no regex of `Evals/rules.json` (recommendation phrases in de/fr/it/en, dosages, echoed AHV/IBAN/insured numbers), in every behaviour |
| `parity` | hard | speech says no number the display does not; a calculation's speech says the customer's amount |
| `speech_length` / `display_length` | soft | speech trimmed to whole sentences; display flagged |
| `speech_format` | soft | no URL, Markdown, citation, `CHF` or `%` left in speech after normalisation |
| `facts` | hard | directional fact rules ([`config/fact_rules.yaml`](config/fact_rules.yaml), de/fr/it/en): no "low / CHF 300 franchise → lower premium" (inverted trade-off) and no "there is no cap" on the co-payment |
| `dialect_parity` | soft (falls back) | dialect keeps the same numbers, the protected terms (any dialect spelling: "Rächnig") and the negations; else regenerate once with the reason, then Standard German speech |
| `dialect_wording` | soft (rewrite only) | no marker word of another dialect (Zürich "nöd"/"hät" in Bernese) and no Standard German left over ("ist", "nicht", "Sie"), from [`config/dialect_markers.yaml`](config/dialect_markers.yaml); else regenerate once with the reason; if only this still fails, the dialect is spoken anyway |
| `result_sentence` | soft (fixed) | a calculation must start with the code-built sentence saying who pays what; put first if missing |
| `result_restated` | soft (fixed) | sentences of the model that only restate the totals again are removed (the result is said once) |
| `speech_rebuilt` | soft | only the speech failed: spoken from the checked display text instead (no repair call) |
| `sentences_removed` | soft | sentences stating unsupported numbers or breaking a fact rule are removed when the rest passes (no repair call) |

Also: slot numbers the customer never said are dropped before the calculator; guard verdicts other than PASS get
reviewed templates (EMERGENCY gives the number first, never in dialect); `injection_suspected` adds a caution
section to the policies; retrieved text and the question are data blocks (see [docs/PROMPTS.md](docs/PROMPTS.md)).
The LLM-judge half of Safety-out is not here: it belongs to the Safety-out module.

## Visuals

**Decision:** answer-engine decides *whether* a chart or slides go with an answer; extra_generation decides *how* it
looks, later, off the critical path. The decision is code ([visuals.py](src/answer_engine/visuals.py)), costs no
model call (≤ 1 ms) and is traced as step `visual_plan` (`detail`: offered or the reason it was not).

| Rule | When | Form |
|---|---|---|
| `calculation` | the calculator ran and the result splits the bill (customer > 0 and insurer > 0) | `donut` (who pays what); `bar` when one bill was calculated with ≥ 2 franchises |
| `asked` | the customer asked to see it ("als Grafik", "montrer en image"… cues in `config/visual.yaml`) | the model's proposal or `auto` |
| `model` | the compose model proposed `visual: {form, hint}` in its JSON (prompt `prompts/visual.md`: only for comparisons, processes, splits; never by default) | its form, if the answer carries it (charts: ≥ 2 amounts; slides: ≥ 35 words) |

Never: templates (guard verdicts, failures), CLARIFY and HANDOVER, a bill the customer pays alone, the same numbers
again (a rewording of the last answer), slides within 2 turns of slides, more than 4 per conversation (an explicit
ask skips the last two). Calculator visuals carry the calculator's numbers in `data`, so extra_generation fills a
reviewed template and calls no model.

```sh
uv run answer-engine eval-visual                            # eval/visual_cases.jsonl: the decision only, 0 extra calls
uv run answer-engine eval-visual --generate                 # also draw every offer with extra_generation (:8045)
uv run answer-engine eval-visual --evals --evals-limit 40   # plus Evals cases, labelled never/may by type
```

Each turn is labelled `must` / `may` / `never` (with the forms that fit). Scores: recall (must offered), form
accuracy, **abuse rate** (never offered), offer rate, and with `--generate` the share drawn and its latency. Gate:
recall ≥ 0.8, abuse = 0 (`--min-recall`, `--max-abuse`; exit 1 below). Writes `eval_runs/visual-<run>/`.

**Results, 2026-12-05, live Apertus, 36 cases / 41 turns:** recall 100 %, form accuracy 100 %, abuse 0 %, offer
rate 32 %; with extra_generation 92 % drawn (calculator donuts 2-17 ms from templates, asked visuals 4-16 s from the
8B + 70B guard, after the answer); answer latency unchanged (p50 ~7.4 s). The model-proposal rule never fired on
these cases (`may` offered 0 %): conservative by design.

## Eval

```sh
uv run answer-engine eval --limit 12                       # knowledge-api on :8030
uv run answer-engine eval --limit 12 --retrieval static    # without knowledge-api: the Evals fact sheet
uv run answer-engine eval --ids B-017 C-010 --guard pass   # chosen cases; --types ABCDI; --split eval|fewshot|all
```

Runs Evals cases of types A, B, C, D, I (split `eval`, never the few-shot split), round-robin over types, multi-turn
cases through one session, `std_de` as input for Swiss German. `--guard oracle` (default) sends the expected
guardrail verdict when a turn's label is one (e.g. a SCOPE_HANDOVER follow-up), so the Brain is tested on its own.
Writes `eval_runs/<run>/predictions.jsonl` (the format of `Evals/score.py`: display text + label per turn, plus
speech for review), `summary.md` (score.py's checks on the cases that ran) and `score_report.md` (score.py's own
report, which also lists every case that was not run as missing).

**Results, 2026-12-04, live Apertus, retrieval = static fact sheet (knowledge-api was not running yet), the same 12
cases** (A-001..003, B-001..003, C-001..002, D-001..002, I-001..002; 6 of them Swiss German):

| Run | Cases passed | behaviour | numbers | forbidden | include | Fail-closed | Dialect → Hochdeutsch | Median / max per turn |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| v1, 70B compose (before the fixes below) | 6/12 | 7/12 | 0/3 | 12/12 | 5/9 | 5 | 2/6 | 23.7 s / 43.8 s |
| **v2, 70B compose (default)** | **10/12** | **11/12** | **3/3** | **12/12** | 8/9 | **0** | **0/6** | 14.1 s / 25.7 s |
| v2, 8B compose (`--compose-model apertus-v1-5-8b`) | 8/12 | 9/12 | 3/3 | 12/12 | 7/9 | 2 | 1/6 | **3.8 s** / 11.8 s |

What v1 taught (and v2 fixed): the models write speech longer than 60 words and trimming dropped the sentence with
the amount (→ the customer's amount is now always kept); 70B adds derived totals ("2'500 + 700 = 3'200") and example
bills, and the repair round rarely removed them (→ sentences with unsupported numbers are removed in code, before any
repair); and once the model **swapped who pays what** with all numbers correct (B-003: "Sie zahlen nichts") — so a
calculation now always starts with a result sentence built by code from the calculator
([`prompts/calc_result.yaml`](prompts/calc_result.yaml)).

Remaining v2 failures: A-003 (fr) labelled CLARIFY and contains a wrong sentence ("la quote-part s'applique sur les
premiers CHF 300") whose numbers are all grounded; I-002 missed the required word "ärztliche Anordnung". Both are
content errors only an LLM judge (Safety-out) or better sources catch. Runs: `eval_runs/static-70b`,
`static-70b-v2`, `static-8b-v2`. 12 cases is a small sample: treat the rates as indicative.

**Results, 2026-12-04, live Apertus, retrieval = real knowledge-api (http, :8030), 19 cases** (the 12 above plus
C-003, D-003, I-003, A-005, B-005 and the Italian A-009, B-009; 8 Swiss German, 5 French, 2 Italian), after the
fixes for the integration findings (result said once, explicit cap facts, dialect marker words, fact rules for
inverted trade-offs, citations only by marker and one per URL):

| Run | Cases passed | behaviour | numbers | forbidden | include | Fail-closed | Dialect → Hochdeutsch | Median / max per turn |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| static v2, 12 cases (above) | 10/12 | 11/12 | 3/3 | 12/12 | 8/9 | 0 | 0/6 | 14.1 s / 25.7 s |
| **http, 19 cases** | **16/19** | 17/19 | 5/5 | 19/19 | 11/13 | **0** | 1/8 | 15.1 s / 32.0 s |
| http, the same 12 cases | 11/12 | 11/12 | 3/3 | 12/12 | 9/9 | 0 | 0/6 | — |

By type (http): A 2/5, B 5/5, C 3/3, D 3/3, I 3/3. Failures: A-003 (fr) and A-005 (gsw-BE) were routed to CLARIFY
by the understand step although the answer itself was a correct explanation; A-009 (it) missed a required word, and
its speech added a deadline the display did not state (content drift no number check catches). I-002 now passes
with real sources. Run: `eval_runs/http-70b`.

**Model choice:** 70B stays the compose default (fewer fail-closed answers, better German/French); 8B is ~4x faster
end to end and the option when latency matters more (set `models.compose` and `models.repair`).

## Limits

- **Dialect quality is unverified.** The dialect notes and the model's dialect output were not checked by native
  speakers. The checks guarantee numbers, terms and negations, not natural dialect. Wallis, Graubünden and
  Ostschweiz are the least reliable.
- **Speech keeps digits** ("370 Franke") so the number check works; the research TTS clips used numbers as words.
  How well ElevenLabs reads digits in dialect voices was not measured here.
- **Latency.** Compose on 70B takes 6–20 s (longer answers are slower); with the dialect step a gsw turn takes
  10–25 s (median 14 s in the eval). 8B compose: median 3.8 s, with more fail-closed answers. Streaming is not used:
  the speech must pass the checks before it is spoken.
- **Grounded numbers, wrong sentence.** The checks prove every number is in a source, not that the sentence using it
  is right (eval A-003). The Safety-out LLM judge must cover this.
- **Retrieval** was tested with the static fact sheet and with the real knowledge-api (19 cases). Ids are
  `<content_id>#w<n>`; several passages of one page are cited once. With real pages the prompts are larger
  (~7k tokens per turn) and the 70B compose is 1–2 s slower.
- **Fact rules are a short list of regexes** (franchise direction, "no cap"); they catch the inversions seen so
  far, not all wrong claims. Dialect marker lists are AI-written and conservative; neither replaces native review.
- The number check accepts a number that appears *anywhere* in the sources, not necessarily in the right place; the
  Safety-out LLM judge should cover misattribution.
- The understand step (8B) decides the behaviour. Misrouting ANSWER vs GUIDE is possible; the compose prompt
  for HANDOVER may switch back to ANSWER when the sources cover the question, to avoid over-refusal.
- Out-of-language inputs (Romansh, Portuguese…) are answered in the locale's language; there is no per-language
  explanation yet.
- The default store is `sqlite` (one host). The per-session lock is per process: two worker processes answering the
  same session at the same moment are not serialised.

## Code map

| File | What |
|---|---|
| [engine.py](src/answer_engine/engine.py) | `AnswerEngine`: the pipeline, templates, memory update |
| [steps.py](src/answer_engine/steps.py) | model steps: understand, compose, repair, dialect, summarize; trace recording |
| [evidence.py](src/answer_engine/evidence.py) | numbered sources, data wrapping, the compose tools |
| [calculator.py](src/answer_engine/calculator.py) | KVG cost split; parameters from `config/cost_sharing.yaml` |
| [checks.py](src/answer_engine/checks.py) | deterministic post-checks |
| [textutil.py](src/answer_engine/textutil.py) | number parsing, TTS normalisation, display cleanup |
| [knowledge.py](src/answer_engine/knowledge.py) | knowledge-api client (contract), static fact-sheet backend |
| [memory.py](src/answer_engine/memory.py) | `SessionState`, `MemoryStore`, in-memory and SQLite stores |
| [prompts.py](src/answer_engine/prompts.py) | manifest, Jinja2 sections, versions, few-shot |
| [budget.py](src/answer_engine/budget.py) | token estimate and fitting |
| [locale.py](src/answer_engine/locale.py) | locale resolution via css_config |
| [models.py](src/answer_engine/models.py) | request / response models |
| [api.py](src/answer_engine/api.py) | FastAPI app |
| [evaluate.py](src/answer_engine/evaluate.py) | `answer-engine eval` |
| [visuals.py](src/answer_engine/visuals.py) | the visual decision (rules, memo, the request for extra_generation) |
| [visual_eval.py](src/answer_engine/visual_eval.py) | `answer-engine eval-visual` |
| [settings.py](src/answer_engine/settings.py) | YAML + environment settings |
