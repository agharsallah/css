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
