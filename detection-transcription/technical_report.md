# Technical report — `project name`, `team name`

A deeper write-up than the README: what you built, how it works, and what the
numbers say.

- **Challenge partner:** CSS
- **Challenge:** Voicebot for Swiss Health Insurance Customers
- **Event:** On-site Basel
- **Team:** `team name` — `member`, `member`, `member`
- **Demo:** `link to video`

## 1. Summary

The problem, your approach, and the headline result in one paragraph.

## 2. Architecture

Components, data flow, and where each one runs. Put diagrams in `docs/` and
reference them here.

### Speech-in (`src/speech_in.py`)

Two models. `openai/whisper-large-v3` runs locally through its CTranslate2 copy
(`Systran/faster-whisper-large-v3`). One encoder pass over the first 30 s gives both the
language (Germanic look-alikes such as `lb`/`nl` fold into `de`) and a pooled embedding for
dialect ID (`src/dialect_id.py`, nearest prototype over gsw-BS / gsw-BE / gsw-VS / gsw-LU, the repo-wide
codes from `config/locales.yaml`). Swiss German is
then transcribed by `Flurin17/nemotron-3.5-transcribe-swiss-german` on a private GPU endpoint
(see below). French, Italian and English are transcribed by whisper with an insurance-term
prompt, and whisper also takes over Swiss German when the endpoint is down. A dialect chosen
in the UI picker overrides the classifier.

`src/server.py` serves it to the orchestrator (sequence diagram steps 3 and 4).
`POST /v1/speech-in` takes the audio (any format a browser records, max 60 s) as multipart
field `audio`, with optional `lang`, `dialect` (the UI picker) and `trace_id`. It returns the
text the orchestrator shows as "Did I understand you correctly?" (step 5). The orchestrator
sends the confirmed or edited text to Safety-in (step 6).

```json
{"trace_id": "fb6976fb", "text": "Ich würde gerne prüfen, ...", "language": "de", "locale": "gsw-BS",
 "dialect": {"locale": "gsw-BS", "label": "Basel", "id": "Basel-gsw-BS", "confidence": 1.0, "source": "classifier",
             "use_for_voice": true},
 "stt": {"model": "openai/whisper-large-v3", "confidence": 0.818, "language_confidence": 0.991, "duration_s": 22.3},
 "needs_confirmation": false}
```

Two safeguards for step 5 (`src/confirm.py`, rule-based, so they cannot invent content):

- **Word confidence.** Each word carries whisper's probability. Words under 0.5 are marked
  `low`, under 0.7 `check`, and the UI highlights them. On the test clips, p < 0.5 marks 5% of
  words, and about half of those are real errors, including the words around the "nicht"
  whisper dropped in Basel clip 01. If 10% or more of the words are `low`,
  `needs_confirmation` is set.
- **Read-back.** Every amount, with the term it belongs to, and every negation, quoted in its
  clause, goes into one question in the caller's language, e.g. "Zur Kontrolle: Franchise 300
  Franken, Doktorrechnung 1000 Franken. Stimmt das so?". An unsure amount or negation also sets
  `needs_confirmation`. On the test set, exactly the two Basel clips, the ones with
  meaning-relevant errors, are flagged.
- **Limit.** A negation whisper dropped completely cannot be read back. Only the
  low-confidence words around it show it.

Whisper-only results on the 10 test clips (`python src/speech_in.py --eval`, `wer_results_speech_in.json`):
language ID 10/10, WER 15.8% overall (Swiss German 18.3%, French 6.9%), and dialect ID 8/8 on
the Swiss German clips, scored leave-one-out. The test set has one speaker per dialect, so the
dialect score mostly measures speaker similarity. Enroll several speakers per region
(`python src/dialect_id.py fit <wavs>`) before relying on it. Until then, `use_for_voice` only
turns on above 0.7 confidence, and the UI picker remains the reliable source.

Comparison on the same clips and scoring. None of the whisper fine-tunes beat the base model by
enough to justify a second whisper; Nemotron does.

| Model | WER all | Swiss DE | French |
|---|---:|---:|---:|
| **Speech-in: Nemotron for Swiss DE + whisper for FR** | – | **14.4%** | **6.9%** |
| openai/whisper-large-v3 alone (fallback) | 15.8% | 18.3% | **6.9%** |
| Flix-AI/flix-swissgerman-full | 14.9% | 17.2% | 6.9% |
| Router: gcoli for DE + base for FR (two models) | 16.2% | 18.9% | 6.9% |
| gcoli/whisper-large-v3-swiss-german-mit | 18.3% | 20.0% | 12.5% |
| apexAI-Switzerland/whisper-large-v3-swissgerman | 19.8% | 21.7% | 13.5% |

