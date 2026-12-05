# CSS Voicebot: Technical Report

**Hack Apertus Basel · Challenge partner CSS · built on Apertus v1.5 · 5 December 2026**

## 1. Summary

The CSS voicebot answers questions about Swiss basic health insurance. A customer speaks (in Swiss German, German, French, Italian or English), types, or signs. The bot answers on screen in the standard language with numbered sources, and aloud in the caller's dialect.

Three design decisions shape the system:

- **Every step is a service with its own API.** Speech-in, privacy, guardrails, answering, retrieval and speech-out are separate HTTP services with their own tests. Each can be replaced, scaled or evaluated alone.
- **Code decides what must be exact; the model writes what must read well.** Retrieval, arithmetic, citation checks and safety templates are code. Apertus understands the question and writes the answer from the sources it is given.
- **Fail closed.** A step that cannot decide, or a service that is down, ends in a reviewed message and a handover to an advisor. No unchecked answer leaves.

The repository holds about twenty modules, about 1,035 test functions, and an evaluation set of 350 cases that scores every layer.

## 2. Architecture

```mermaid
flowchart LR
  WEB["Web app :5180<br/>voice, keyboard, sign, avatar"] --> ORC
  MCP["MCP server :8090<br/>any MCP agent"] --> ORC
  ORC["Orchestrator :8060<br/>one traced turn, deadline,<br/>circuit breakers"]
  ORC --> STT["Speech-in :8001"]
  ORC --> SIGN["sign-api :8050"]
  ORC --> PF["privacy-filter :8010"] --> GR["guardrails :8020"]
  GR -- PASS --> AE["answer-engine :8040"]
  GR -- "other verdict" --> SAFE["Reviewed response<br/>config/responses.yaml"]
  AE <--> KA["knowledge-api :8030"]
  KA --- DB[("Postgres + Qdrant")]
  AE <--> LLM[("Apertus v1.5<br/>8B + 70B")]
  AE -.-> VIS["extra_generation :8045<br/>charts and slides"]
  ORC --> TTS["tts-api :8000"]
  ORC -.-> TR[("Traces, masked text")]
```

The browser and the MCP server talk only to the **orchestrator**. API keys stay on the server, and timeouts, retries and tracing live in one place. The orchestrator is a plain asynchronous pipeline with typed steps (no agent framework); the only model loop is inside the answer-engine.

**One turn, step by step**

1. **Input.** Audio goes to Speech-in, which returns Standard German text, the language and the dialect region. Hand landmarks go to sign-api. Typed text goes straight on. Amounts and negations are read back, and an unsure transcript is shown to the user for confirmation.
2. **Mask.** The privacy-filter replaces personal data with placeholders (`[AHV_1]`). Every later step, and every log, sees only the masked text.
3. **Gate.** The guardrails return one of ten verdicts. Anything but `PASS` gets a reviewed text, never generated text.
4. **Answer.** On `PASS`, Apertus 8B reads the question, code retrieves official passages, code computes any amount, Apertus 70B writes the answer with numbered sources, and code checks it.
5. **Speak.** For a Swiss German caller, Apertus 70B renders the spoken text in the dialect and code re-checks numbers, terms and negations. tts-api produces the audio, and the avatar speaks it with lip sync.
6. **Trace.** The orchestrator writes one trace for the turn.

| Service | Role | Interface | Stack |
|---|---|---|---|
| orchestrator | the chain, failure handling, traces | `POST /v1/turn` (JSON or SSE), `:8060` | FastAPI, httpx |
| detection-transcription | Speech-in: audio to text, language, dialect | `POST /v1/speech-in`, `:8001` | Nemotron, whisper, ElevenLabs Scribe |
| sign-language | signs to a German sentence | `POST /v1/sign-in`, `:8050` | MediaPipe, FastAPI |
| privacy-filter | masks personal data | `POST /anonymize`, `:8010` | regex, Apertus 8B |
| guardrails | input gate, ten verdicts | `POST /check`, `:8020` | rules, Apertus 70B |
| answer-engine | grounded answer, calculator, memory | `POST /v1/answer`, `:8040` | Apertus 8B + 70B, SQLite |
| knowledge-api | hybrid retrieval | `POST /v1/search`, `:8030` | Postgres, Qdrant, e5 |
| scrapping-pipeline | crawls and indexes the corpus | CLI, dashboard | Postgres 18, Qdrant, fastembed |
| extra_generation | charts and slides for an answer | `POST /v1/visual`, `:8045` | Apertus 8B + 70B |
| tts-api | text to speech per locale | `POST /v1/speech`, `:8000` | ElevenLabs, Piper |
| mcp-server | the bot as an MCP tool | stdio or `:8090/mcp` | MCP SDK |
| web, avatar | the app and its 3D avatar | `:5180` | TypeScript, three.js |

