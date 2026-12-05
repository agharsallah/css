# Hack Apertus Basel — Challenge Partner: CSS

`team name`

Template repository for [Hack Apertus](https://hackapertus.ch/) submissions.
Every project keeps the same layout, so organizers and judges find the same
things in the same place.

Submissions must use the v1.5 Apertus model family.
The submission must comply with the [HackApertus T&C](https://hackapertus.ch/terms-and-conditions) and the [model and challenge requirements](https://hackapertus.notion.site/basel-challenges-model-requirements)

## 🎯 The Challenge

Voicebot for Swiss Health Insurance Customers

The voicebot that helps customers understand the Swiss health insurance system, with sources and clarifying questions.

## 🔧 Resources & Tools

Check our resources & tools page for detailed information:
[Resources & Tools](https://hackapertus.notion.site/basel-resources-tools)

| Models           | URL                                      |
|------------------|------------------------------------------|
| Apertus v1.5 8B  | [huggingface.co/swiss-ai/Apertus-v1.5-8B](https://huggingface.co/swiss-ai/Apertus-v1.5-8B)  |
| Apertus v1.5 70B | [huggingface.co/swiss-ai/Apertus-v1.5-70B](https://huggingface.co/swiss-ai/Apertus-v1.5-70B) |

## The structure

Keep the files and directories as shown below — don't rename or move them.

| Path | What it is |
| --- | --- |
| `README.md` | The submission requirements |
| `technical_report.md` | The deeper write-up: architecture, evaluation, limitations |
| `challenge_description.md` | Complete Challenge description incl. deliverables 
| `LICENSE` | Apache-2.0 |
| `src/` | Your code |

## Environment

- Include instructions for running the project in your technical report.
- Use the following environment variables:
```
LLM_NAME — name and version of the model
LLM_BASE_URL — endpoint base URL
LLM_API_KEY — your API key
```

## Speech-in engine (this module)

`STT_BACKEND` picks the engine (`.env.example`): `scribe` (default: ElevenLabs Scribe transcribes, local whisper
does language and dialect ID), `scribe-only` (ElevenLabs Scribe for transcription **and** language ID, no local
model: for a laptop; the dialect region comes from the UI picker, else `gsw`; ElevenLabs down = 503), `whisper`,
`nemotron`. Details, run and test commands: [technical_report.md](technical_report.md) (*Choosing the transcription
engine*, *Reproducibility*).

### Dialect classifier (laptop, optional)

In `scribe-only` Speech-in can also guess the Swiss German region on the laptop: a small trained head (logistic
regression, `models/dialect_classifier_<encoder>.npz` + its training card `.md`) on the pooled encoder of
`Systran/faster-whisper-small` (CTranslate2 int8 on CPU, 4 threads, the first 10 s of the clip without padding to
30 s: **64 ms for 5 s of audio, 118 ms for 9 s** on an M-series laptop). It runs in a thread **at the same time as
the Scribe call** (it waits at most `DIALECT_WAIT_S` = 3 s after Scribe), so it adds no latency to a request.

- **No head file = today's behaviour**: nothing is downloaded, Swiss German is `gsw` (region unknown) and only the
  UI picker sets a region. **No head is committed yet**: training data needs a signed licence (below).
- With a head, the encoder weights (~486 MB) are downloaded from Hugging Face on first start, in the background
  (health: `dialect_status` `loading` → `ready`; `scripts/speech-in.sh` adds faster-whisper only then).
- The response says where the region came from: `dialect.source` = `picker` (the UI, always wins; no encoder call),
  `classifier`, `language` (French, Italian…), or `none` (Swiss German, region unknown). `use_for_voice` is true
  only for a confident (> 0.7, the existing `DIALECT_MIN_CONF`) guess of a **validated region**; then
  `dialect.confirm` is true (the UI may ask "Basel erkannt – stimmt das?"). `dialect.classifier` always carries the
  raw guess `{locale, confidence, region_validated}`, also when it is not used. `timings_ms` = `{stt, dialect}`.
- **Validation gate (unchanged thresholds)**: speaker-grouped 5-fold CV with a cross-fitted temperature; the head is
  validated when every region has ≥ 5 speakers and ≥ 90% of held-out predictions above 0.7 are right. A region is
  usable only if it also has ≥ 20 confident held-out predictions (fewer is reported, not enforced). The card lists
  per-region precision/recall, the confusion matrix and calibration (ECE, reliability bins). The CSS clips and the
  synthetic evals50/themed clips are never trained on; `check` scores them separately (synthetic = indicative).

Train (CPU, ~15–20 min for STT4SG-350's ~12.6k clips at 40 per speaker; embeddings cached in `work/`):

```bash
python src/finetune/manifest.py tsv --index <stt4sg-350>/train.tsv --audio-dir <stt4sg-350>/clips \
    --dialect-col <its region column> --speaker-col <its speaker column> --source stt4sg --out work/dialect.jsonl
python src/dialect_id.py train work/dialect.jsonl --encoder whisper-small --per-speaker 40 \
    --data-note "STT4SG-350 v1, train split"            # writes models/dialect_classifier_whisper-small.npz + .md
python src/dialect_id.py check data --encoder whisper-small   # unseen: the CSS clips (never trained on)
python src/dialect_id.py bench --encoder whisper-small --wav data/<clip>.wav --seconds 5
```

Settings: `DIALECT_CLASSIFIER=off` (never load it), `DIALECT_ENCODER` (`whisper-tiny` | `whisper-base` |
`whisper-small`, default), `DIALECT_HEAD` (another head file), `DIALECT_CPU_THREADS` (default 4).

## 📦 Submission Requirements & Deliverables

The submission must:
1. follow the template repo and include all prerequisite files and definitions
2. run end-to-end when judges try to run it

### Git repo (URL)
- Create your repo from this template (**Use this template**).
- Keep the layout as it is: don't rename or move its files.
- Set the repo to PUBLIC (Settings --> Collaborators --> Manage Visibility)
- Submit the URL of YOUR Git repo.

### Technical Report (pdf)
- Update [technical_report.md](technical_report.md) in this repository with all the details for your submission.
- Upload a pdf of your technical report to the root of the repo, named as `TeamName_Report.pdf`.
- Format: pdf, max. 6 pages w/o references
- Submit the pdf of the technical report.

### Demo video (URL)
- Max. 2 min demo video of your prototype
- Add the link to the **Demo** field at the top of [technical_report.md](technical_report.md)
- Submit the URL of the video.

### Pitch deck (pdf)
- Max. 10 slides

## Getting started

1. Click **Use this template** to create your own repository.

## License

All Hack Apertus projects are open-sourced. Please check our Terms & Conditions for specific licensing details (6. What you build is open source): https://hackapertus.ch/terms-and-conditions

## Support

### FAQ
💡 https://hackapertus.ch/faq

### Contact

💬 In case you have questions, join the conversation on Discord. Alternatively, send an email to “hello@hackapertus.ch”.
