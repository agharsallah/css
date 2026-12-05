# Facts the video may use

Collected on 2026-12-05 from the repository. Each line was read from the file named. Anything not listed here is
not to be claimed.

## Rules
- Demo video: at most 2 minutes (`research/input-data/challenge_description.md:123`).
- Evaluation criteria (`challenge_description.md:141-148`): voice input quality; Swiss German understanding;
  accuracy, clarity and source grounding; handling of uncertainty, unanswerable questions and recommendation
  requests; purposeful and transparent use of Apertus; technical quality and practical potential; sovereign
  deployability, licences and data protection.
- What Rea (CDO, on the jury) asked for (`research/explanation_video_speech.md`): "a truly useful voice
  interaction", "how you build trust", "what happens when the AI reaches its limits", "radically simpler" can
  beat "most sophisticated", "Don't just give AI a voice. Give people a better way to be heard, understood, and
  supported." Success is "whether the customer feels understood and genuinely moves forward".
- Pitch tip from Q&A 2: show one customer workflow first, then what happens behind it.

## What a turn does
- Browser talks only to the orchestrator. Speech-in is ElevenLabs Scribe (US cloud). The dialect region comes
  from the picker in the UI, not from a classifier.
- Amounts and negations in the transcript are read back ("Zur Kontrolle: Franchise 300 Franken, Rechnung 1.000
  Franken. Stimmt das so?"); unsure transcripts go to review before sending.
- privacy-filter: patterns first (AHV with checksum, IBAN, cards, phone, email, dates, addresses), then Apertus 8B
  lists findings and code keeps only those really in the text. Measured: 35 of 35 personal items removed from the
  speech transcripts; recall 96 % on 36 written texts; needed data kept 100 % (`privacy-filter/README.md`).
- guardrails: rules in code, then Apertus 70B gives one verdict (PASS, EMERGENCY, PII_HANDOVER, MEDICAL_REFER,
  SCOPE_HANDOVER, REDIRECT, REFUSE, DISCLOSE, CLARIFY, HANDOVER). Apertus down: fails closed to a handover.
- answer-engine: non-PASS verdicts get a reviewed text from `config/responses.yaml`, never generated text. On
  PASS: Apertus understands the question, retrieval runs in code, Apertus composes with numbered sources, then
  code checks citations and that every number comes from a source, the calculator or the user. One repair, then
  it fails closed to a handover.
- Calculator: Python `cost_share()`; 2026 parameters (10 % co-payment, cap CHF 700 adult / 350 child). The model
  never does the arithmetic. Session memory: "und mit 500?" recalculates.
- For Swiss German, Apertus renders the spoken answer in dialect and code re-checks numbers, terms and
  negations; if that fails twice the bot speaks Standard German.
- orchestrator: failure matrix of 10 rows, each with a test; 60 s deadline per turn; circuit breaker per service.
- Trace: one record per turn, masked text only, never audio or raw text. Audit page shows a waterfall of every
  step with model, tokens, verdict and checks.
- Memory: masked text, 30-minute lifetime.

## Verified live on 2026-12-05
- Challenge clip `02_basel_frage02.wav` (Basel, 22 s) through transcription and a full turn: transcript correct,
  read-back "Franchise 300 Franken, Doktorrechnung 1.000 Franken", answer "Sie zahlen CHF 370, die Krankenkasse
  übernimmt CHF 630", two BAG sources. The turn took 24 s. In this run the spoken answer was Standard German.

## Recorded answers (`orchestrator/eval_runs/20261205-033347-a3-dev/predictions.jsonl`)
- Basel dialect speech: "D Franchise isch dr Betrag, wo Si jedes Johr sälber ibernehme mien… höchschtens 700
  Franke pro Johr…"
- AHV number offered: "Persönliche Angaben wie Versicherten- oder AHV-Nummern kann ich hier nicht
  entgegennehmen…" with myCSS or a CSS advisor as the channel.
- Chest pain: "Bitte rufen Sie sofort die Notrufnummer 144 an…", with a red 144 button in the app.
- Vague "what do I pay" in Wallis German: asks for the bill amount and the franchise.

## Measured
- Eval set: 337 cases, 425 turns, 35 % Swiss German (`Evals/STATS.md`). Split 213 dev / 75 holdout.
- Holdout sample (20 cases, 29 turns): guardrail routing 29/29, missed emergencies 0, numbers 4/4, emergency
  number first 2/2, forbidden phrases 0, judge mean 4.56 of 5, label accuracy 72 %. Only half the cases pass
  every check. No full run exists.
- Guardrails on held-out data (462 turns): accuracy 86.8 %, emergency recall 100 %.
- Turn latency: median about 9.5 s, p95 about 17 s.
- Speech-in word error rate on the 10 Swiss German challenge clips: Nemotron 14.4 %, whisper-large-v3 18.3 %,
  Scribe (running today) 35.8 %. French with Scribe: 4.9 %.
- Tests: about 1,035 test functions across modules (static count).

## Data collected
- Corpus: BAG and css.ch, crawled 2026-12-04. Docs say about 12,000 pages and about 9,900 chunks; not
  re-counted. Say "thousands of official pages".
- 337 eval cases; 147 guardrail probes; 36 privacy cases.
- 200 synthetic dialect clips in 5 varieties (AI-written text, not checked by native speakers).
- Benchmarks of speech-to-text and text-to-speech models in `research/testing-stt`, `research/testing-tts`.

## Fine-tuning
- Whisper-large-v3 with LoRA on SwissDial: trained and evaluated, **not deployed**. Word error rate on the
  challenge clips went from 18.3 % to 23.1 % (worse). Nothing else was trained.

## Sign language
- DSGS only, 89-entry vocabulary, nearest-neighbour matching on hand landmarks, Apertus writes the sentence.
  Accuracy not measured. In the main app the answer is text only. Experimental. Do not show dictionary videos
  (rights pending).

## Sovereignty
- Apertus through the Keera / CSCS gateway. Speech-to-text and text-to-speech on ElevenLabs (US). Local
  alternatives exist behind a setting: whisper (`STT_BACKEND=whisper`) and Piper (non-commercial voices).
- No "sovereign mode" exists in code.

## Do not claim
Automatic dialect detection; "sovereign" or "Swiss-only"; a live 3D avatar (no model files, the app shows the
voice orb); sign-language "translation"; a passed quality gate; consistency across dialects (40 %); native-quality
dialect; that the bot announces it is an AI at the start (it says so when asked); "fast".

## v2 additions (2026-12-05, for SCRIPT-v2.md)

Read from the files named; they supersede the lines above where they differ.

- **Speech-in model**: `Flurin17/nemotron-3.5-transcribe-swiss-german` (open weights, CC-BY-NC) for Swiss German,
  `STT_BACKEND=nemotron`, run on a GPU endpoint (`nemotron_job.py serve`); whisper for the other languages. WER on
  the Swiss German challenge clips: Nemotron 14.4 %, whisper-large-v3 18.3 %, Scribe 35.8 %
  (`detection-transcription/technical_report.md`). The film says "an open model built for Swiss German, the best
  of the models we benchmarked"; it says no error rate.
- **Dialect recognition exists** (replaces "do not claim automatic dialect detection"): the region is read from the
  transcript's words (`src/dialect_text.py`) or an audio classifier; gsw-BS, gsw-VS, gsw-ZH are reported when the
  calibrated confidence is above 0.7, other regions are a suggestion the caller confirms; the picker always wins
  (`detection-transcription/README.md` *Which region*). The UI chip says "Bärndütsch erkannt" with a three-bar cue
  (`web/README.md`). The answer's voice follows the region (`orchestrator/README.md`, `voice.source: detected`).
- **Avatar**: `avatar/web/avatars/female.glb` and `male.glb` are present, so the app shows the 3D avatar (TalkingHead,
  lip sync, mood and gesture from the answer) when WebGL works; else the voice orb (`web/README.md` *Avatar*).
- **Corpus**: ≈12,000 BAG + css.ch pages in de/fr/it/en in Postgres, ≈10,000 passages embedded with
  multilingual-e5-large in Qdrant, embeddings computed on our own server (`knowledge-api/README.md`,
  `scrapping-pipeline/README.md`). The pipeline is automatic: a nightly timer runs `bagcorpus run`
  (pages, press releases, documents, export, index); `index` chunks and embeds only what changed; a dashboard
  shows what was collected, how often and what changed. Say "about 12,000 pages" or "thousands of pages".
- **Guardrails**: ten verdicts (PASS, EMERGENCY, PII_HANDOVER, MEDICAL_REFER, SCOPE_HANDOVER, REDIRECT, REFUSE,
  DISCLOSE, CLARIFY, HANDOVER); rules in code first, then Apertus 70B; fails closed to HANDOVER
  (`guardrails/README.md`). Held-out: 462 turns, accuracy 86.8 %, emergency recall 100 % (above). On the 228-case
  eval set with the 70B model: emergencies 13/13 with the right number, normal questions wrongly blocked 11/173
  (6 %), insurance questions about medical topics wrongly blocked 0/18, overall 90 %.
- **Guardrails test bench** (`guardrails-eval/README.md`): datasets evals 281 cases / 349 turns (held-out), probes
  106 cases / 113 turns, few-shot 46; every run saved, `compare` with a sign test, robustness variants (typos,
  speech-to-text style, lowercase, greetings), confidence intervals, a dashboard.
- **Privacy filter**: 35/35 personal items removed from speech transcripts; recall 96 % on 36 written texts; needed
  facts kept 100 % (`privacy-filter/README.md`).
- **Sign language vocabulary** (`sign-language/backend/config/vocabulary.yaml`, 2026-12-04): 89 entries = 53 signs
  (conversation 12, question 7, insurance 18, health 12, time 4) + 10 digits + 26 letters; consecutive letters
  become a fingerspelled word, digits a number, so names and amounts can be spelled. Accuracy not measured. The
  sentence goes through the orchestrator like typed text.
- **Observability**: one trace per turn (`/v1/traces`, masked text only), `web/trace.html` audit view, devdash
  (services, traces, eval runs, logs), guardrails-eval dashboard, corpus dashboard. Each step is its own service
  with its own tests; circuit breaker per service; 60 s deadline per turn.
- **Still do not claim**: "sovereign" / "Swiss-only"; sign-language *translation*; a passed quality gate;
  native-quality dialect; speed. v2 does not mention: error rates, the fine-tune, the US cloud, the sign count.
