# Testing STT on the CSS test clips

Benchmarks speech-to-text models on the 10 clips in [../input-data/data](../input-data/data): 8 Swiss German (Basel, Bern, Wallis, Innerschweiz) and 2 French. Models run remotely on Hugging Face, so no weights are downloaded.

## Models

| Key | Model | How it runs | Licence |
|---|---|---|---|
| whisper-large-v3 | [openai/whisper-large-v3](https://huggingface.co/openai/whisper-large-v3) | serverless (hf-inference) | Apache-2.0 |
| whisper-large-v3-turbo | [openai/whisper-large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo) | serverless (hf-inference) | MIT |
| flurin17-whisper-turbo-sg | [Flurin17/whisper-large-v3-turbo-swiss-german](https://huggingface.co/Flurin17/whisper-large-v3-turbo-swiss-german) | Inference Endpoint | CC-BY-NC-4.0 |
| flix-swissgerman-full | [Flix-AI/flix-swissgerman-full](https://huggingface.co/Flix-AI/flix-swissgerman-full) | Inference Endpoint | Apache-2.0 |
| matildecs-whisper-large-stt4sg | [matildecs/whisper-large-stt4sg](https://huggingface.co/matildecs/whisper-large-stt4sg) | Inference Endpoint | Apache-2.0 |
| flurin17-cohere-transcribe-sg | [Flurin17/cohere-transcribe-swiss-german](https://huggingface.co/Flurin17/cohere-transcribe-swiss-german) | Inference Endpoint (may need a custom image) | CC-BY-NC-4.0 |

The CC-BY-NC-4.0 models are fine for this benchmark but not for commercial use. `nizarmichaud/whisper-large-v3-turbo-swissgerman` was dropped because its repo has no weights.

## Method

- The language is given per clip (`de` or `fr`), as if the UI or a language-ID step had set it. Whisper is told to transcribe, not translate.
- Swiss German clips are scored against the Standard German wording in `data_description.md`. That is what these models output. The speakers paraphrased somewhat, so WER also counts correct paraphrases as errors.
- Metrics: WER and CER after normalization (NFC, lowercase, ß→ss, `1’000`→`1000`, punctuation removed), plus key-term recall, the share of the words the bot needs (Franchise, Selbstbehalt, 300, …) that appear in the transcript.
- With 8 Swiss German clips, gaps of a few points are noise. Read the transcripts in `report.md` too.

## Run it

```bash
hf auth login                                  # or: export HF_TOKEN=...
uv run python run.py --only whisper-large-v3   # serverless baselines, no endpoint needed

uv run python endpoints.py deploy              # fine-tunes: costs money, scale-to-zero after 15 min
uv run python endpoints.py status              # prints the export lines once endpoints are running
uv run python run.py --run runs/<timestamp>    # add the fine-tunes to the same run
uv run python evaluate.py                      # report for the latest run
uv run python endpoints.py delete              # stop paying
```

## Traceability

| File | What it records |
|---|---|
| `runs/<UTC timestamp>/manifest.json` | git commit and dirty flag, command, Python and library versions, HF commit sha of every model, endpoint URLs, request parameters, SHA-256 of each audio file and of `references.json`. Re-invoking with `--run` appends a `resumed` entry. |
| `runs/<ts>/raw/<model>.json` | every transcript, time per clip, whether the language could be forced |
| `runs/<ts>/run.log` | console output |
| `runs/<ts>/report.md`, `metrics.json` | scores, per-clip WER, all transcripts next to the reference, model revisions |
| `runs/INDEX.md` | one line per evaluated run |
| `endpoints.log.jsonl` | every deploy, status and delete, with model revision and hardware |
| `references.json` | the reference texts and key terms. Changing it changes its checksum in later manifests. |

## Data note

The audio is sent to Hugging Face, or to the provider it routes serverless calls to. The clips are recordings of real speakers with recorded consent. Check that the consent covers processing by a third party before running.