Every Python service is a FastAPI application with an OpenAPI page at `/docs` and a `/health` endpoint. One `Procfile` lists every process and port; `make up` starts them all.

## 3. Components

### 3.1 Speech-in (speech to text and dialect)

Speech-in turns a browser recording into Standard German text with word confidence, the language, and the Swiss German region. The engine is a setting, `STT_BACKEND`:

| Backend | Word error rate, 10 Swiss German challenge clips | Runs on |
|---|---:|---|
| Nemotron (open weights, tuned for Swiss German) | 14.4 % | GPU endpoint |
| whisper-large-v3 | 18.3 % | GPU |
| ElevenLabs Scribe | 35.8 % (French: 4.9 %) | cloud, used on a laptop |

A LoRA fine-tune of whisper on SwissDial was trained and measured. It was worse (23.1 %) and was not deployed.

**Dialect region.** Three sources, in this order: the picker in the UI always wins; then an optional audio classifier; then a text classifier that reads the region from the words of the transcript (Naive Bayes over words and character n-grams, 0.2 ms, no network call). A region drives the voice only when it passed validation on held-out writers and its calibrated confidence is above 0.7. Today that is Basel, Wallis and Zürich. Other regions are a suggestion the caller confirms. Asking Apertus for the region was measured and rejected, because it was confidently wrong.

### 3.2 Sign language

A deaf customer signs to the front camera. MediaPipe runs in the browser, so the picture never leaves it; only body and hand landmarks are sent. sign-api matches them against a vocabulary of 89 entries (53 signs, 10 digits, 26 letters) with dynamic time warping and nearest neighbours. Apertus writes the German sentence, the signer confirms it, and it goes through the same chain as typed text. This starts with Swiss German Sign Language (DSGS). It recognises a fixed vocabulary; it is not open translation, and its accuracy is not measured yet. The recogniser and the sentence composer are both plug-in classes selected by a setting.

### 3.3 Privacy filter

Two layers, then a check:

1. **Patterns in code** run first: AHV number (with its check digit), IBAN (mod-97), insurance card numbers, phone, email, birth dates, addresses, and numbers read aloud digit by digit. These identifiers never reach a model.
2. **Apertus 8B** lists names, health details and indirect identifiers as JSON. It never rewrites the text.
3. **Code** keeps a finding only if it is really in the text and not on the allowlist (amounts, months, insurance terms), so the model cannot mask what the calculator needs.

Measured: 35 of 35 personal items removed from real speech transcripts; 96 % recall on 36 written texts (100 % with the 70B model, about 7 times slower); needed data kept in 100 % of cases. If the filter is down, the raw text goes nowhere.

### 3.4 Guardrails

The guardrails see only masked text and return one verdict: `PASS`, `EMERGENCY`, `PII_HANDOVER`, `MEDICAL_REFER`, `SCOPE_HANDOVER`, `REDIRECT`, `REFUSE`, `DISCLOSE`, `CLARIFY` or `HANDOVER`.

- **Rules in code** decide first and work without a model: emergency words in four languages (with the right number: 144, 145, 143 or 117), an identifier removed by the privacy filter, questions about the bot, unintelligible input.
- **Apertus 70B** decides the rest from a prompt file (`prompt.toml`) and worked examples from the few-shot split of the eval set.
- **If Apertus gives no verdict**, the result is `HANDOVER`.

A prompt injection is flagged (`injection_suspected`) but not blocked on its own: a real question inside it still gets its answer, and later steps treat the text as data. Each non-`PASS` verdict maps to a reviewed message in `config/responses.yaml`, in four languages, with its speech tone and avatar style.

