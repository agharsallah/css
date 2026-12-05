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
dialect ID (`src/dialect_id.py`, see *Dialect ID* below; tags are the repo-wide codes gsw-BS / gsw-BE /
gsw-VS / gsw-LU / ... from `config/locales.yaml`). Swiss German is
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
language ID 10/10, WER 15.8% overall (Swiss German 18.3%, French 6.9%).

### Dialect ID

Recognition quality per dialect, and what the bot does where it is weaker: [DIALECT_FAIRNESS.md](DIALECT_FAIRNESS.md).

**The first version did not work on new speakers.** It compared each clip with the 10 CSS clips,
one speaker per region, and scored 8/8 leave-one-out. On 80 Bernese speakers from the Swiss
Parliaments Corpus it then answered Bern only twice and Innerschweiz 77 times, mostly with
confidence above 0.7. It had learned the speakers and microphones, not the dialects.

The current version (`src/dialect_id.py`) is a logistic-regression classifier on the same
whisper encoder embedding, so it adds no model. It is trained on many speakers per region and
scored only on held-out speakers (speaker-grouped 5-fold cross-validation, with temperature
calibration so the confidence is honest). Speech-in reports a region only if the classifier is
**validated**: each region has at least 5 speakers, and on held-out speakers at least 90% of the
predictions above 0.7 are right. Until then Swiss German is reported as `gsw` (region unknown)
with `use_for_voice: false`, and only the UI picker sets a region. The CSS clips are never used
for training, so they stay a held-out test (`python src/dialect_id.py check data`).

Training data needs many speakers per region. Open corpora on Hugging Face have one voice per
region or a single region, so the plan is STT4SG-350 (316 speakers, 7 regions, access on request).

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
endpoint). `STT_BACKEND=nemotron` uses it for Swiss German (it was the default until Scribe). It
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

### Choosing the transcription engine: `STT_BACKEND`

| `STT_BACKEND` | Transcribes | Model | Runs |
|---|---|---|---|
| `scribe` (default) | all languages | ElevenLabs Scribe, closed | ElevenLabs API (US): needs `ELEVENLABS_API_KEY` |
| `scribe-only` | all languages, and language ID | ElevenLabs Scribe, closed; **no local model** | ElevenLabs API only: for a laptop without whisper |
| `whisper` | all languages | whisper-large-v3, open weights (Apache-2.0) | here, CPU or GPU: the sovereign option |
| `nemotron` | Swiss German (whisper for the rest) | Nemotron, open weights (CC-BY-NC) | an 80 GB GPU job |

Set it in the environment or in `detection-transcription/.env` (`STT_DE_BACKEND`, the old name, still works).
With `scribe`, `whisper` and `nemotron`, whisper does language ID and dialect ID, and transcribes itself when the
engine is not configured or fails; `stt.model` in the response and `/health` say which model wrote the text.

**`STT_BACKEND=scribe-only`: no local model at all.** Nothing is downloaded or loaded (faster-whisper and
ctranslate2 need not even be installed). Scribe transcribes and identifies the language:

- Language: Scribe's `language_code` and `language_probability`. `deu`/`fra`/`ita`/`eng` map to de/fr/it/en;
  Swiss German (`gsw`, which `config/locales.yaml` knows) and the Germanic look-alikes (lb, nl, ...: the same fold as
  whisper's) count as German; any other language gets confidence 0, so `needs_confirmation` is set. When the UI
  gives `lang` or a `dialect` (the picker), Scribe is told the language and `language_confidence` is 1.0.
- Dialect region: only from the request's `dialect` hint (`source: "ui"`, `use_for_voice: true`). Without it,
  Swiss German is `gsw` (region unknown, `source: "fallback"`, confidence 0, `use_for_voice: false`), the documented
  behaviour without a validated classifier (the classifier reads whisper's encoder, so it is off).
- Word confidences, `needs_confirmation` and the read-back work from Scribe's per-word log-probabilities, as with
  the `scribe` backend.
- ElevenLabs down, refusing, or no `ELEVENLABS_API_KEY`: `POST /v1/speech-in` answers **503** (there is no local
  engine to take over); the orchestrator turns it into `speech_in_unavailable` and the UI keeps the keyboard.
  `/health` then says `status: "no_stt"` (503) when the key is missing; it reports `stt_backend`, `model`,
  `language_id` and `transcription` per language.

```bash
# from detection-transcription/: no requirements.txt (it pins CUDA wheels), just what scribe-only needs
STT_BACKEND=scribe-only SPEECH_IN_PORT=8001 uv run --no-project --python 3.12 --with av==19.0.2 \
  --with "numpy<2.6" --with starlette==1.10.0 --with uvicorn==0.55.0 --with python-multipart \
  --with-editable ../config python src/server.py
```

`STT_DEVICE` (`cuda`/`cpu`) and `STT_COMPUTE_TYPE` (e.g. `int8`) place whisper (not used by `scribe-only`). For
example, put it on the CPU when a local LLM holds the GPU ([../offline](../offline/README.md)). Recognition quality
per dialect and engine: [DIALECT_FAIRNESS.md](DIALECT_FAIRNESS.md).

**Why Scribe for the hackathon:** the audio is test data and black-box speech-to-text is allowed, so the team
works with Scribe now and keeps whisper one setting away for a sovereign deployment (`STT_BACKEND=whisper`).

### ElevenLabs Scribe (`src/scribe_client.py`)

`STT_BACKEND=scribe` uses ElevenLabs Scribe (`scribe_v1`) for every language; whisper keeps
language ID and dialect ID and takes over if Scribe fails. Scribe returns a log-probability and timestamps per
word, so step-5 highlighting works as with whisper. `python src/scribe_client.py eval` scores it on the 10 CSS
clips with the same references and normalisation as whisper and Nemotron (`results/scribe_css.json`):

| Engine | CSS Swiss German WER | Basel | Bern | Wallis | Innerschweiz | CSS French WER |
|---|---:|---:|---:|---:|---:|---:|
| Nemotron | **14.4%** | 12.5 | 17.0 | 14.7 | 13.2 | – |
| whisper-large-v3 | 18.3% | 25.0 | 17.0 | 13.3 | 15.8 | 6.9% |
| Scribe | 35.8% | 20.2 | 59.0 | 42.7 | 19.7 | **4.9%** |
| Scribe + dialect rewrite (`research/synthetic-dialects/dialect.py`) | 26.8% | 20.2 | 37.0 | 29.3 | 19.7 | – |

Scribe writes Swiss German as it is spoken ("Mini Franchise han i ja scho ereckt … übercho"), not as Standard
German, which is what the bot and the references need; Bern and Wallis suffer most. Numbers come out right
("300 Franken", "1.000 Franken"). The rule-based dialect rewrite (tuned on synthetic clips only, so the CSS clips
are unseen) closes part of the gap but not all of it. French is slightly better than whisper, on 2 clips only.
On these clips Scribe is behind on Swiss German; it is still the hackathon default (see above). The WER
normaliser now also reads "1.000" as a thousands separator, as Scribe
writes it; the whisper and Nemotron scores are unchanged by this.

**Data sent:** for this evaluation the 10 CSS recordings were uploaded to ElevenLabs (US). With
`STT_BACKEND=scribe` (the default), every user audio is; use it with test or consented audio only. The
read-back parser (`src/confirm.py`) also reads Scribe's "2.500 Franken" as 2500, not 2.5.

### Fine-tuning whisper on SwissDial: tried, not used

We fine-tuned whisper-large-v3 with LoRA (`src/finetune/`, one A100 run, about 1 hour) on SwissDial 1.1
(ETH Zürich, CC BY-NC 4.0): 15,400 clips, 18.6 h, 8 dialects, Standard German labels. The CSS clips were
never trained on. On held-out SwissDial sentences the WER dropped from 26.8% to 20.8%. On the CSS clips it
rose from 18.3% to 23.1% (`results/base.json`, `results/finetuned-swissdial.json`):

| WER | whisper-large-v3 | + LoRA on SwissDial |
|---|---:|---:|
| CSS Swiss German | **18.3%** | 23.1% |
| CSS Basel / Bern / Innerschweiz / Wallis | **25.0 / 17.0 / 15.8 / 13.3%** | 27.9 / 25.0 / 18.4 / 18.7% |
| CSS French | 6.9% | 6.9% |
| SwissDial dev (same 8 speakers, unseen sentences) | 26.8% | **20.8%** |

SwissDial has one speaker per dialect reading news sentences, labelled with the source sentence rather
than what was said. The model learned those voices and that style, not Swiss German in general. It is
the same trap as the first dialect classifier. Speech-in therefore keeps the base model. A fine-tune
needs a corpus with many speakers per region (STT4SG-350, SDS-200) to be worth trying again.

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
python src/dialect_id.py train work/dialect.jsonl   # dialect classifier (needs a multi-speaker corpus)
python src/speech_in.py data/02_basel_frage02.wav   # step-4 response as JSON

python src/server.py                  # http://127.0.0.1:8001
curl -F "audio=@data/02_basel_frage02.wav" http://127.0.0.1:8001/v1/speech-in
```

Tests (offline: whisper, the dialect classifier and Scribe's HTTP answers are faked):

```bash
uv run --no-project --python 3.12 --with faster-whisper==1.2.1 --with ctranslate2==4.9.1 --with av==19.0.2 \
  --with "numpy<2.6" --with starlette==1.10.0 --with python-multipart --with pytest --with-editable ../config \
  python -m pytest tests -q
```

Decoding is deterministic (`beam_size=5`, `temperature=0`).


## License

Creative Commons Attribution 4.0 (CC-BY-4.0). All HackApertus projects are open-sourced.

## References