Flix is about 1 point better on Swiss German but would add a second 3 GB model for little gain.
Nemotron is 4 points better, so it takes Swiss German and whisper keeps everything else.

### Swiss German transcription: Nemotron (`src/nemotron_job.py`)

[Flurin17/nemotron-3.5-transcribe-swiss-german](https://huggingface.co/Flurin17/nemotron-3.5-transcribe-swiss-german)
reports 17.4% WER on ASGDTS (5,750 clips, 17 dialect regions), against 24.0% for whisper-large-v3.
On the 8 CSS Swiss German clips (`results/nemotron_css.json`) it scores **14.4% WER against
18.3%** for whisper: Basel 12.5 vs 25.0, Bern 17.0 vs 17.0, Innerschweiz 13.2 vs 15.8, Wallis
14.7 vs 13.3. It also keeps the "nicht" whisper drops in Basel clip 01.

It is a 30B mixture-of-experts speech LLM (about 4B active per token) that needs an 80 GB+ GPU with
vLLM and the NeMo Speech plugin, so it runs as a Hugging Face Job (`eval` once, `serve` as a private
endpoint). It is the default for Swiss German; `STT_DE_BACKEND=whisper` turns it off. It
translates French into German, so whisper-large-v3 keeps language ID, dialect ID and the other
languages, and takes over automatically when the endpoint is down (the response's `stt.model`
then says "Nemotron unavailable"). Word confidences come from its token log-probabilities, so
the step-5 safeguards keep working. It returns no word timestamps, so click-to-play is off for
its transcripts.

```powershell
python src/nemotron_job.py serve --timeout 2h   # starts the endpoint (H200, billed while running)
python src/server.py                            # picks up the endpoint URL from work/nemotron.json
python src/nemotron_job.py stop                 # stop billing; Speech-in falls back to whisper
```

**Licence: CC-BY-NC-4.0.** Fine for this non-commercial prototype, but not deployable by CSS in
production. It also breaks the on-premise and Swiss-cloud constraint unless it is hosted on
Swiss GPUs.

### Target architecture (mandatory)

State which of the three architectures your project is deployable in, and how
it meets that constraint:

- **a) On-premise** — on the organisation's own infrastructure, under its own administration.
- **b) Air-gapped** — with no external network connection at runtime.
- **c) Sovereign Swiss cloud** — on a cloud platform operated in Switzerland, under Swiss jurisdiction, with Swiss data residency.

List any external dependencies, and separate build time from runtime.

## 3. Use of Apertus

- **Model:** `e.g. swiss-ai/Apertus-v1.5-8B`
- **How it is used:** inference | fine-tuning | evaluation | red-teaming | agents / tool use
- **Where it runs:** `local weights, hosted endpoint, ...`

Prompts, adapters, quantisation, serving stack — whatever a reader needs to
rebuild your setup.

## 4. Data

What you used, where it came from, and its licence. Flag anything personal or
non-redistributable, and keep it out of the repository (see `.gitignore`).
If data comes from human subjects or contains personal information, describe
how consent was obtained.

## 5. Limitations

Where it breaks, what you did not test, and known failure modes.

## 6. Reproducibility

What a judge needs to get your numbers back: hardware, runtime, seeds, and the
exact commit.

Speech-in (Python 3.12, NVIDIA GPU with CUDA 12; CPU works with `int8`, slower):

```bash
pip install -r requirements.txt     # from detection-transcription/; also installs ../config (css-config)
python src/speech_in.py --eval        # downloads whisper-large-v3 (~3 GB) on first run
python src/dialect_id.py fit          # optional: rebuild models/dialect_prototypes.npz
python src/speech_in.py data/02_basel_frage02.wav   # step-4 response as JSON

python src/server.py                  # http://127.0.0.1:8001
curl -F "audio=@data/02_basel_frage02.wav" http://127.0.0.1:8001/v1/speech-in
```

Decoding is deterministic (`beam_size=5`, `temperature=0`).


## License

Creative Commons Attribution 4.0 (CC-BY-4.0). All HackApertus projects are open-sourced.

## References