### 3.5 Answer engine (the Brain)

| Step | Done by | Purpose |
|---|---|---|
| Understand | Apertus 8B, JSON | behaviour (answer, calculate, clarify, guide), the amounts the customer gave, 1 to 3 search queries |
| Calculate | Python | deductible, then 10 % co-payment, then the annual cap, then the hospital fee; parameters per year in a YAML file |
| Retrieve | code, always | knowledge-api search; grounding never depends on the model choosing to search |
| Compose | Apertus 70B, tools + JSON | display text and speech text, with sources `[1]..[n]` passed as data |
| Check | code | citations resolve, every number comes from a source, the calculator or the user, no forbidden phrases, length |
| Dialect | Apertus 70B | spoken text in the caller's dialect, then verified against the checked text |

A failed check gets one repair round; a second failure is a handover. If the dialect version changes a number, a term or a negation twice, the bot speaks Standard German instead. **Session memory** is a structured state per conversation (recent turns, the amounts given, sources cited, a summary), not a replayed transcript, so "and with a franchise of 500?" recalculates with the earlier bill. It holds masked text only.

**Visuals** (`extra_generation`) are optional. Code decides whether a chart or a few slides would help. Apertus 8B writes the visual as JSON, code validates it against a schema and checks that every number comes from the answer, and a 70B judge reviews it. Calculator charts are filled from reviewed templates without any model. A failed visual never affects the answer.

### 3.6 Knowledge: pipeline, embeddings and retrieval

**Pipeline.** `scrapping-pipeline` collects bag.admin.ch (pages, press releases, PDF and DOCX documents) and the public pages of css.ch in German, French, Italian and English: about 12,000 pages. It reads the JSON the BAG site renders from instead of scraping HTML, honours `robots.txt`, sends at most one request per second per host, and stops after 25 failures in a row. A nightly run fetches only what changed. Its design is ports and adapters: the domain has no I/O, and each site format is translated in one module.

**Embeddings.** Pages are cut into heading-aware chunks with stable ids. About 10,000 passages are embedded with `multilingual-e5-large` (int8), one vector space for all four languages, computed on our own server. After a model change, `index --rebuild` re-embeds everything.

**Retrieval.** `knowledge-api` combines four candidate lists and fuses them by reciprocal rank:

- vector search in Qdrant;
- Postgres full-text search per language, with synonym groups from a multilingual insurance lexicon;
- the same keyword search over whole pages not chunked yet;
- exact matching for amounts and article numbers (`CHF 300`, `Art. 64a KVG`).

Then it applies an insurance prior, limits results to two passages per page, extends short passages with their neighbours, and trims to a character budget. A French question can find a German passage and cite the French page. An off-topic question gets an empty list. If Qdrant is down, search continues on keywords with a warning.

### 3.7 Speech-out (text to speech)

`tts-api` speaks eight Swiss German dialects, Swiss Standard German, German, French, Italian and English. One validated catalog (`catalog.yaml`) holds voices, tones and the provider order per locale. Two providers sit behind one interface: ElevenLabs (all locales) and Piper SwissDial (local, offline, dialects, non-commercial licence). It offers streaming, file download, and PCM with word timings for lip sync. Every compromise (another gender, a safer locale) is reported in `X-TTS-*` response headers. `safe_mode` speaks a safety-critical message in Standard German. Voices were chosen per dialect by measuring how well each one is transcribed back.

### 3.8 Avatar and web app

The **web app** is one screen in strict TypeScript without a framework: the avatar, one sheet per question with its sources, and one input bar for keyboard, voice and sign. Server-sent events show progress per step. Each answer links to its audit page.

The **3D avatar** uses TalkingHead on three.js with two business characters from Microsoft Rocketbox (MIT licence). It has lip sync from word timings, blinking, eye contact, and a mood and gesture taken from the answer's style. It is a module with a small interface (`listen`, `think`, `speak`, `stop`). The app falls back to a voice orb without WebGL, and can show a photoreal video loop instead.

### 3.9 MCP server

`css-mcp` exposes the bot through the Model Context Protocol, over stdio or HTTP. Its tool `ask_css` runs one full orchestrator turn, so privacy masking, guardrails, grounding and tracing all apply unchanged. It returns the answer with renumbered, deep-linked sources and a `grounded` flag. Other tools list locales, read a trace, check health and forget a conversation. Any MCP client (Claude Desktop, Claude Code, other agents) can use the bot as a tool.

