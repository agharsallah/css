# Testing TTS for Swiss German dialects

Generates typical bot answers in Basel, Bern, Wallis and Luzern dialect with each TTS system and checks how understandable they are. Results: [REPORT.md](REPORT.md).

## Files

| File | Purpose |
|---|---|
| `sentences.json` | 5 bot answers: Standard German meaning, draft dialect text for bs/be/vs/lu, key terms |
| `synth.py` | synthesizes every sentence × dialect × system into a run folder |
| `evaluate.py` | round-trip transcription with whisper-large-v3, metrics, report, blind listening sheet |
| `env.py` | loads `.env` (`HF_API_KEY`, `ELEVENLABS_*`) |
| `voices/` | cached Piper voices (git-ignored, about 240 MB) |

## Run it

```bash
cp .env.example .env            # fill in HF_API_KEY, optionally ELEVENLABS_API_KEY
uv run python synth.py          # new run: piper, piper-lex, elevenlabs-v2/v3/v4 (if key set)
uv run python evaluate.py       # latest run
uv run python synth.py --only elevenlabs-v4 --run runs/<ts>   # add a system to an existing run
```

## Traceability (per run in `runs/<UTC timestamp>/`)

| File | Content |
|---|---|
| `manifest.json` | git commit and dirty flag, every command, HF revision and SHA-256 of each Piper voice, lexicon, ElevenLabs model and voice, checksum of `sentences.json` |
| `audio/<system>/<dialect>/<sentence>.wav` | generated audio |
| `synth.json` | input text, synthesis time and audio length per clip |
| `asr.json` | round-trip transcripts (cached) |
| `metrics.json`, `report.md` | scores and all transcripts |
| `listening/`, `listening_test.csv`, `listening_key.json` | blind native-speaker test and its answer key |
| `run.log` | console output |

## Data note

Only synthetic bot sentences are sent out: to HF for the round-trip transcription, and to ElevenLabs if enabled. Piper runs locally.
