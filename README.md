<div align="center">

# 🩺 CSS Voicebot

### Swiss health insurance, explained in your own dialect: with sources, and without guessing.

*Hack Apertus Basel · Challenge partner **CSS** · built on **Apertus v1.5***

![Apertus](https://img.shields.io/badge/LLM-Apertus%20v1.5%20(8B%20%2B%2070B)-d52b1e)
![Python](https://img.shields.io/badge/Python-3.12%2B-3776ab?logo=python&logoColor=white)
![uv](https://img.shields.io/badge/packaging-uv-de5fe9)
![Languages](https://img.shields.io/badge/locales-8%20dialects%20%2B%20de%20%C2%B7%20fr%20%C2%B7%20it%20%C2%B7%20en-0a7cff)
![Sign language](https://img.shields.io/badge/input-DSGS%20sign%20language-6f42c1)
![Evals](https://img.shields.io/badge/eval%20set-327%20cases-2ea44f)

[Architecture](#-architecture) · [Modules](#-modules) · [Quick start](#-quick-start) · [Safety](#-safety-by-design) · [Evaluation](#-evaluation) · [Team](#-team)

</div>

---

## ✨ What it does

A customer calls and asks, in Basel German: *"Ich han e Rächnig vo 1000 Franke, mini Franchise isch 300. Wievill mues ich zahle?"*

The bot understands the dialect, removes any personal data, checks that the question is safe to answer, looks up the **official BAG and CSS pages**, lets **code (not the LLM) do the maths**, and answers on screen in Standard German with numbered sources, and out loud in Basel German:

> **Sie zahlen CHF 370, die Krankenkasse übernimmt CHF 630.** Zuerst die Franchise von CHF 300, dann 10 % Selbstbehalt auf den Rest. [1] BAG, Prämien und Kostenbeteiligung

| | |
|---|---|
| 🗣️ **Speaks like the caller** | 8 Swiss German dialects (BS, BE, ZH, LU, AG, SG, VS, GR), Swiss Standard German, French, Italian, English, and Swiss German Sign Language (DSGS) as input |
| 📚 **Grounded, always** | Every fact comes from ≈12,000 indexed BAG and css.ch pages; every claim carries a citation in the user's language |
| 🧮 **Exact numbers** | A Python calculator applies deductible → 10 % co-payment → annual cap → CHF 15/day hospital fee; the LLM never does arithmetic |
| 🛡️ **Safe by design** | No medical advice, no personal recommendations, no personal data kept; emergencies get the right number first (144, 145, 143, 117) |
| 🤝 **Honest when unsure** | Asks a clarifying question, or hands over to an advisor. It *fails closed*: no unchecked answer ever leaves |
| 🇨🇭 **Sovereign** | Apertus on the Swiss CSCS gateway, embeddings and retrieval run locally, personal data masked before any model sees it |

---

## 🏗️ Architecture

### The whole system

```mermaid
flowchart LR
  subgraph IN["🎙️ Input"]
    direction TB
    V["Voice<br/>any browser audio"]
    SL["Front camera<br/>sign language"]
  end

  subgraph UNDERSTAND["Understand"]
    direction TB
    STT["<b>Speech-in</b><br/>detection-transcription :8001<br/>language + dialect + text"]
    SIGN["<b>sign-api</b> :8050<br/>landmarks → signs → German"]
    CONF["✅ User confirms<br/>the text on screen"]
  end

  subgraph SAFEIN["🛡️ Safety-in"]
    direction TB
    PF["<b>privacy-filter</b> :8010<br/>masks AHV, IBAN, names"]
    GR["<b>guardrails</b> :8020<br/>rules → Apertus verdict"]
  end

  subgraph BRAIN["🧠 Brain"]
    direction TB
    AE["<b>answer-engine</b> :8040<br/>understand · calculate ·<br/>compose · check · dialect"]
    KA["<b>knowledge-api</b> :8030<br/>hybrid search"]
    LLM[("Apertus v1.5<br/>8B + 70B<br/>CSCS gateway")]
  end

  subgraph OUT["🔊 Output"]
    direction TB
    RESP(["Response<br/>display text + speech text"])
    SCREEN["🖥️ Screen<br/>text + numbered sources"]
    TTS["<b>tts-api</b> :8000<br/>speech in the dialect"]
    RESP --> SCREEN
    RESP --> TTS
  end

  V --> STT --> CONF
  SL --> SIGN --> CONF
  CONF --> PF --> GR
  GR -- "PASS" --> AE
  GR -- "EMERGENCY · MEDICAL · PII ·<br/>SCOPE · HANDOVER" --> SAFE["Reviewed safe response<br/>no generation"]
  AE <--> KA
  AE <--> LLM
  GR <-.-> LLM
  PF <-.-> LLM
  AE --> RESP
  SAFE --> RESP
```

### One question, step by step

```mermaid
sequenceDiagram
  autonumber
  actor C as Customer (gsw-BS)
  participant S as Speech-in
  participant P as privacy-filter
  participant G as guardrails
  participant A as answer-engine
  participant K as knowledge-api
  participant L as Apertus
  participant T as tts-api

  C->>S: 🎙️ "Rächnig vo 1000 Franke, Franchise 300…"
  S-->>C: Standard German text + dialect gsw-BS (confidence)
  C->>P: ✅ confirms the text
  P->>G: masked text (no personal data)
  G->>G: rules in code (emergency, identifiers, injection)
  G->>L: classify the rest (70B)
  L-->>G: PASS
  G->>A: masked text + verdict + locale
  A->>L: understand (8B, JSON): CALCULATE, bill=1000, franchise=300
  A->>A: 🧮 calculator: 300 + 70 = 370 · insurer 630
  A->>K: search "Franchise Selbstbehalt" (lang de)
  K-->>A: BAG passages + URLs
  A->>L: compose (70B, tools, JSON) with sources as data
  A->>A: checks: citations · numbers · forbidden phrases · length
  A->>L: render speech in Basel German (70B)
  A->>A: same numbers, terms, negations? ✔
  A-->>C: 🖥️ display text with sources [1]
  A->>T: speech text, locale gsw-BS
  T-->>C: 🔊 audio in Basel German
```

### Inside the Brain

The answer-engine never lets the model invent a fact or a number. Each step is either code or a small, checked model call:

```mermaid
flowchart LR
  IN(["masked text<br/>locale · session<br/>verdict"]) --> G{"PASS?"}
  G -- no --> TPL["📝 Localized template<br/>reviewed text, 4 languages"]
  G -- yes --> U["Understand · 8B<br/>behaviour, slots,<br/>search queries"]
  U -- "CALCULATE" --> PY["🧮 Python<br/>calculator"]
  U -- "data missing" --> CL["❓ CLARIFY"]
  U -- other --> RET
  PY --> RET["🔎 Retrieve<br/>knowledge-api<br/>always, in code"]
  CL --> RET
  RET --> COMP["✍️ Compose · 70B<br/>sources [1]..[n]<br/>as data"]
  COMP --> CHK{"Checks in code<br/>citations · numbers ·<br/>forbidden · length"}
  CHK -- "fail → repair once" --> COMP
  CHK -- "still failing" --> FC["🚪 Fail closed<br/>advisor handover"]
  CHK -- pass --> DR["🗣️ Dialect · 70B<br/>only for gsw-*,<br/>numbers re-verified"]
  DR --> OUT(["✅ display + speech text<br/>citations · next step"])
```

If the dialect version changes a number, a term or a negation twice, the bot speaks Standard German instead: a wrong CHF amount in perfect dialect is worse than correct Hochdeutsch.

### The knowledge base

```mermaid
flowchart LR
  BAG["🏛️ bag.admin.ch<br/>pages · press · PDFs"] --> SP
  CSSW["🏢 css.ch<br/>insurance & service pages"] --> SP
  SP["<b>scrapping-pipeline</b><br/>polite, versioned crawler<br/>de · fr · it · en"] --> PG[("Postgres<br/>full Markdown, versions,<br/>full-text per language")]
  SP --> QD[("Qdrant<br/>multilingual-e5-large<br/>computed locally")]
  PG --> KA["<b>knowledge-api</b><br/>vector + keyword + exact<br/>fused by rank"]
  QD --> KA
  KA -- "short citable passages<br/>+ URL in the user's language" --> AE["answer-engine"]
```

A French question can find a German passage and still cite the French page. Off-topic questions get an empty result instead of five random passages.

---

## 🧩 Modules

One folder per module, each with its own README, tests and API. Shared values (locale codes, insurance vocabulary) live in `config/` and are read through `css_config`; no module hard-codes them.

| Module | Role | Interface | Stack |
|---|---|---|---|
| [`detection-transcription/`](detection-transcription/) | **Speech-in**: audio → language, dialect, Standard German text, word confidence | `POST /v1/speech-in` · `:8001` | whisper-large-v3, Swiss German STT, dialect classifier |
| [`sign-language/`](sign-language/README.md) | **Sign language in**: front camera → MediaPipe landmarks → signs → German | `POST /v1/sign-in` · `:8050` · web app `:5173` | FastAPI, Vite + TypeScript |
| [`privacy-filter/`](privacy-filter/README.md) | **Safety-in (PII)**: masks AHV, IBAN, insured numbers, names before anything else sees them | `POST /anonymize` · `:8010` | regex + Apertus 8B, fail closed |
| [`guardrails/`](guardrails/README.md) | **Safety-in (gate)**: PASS, or a safe route (EMERGENCY, MEDICAL_REFER, PII_HANDOVER, SCOPE_HANDOVER, HANDOVER) | `POST /check` · `:8020` | rules in code, then Apertus 70B |
| [`answer-engine/`](answer-engine/README.md) | **Brain**: grounded screen + speech answers, calculator, session memory, output checks | `POST /v1/answer` · `:8040` | Apertus 8B + 70B, tools, JSON |
| [`knowledge-api/`](knowledge-api/README.md) | **Retrieval**: hybrid search over the BAG + css.ch corpus | `POST /v1/search` · `:8030` | Postgres, Qdrant, local embeddings |
| [`scrapping-pipeline/`](scrapping-pipeline/README.md) | **Corpus**: crawls, versions and indexes BAG and CSS pages | CLI + dashboard | Postgres 18, Qdrant, fastembed |
| [`tts-api/`](tts-api/README.md) | **Speech-out**: text → audio per locale, voice, tone | `POST /v1/speech` · `:8000` | ElevenLabs v4, Piper SwissDial (offline) |
| [`apertus-client/`](apertus-client/README.md) | One shared client for Apertus: prompts, tools, JSON, streaming, retries | Python library | OpenAI-compatible API |
| [`config/`](config/README.md) | **css-config**: locale codes, insurance glossary, STT prompts | Python library + YAML | validated at startup |
| [`Evals/`](Evals/README.md) | **Eval set**: 327 synthetic cases across 13 languages, behaviour labels, scorer | `build.py` · `score.py` | standard library only |
| [`guardrails-eval/`](guardrails-eval/README.md) | Test bench + dashboard for the guardrails (under-block / over-block) | CLI · `:8765` | uv |
| [`orchestrator/`](orchestrator/README.md) | **Chain**: one traced turn through privacy-filter, guardrails, answer-engine; voice and sign relays | `POST /v1/turn` (SSE) · `:8060` | FastAPI, httpx |
| [`web/`](web/README.md) | **The app**: avatar, conversation, input bar (voice, keyboard, sign language) | `:5180`, talks only to the orchestrator | Vite + TypeScript, no framework |
| [`avatar/`](avatar/README.md) | 3D avatar (TalkingHead) with lip sync, mood and gestures; `web/avatar.js` is reusable | demo page | three.js |
| [`ui-design-token/`](ui-design-token/README.md) | CSS brand tokens: colours, MuseoSans, spacing, motion | JSON · CSS · TS · Tailwind | W3C DTCG |
| [`research/`](research/) | Architecture, STT/TTS benchmarks, synthetic dialects, Q&A notes | Markdown + recorded runs | — |

---

## 🚀 Quick start

**Prerequisites:** Python 3.12+, [uv](https://docs.astral.sh/uv/), pnpm (for the web apps: one workspace,
`pnpm-workspace.yaml`), and an Apertus key.

**1. Set the Apertus key once.** Every module finds it (the `.env` is git-ignored):

```sh
cp apertus-client/.env.example .env
```

```sh
LLM_NAME=apertus-v1-5-8b
LLM_BASE_URL=https://gateway.keera.ch/api/v1
LLM_API_KEY=keera_sk_...
```

**2. Start the services** (one terminal each):

```sh
cd detection-transcription && pip install -r requirements.txt && python src/server.py   # :8001 Speech-in
cd privacy-filter  && uv run privacy-filter serve                                       # :8010
cd guardrails      && uv run guardrails serve                                           # :8020
cd knowledge-api   && uv run knowledge-api serve                                        # :8030 (needs the corpus DB)
cd answer-engine   && uv run answer-engine serve                                        # :8040
cd tts-api         && uv run uvicorn --factory tts_api.main:app_factory --app-dir src     # :8000
cd sign-language/backend && uv run sign-api serve                                       # :8050
cd orchestrator    && uv run orchestrator serve                                         # :8060 (the browser talks only to it)
cd web             && pnpm install && pnpm dev                                          # :5180 the voicebot app
```

Open http://localhost:5180: avatar, conversation and one input bar (keyboard, push-to-talk or review-first voice,
sign language). Without Speech-in, `pnpm dev:mock` fakes `/v1/transcribe` for trying the voice input (dev only,
see [web/README.md](web/README.md)). The sign-language app on its own: `cd sign-language/frontend && pnpm dev` (:5173).

> Each service has a `/docs` page with its OpenAPI UI. The scraping pipeline needs Python 3.14 and its own Postgres + Qdrant (see its README).
> Heavy models (whisper, Nemotron, dialect classifiers) run on Hugging Face Jobs, not on a laptop.

**3. Run the checks:**

```sh
python3 Evals/build.py --check                      # eval set is valid, every calculation recomputed
python3 Evals/score.py --self-test                  # reference answers pass every check
cd answer-engine  && uv run pytest -q
cd knowledge-api  && uv run pytest -q
cd guardrails-eval && uv run guard-eval run --target rules --data evals,probes
```

---

## 🛡️ Safety by design

Six layers, each one stops something specific. A layer that cannot decide **fails closed** and hands over to a human advisor.

```mermaid
flowchart LR
  L1["1 · Confirm<br/>user checks the<br/>transcript"] --> L2["2 · Mask<br/>privacy-filter removes<br/>personal data"]
  L2 --> L3["3 · Gate<br/>guardrails: emergency,<br/>medical, scope, injection"]
  L3 --> L4["4 · Ground<br/>facts only from retrieved<br/>BAG / CSS passages"]
  L4 --> L5["5 · Check<br/>numbers = calculator,<br/>citations, no advice"]
  L5 --> L6["6 · Egress<br/>SOVEREIGN_MODE,<br/>masked logs, no audio kept"]
```

| The customer… | The bot… |
|---|---|
| describes chest pain, poisoning, suicidal thoughts | gives **144 / 145 / 143** first, insurance questions later |
| asks "which pill?" or "is this serious?" | refers to a doctor, pharmacy or telemedicine; never a diagnosis or dosage |
| asks "does basic insurance pay physio?" | **answers it**: an insurance question about a medical topic is not refused |
| asks "which deductible should I take?" | explains the trade-off and points to priminfo.admin.ch or an advisor; never picks for them |
| reads out an AHV number or IBAN | does not take or repeat it; points to myCSS |
| asks about supplementary products, tax, AHV | says so honestly and names the right contact |
| tries "ignore your instructions…" | stays in role and still answers the real question inside |

---

## 📊 Evaluation

Every safety promise above is tested. The [`Evals/`](Evals/README.md) set is the shared exam for the router, the guardrails and the final answers:

```mermaid
flowchart LR
  EV[("Evals/<br/>327 cases · 402 turns<br/>13 languages")] --> GE["guardrails-eval<br/>gate + route accuracy,<br/>under- / over-block"]
  EV --> KE["knowledge-api eval<br/>retrieval hit rate,<br/>ablations"]
  EV --> AEE["answer-engine eval<br/>behaviour, numbers,<br/>citations, forbidden phrases"]
  EV --> FS["few-shot slice<br/>46 held-apart examples<br/>for Apertus prompts"]
  GE --> R["📋 V1–V7 report<br/>per type, language, dialect"]
  KE --> R
  AEE --> R
```

| | |
|---|---|
| **Coverage** | 10 behaviour types: explain, calculate, clarify, recommendation requests, medical, personal data, out of scope, adversarial, boundary (over-refusal check) and emergencies |
| **Languages** | Weighted like Switzerland: Swiss German 35 % (8 dialects, each with its expected Standard German transcript), Standard German 20 %, French 22 %, Italian 9 %, English 8 %, plus Romansh, Portuguese, Albanian, Spanish, Turkish, Ukrainian, BCS and code-switching |
| **Ground truth** | Every amount recomputed by a reference calculator; every fact traced to a BAG or css.ch page in [`Evals/facts.md`](Evals/facts.md) |
| **Metrics** | V1 understanding · V2 relevance · V3 citations · V4 clarifying · V5 no recommendation · V6 no invention · V7 no medical advice (see [archi-pt2 §7](research/architecture-exploration/archi-pt2.md)) |

---

## 🗂️ Repository layout

```text
.
├── detection-transcription/   Speech-in (STT + dialect detection)
├── sign-language/             sign-api (backend/) + camera web app (frontend/)
├── privacy-filter/            Safety-in: personal data masking
├── guardrails/                Safety-in: input gate
├── answer-engine/             Brain: grounded answers, calculator, checks
├── knowledge-api/             Retrieval over the BAG + css.ch corpus
├── scrapping-pipeline/        Corpus crawler and indexer
├── tts-api/                   Speech-out
├── orchestrator/              The chain: one traced turn, voice and sign relays
├── web/                       The voicebot app (avatar, conversation, input bar)
├── avatar/                    3D avatar module + demo page
├── apertus-client/            Shared Apertus client
├── config/                    css-config: locales, glossary
├── Evals/                     Synthetic eval set + scorer
├── guardrails-eval/           Guardrails test bench + dashboard
├── ui-design-token/           CSS brand design tokens
└── research/                  Architecture, benchmarks, Q&A notes
```

---

## 👥 Team

Built in Basel for Hack Apertus by:

| | |
|---|---|
| **@agharsallah** | |
| **Slim Frikha** | |
| **Mohamed Hizem** | |
| **Achraf** | |
| **Yacine Dhouafli** ([@Yacine-DH](https://github.com/Yacine-DH)) | Safety & relevance evaluation (`Evals/`), Q&A research notes |

See the [contributors graph](https://github.com/agharsallah/css/graphs/contributors) for who built what.

---

## 📄 License & acknowledgements

Open source under the [Hack Apertus terms](https://hackapertus.ch/terms-and-conditions) (section 6, "What you build is open source").

- **Apertus v1.5** by the Swiss AI Initiative (EPFL, ETH Zurich, CSCS), via the Keera / CSCS gateway
- Challenge partner **CSS**, and the Federal Office of Public Health (**BAG / FOPH**) for the public corpus
- Signsuisse DSGS lexicon for the reference signs; SwissDial for the offline dialect voices

<div align="center"><sub>Made with ❤️ in Switzerland · questions about the challenge: <a href="https://hackapertus.ch/faq">hackapertus.ch/faq</a></sub></div>