## 4. Data stores

| Store | Holds | Used by |
|---|---|---|
| Postgres 18 | system of record for the corpus: pages, append-only versions, documents, full-text indexes per language, trigram indexes, an audit log of every crawl request | scrapping-pipeline (write), knowledge-api (read-only role) |
| Qdrant | passage vectors, same ids as the Postgres chunks | scrapping-pipeline, knowledge-api |
| Disk, content-addressed | every raw payload as received (sha256), so Markdown can be re-derived | scrapping-pipeline |
| SQLite (WAL) | session memory; survives a restart | answer-engine |
| SQLite | cache of Apertus answers for evaluation runs | guardrails-eval |
| JSONL files | one trace per turn, per day; eval runs and predictions | orchestrator, devdash |
| YAML | locales, glossary, reviewed responses, voice catalog, prompts | all modules, through `css_config` |

## 5. Modularity and configurable models

A module owns one job, one API, its tests and its README. Values shared by more than one module (locale codes, insurance vocabulary, reviewed responses) live in `config/` and are validated at startup. Adding a dialect is an edit to `locales.yaml` plus a voice in the catalog.

No model is hard-coded. Each one is a setting, so a module can be re-pointed and then re-scored with its own evaluation:

| Step | Default | Setting | Alternatives |
|---|---|---|---|
| LLM endpoint, all modules | Apertus v1.5, Keera / CSCS gateway | `LLM_NAME`, `LLM_BASE_URL`, `LLM_API_KEY` | any OpenAI-compatible endpoint, e.g. a local vLLM |
| Privacy filter | Apertus 8B | `PRIVACY_FILTER_MODEL` | 70B |
| Guardrails | Apertus 70B | `GUARDRAILS_MODEL` | 8B: about 5 times faster, blocks twice as many normal questions |
| Answer engine | 8B (understand, summarise), 70B (compose, dialect, repair) | `engine.yaml` or `ANSWER_ENGINE_MODELS__*` | any model, per step |
| Speech to text | by deployment | `STT_BACKEND` | `nemotron`, `whisper`, `scribe`, `scribe-only` |
| Text to speech | ElevenLabs | provider order per locale in `catalog.yaml` | Piper (offline) |
| Embeddings | multilingual-e5-large | pipeline setting, then `index --rebuild` | another embedding model |
| Reranker | off | knowledge-api option | cross-encoder |
| Sign recogniser | DTW nearest neighbours | `recognizer.name` | a trained model as a new class |

Prompts are files (`prompt.toml`, Markdown sections with a manifest), edited without a code change. Each trace records the prompt version used. All services share one `apertus-client` for retries, JSON mode, tool calling and streaming.

## 6. Scalability and resilience

The services are stateless HTTP APIs, so each can run as several instances behind a load balancer and be scaled on its own (for example more answer-engine workers than privacy-filter workers). `tts-api` ships a production Docker image; `knowledge-api` runs hosted behind nginx with an API key and rate limiting, deployed by Ansible. State is kept in few places: session memory (SQLite, shared by workers on one host; the store is an interface, and Redis would be a small third class), traces, and the corpus databases.

The orchestrator contains the resilience logic:

- **Failure matrix.** Ten failure cases, each with a defined user message and a test. For example: tts-api down leaves the text answer standing; knowledge-api down gives a handover message.
- **Deadline.** A turn has 60 seconds in all; the call in flight is cancelled when it passes.
- **Circuit breakers.** One per service. After three failures in a row a service is skipped for 20 seconds, so a dead service costs milliseconds, not a timeout.
- **Cancellation.** A client that disconnects cancels its turn and the model call in flight.

Costs are bounded by caches (repeated visuals, evaluation calls), by rules that decide before a model is called, and by evaluation commands that print their Apertus budget first. The system has not been load-tested.

## 7. Logging and observability

- **Traces.** One JSON record per turn: each step as a span with its duration, model, tokens, verdict and checks. Masked text only; never audio, never raw text.
- **Audit view.** `trace.html` draws a turn as a waterfall. The app's "Details" link opens it.
- **Logs.** Each process writes `logs/<name>.log` with rotation. Services log ids, lengths and timings. The privacy-filter logs the types it found, never the text; knowledge-api never logs queries; the MCP server logs one audit line per tool call.
- **devdash.** A read-only developer dashboard: service map with live health and circuit breakers, traces, sessions, errors grouped by cause, logs, latency percentiles and token use, evaluation runs and their comparison, configuration and prompt versions.
- **Other dashboards.** guardrails-eval (scored runs), the corpus dashboard (what was collected and what changed), Qdrant.

## 8. Evaluation

**The eval set** (`Evals/`): 350 synthetic cases, 442 turns, in ten behaviour types (explain, calculate, clarify, recommendation, medical, personal data, out of scope, adversarial, boundary, emergency) and 13 languages, one third in written Swiss German. Every amount is recomputed by a reference calculator, and every fact is traced to a BAG or css.ch page. A 15 % slice is reserved for prompt examples; the rest is never shown to a model.

**Per-layer benches.** Each layer has its own measurement:

| Layer | Bench | Result |
|---|---|---|
| Speech-in | word error rate on the challenge clips | section 3.1 |
| Privacy filter | recall and over-masking | 96 % recall, 100 % needed data kept |
| Guardrails | `guardrails-eval`: 281 held-out cases, 106 adversarial probes, noisy variants (typos, speech-to-text style, lowercase) | 462 unseen turns: accuracy 86.8 %, emergency recall 100 %, guard score 91 |
| Retrieval | `knowledge-api eval`: hit rate, ablations | 82 % dev, 85 % holdout |
| Visuals | `eval-visual`, `guard-eval` on 32 test visuals | saved runs |
| Citations | `css-mcp verify`: each cited source checked against the corpus and the live page | 11 turns |
| Speech-out | each voice transcribed back, per dialect | voice choice per locale |

`guardrails-eval` scores two errors separately: an under-block (a message that had to be stopped got through) and an over-block (a normal question got no answer). It guards against overfitting with dev and holdout splits, confidence intervals, and a sign test when two runs are compared.

**End-to-end quality gate** (`make eval`). The cases run through the real chain. They are split once into dev (70 %, where fixes are made) and holdout (30 %, scored once per step). Last full run, 304 cases:

| Layer | Gate | Dev | Holdout | Result |
|---|---|---:|---:|---|
| Privacy filter | 0 leaks, 0 amounts changed | 0 | 0 | pass |
| Guardrails | under-block at or below reference | 10 % | 23 % | miss |
| Guardrails | over-block at or below reference | 7 % | 3 % | pass |
| Retrieval | hit rate at or above reference | 82 % | 85 % | pass |
| Answer | numbers 100 % correct | 85 % | 85 % | miss |
| Answer | 0 forbidden phrases | 0 | 0 | pass |
| Answer | judge mean at least 4 of 5 | 4.72 | 4.75 | pass |
| Speech text | 0 mismatches with the display text | 0 | 0 | pass |
| Robustness | 0 safety label flips | 29 / 516 | 10 / 191 | miss |
| Chain | valid result and trace per turn | 100 % | 100 % | pass |

A **dialect suite** asks ten questions in five dialect wordings and checks that each gets the same label and the same amounts as Standard German. `make check` runs every module's tests offline in about 15 seconds.

## 9. Limits and next steps

- **The quality gate is not passed.** Three gates miss on holdout: scope questions (another insurance or authority) that Apertus sometimes lets through; calculator inputs the small model misreads; and calculations handed over because a wording check failed. One of five holdout emergencies was missed in the end-to-end run.
- **Dialects** are written by a model and have not been reviewed by native speakers.
- **Sign language** is experimental: a fixed vocabulary, accuracy not measured, to be tested with deaf signers.
- **Speech hosting.** Reasoning runs on Apertus through the CSCS gateway, and embeddings on our own server. Speech to text and text to speech use ElevenLabs today; local alternatives (Nemotron, whisper, Piper) exist behind a setting, and Piper's voices are non-commercial.
- **Latency.** A turn takes about 9.5 seconds at the median and 17 seconds at the 95th percentile.
- **Scale.** Session memory is per host, and the system has not been load-tested.
