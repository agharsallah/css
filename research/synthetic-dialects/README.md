# Synthetic dialect clips for STT accuracy

We only have 10 real test clips, 2 per variety, which is too few to tell whether an STT change helps.
This module builds a larger themed set with ElevenLabs: 10 specialist customer questions, asked in all five
varieties (Basel, Bern, Wallis, Innerschweiz, Romandie/French), each with a male and a female voice: 100 clips.
We use it to measure STT and to try fixes.

The questions are the kind only the insurer's customer service can answer: submitting a bill, reading the
Leistungsabrechnung, the hospital daily contribution, children, accidents, dentist, family doctor model, premium
reduction, changing the Franchise, emergencies abroad. On purpose, none overlaps the 10 official test questions in
[data_description.md](../input-data/data/data_description.md). Each dialect text uses its own regional words where
they fit (Ätti, Meitschi, Chnöi / Chnii / Chnü …). Most questions contain amounts, because numbers are where STT
fails: Whisper turbo turned "300 Franken" into "3,5 Franken" in [testing-stt](../testing-stt/REPORT.md).

## Pipeline

| Step | Script | Output |
|---|---|---|
| 1. Texts | [dataset.json](dataset.json) | Per clip: Standard German/French `reference` (scored against) and dialect `tts_text` (what the voice reads, numbers as words) |
| 2. Voices | `voices.py search`, then edit [voices.json](voices.json) | 2–3 ElevenLabs voices per dialect |
| 3. Audio | `generate.py` | `audio/<id>.wav` (16 kHz mono) and `audio/manifest.json` |
| 4. STT | `transcribe.py` | `runs/<ts>/raw/<engine>.json` |
| 5. Fixes | `correct.py` (Apertus clean-up), more to come | `runs/<ts>/raw/<engine>+llm.json` |
| 6. Score | `evaluate.py` | `runs/<ts>/report.md`, `metrics.json`, `runs/INDEX.md` |

## Run it

If the repo is in a OneDrive folder, `uv sync` fails with "incompatible hardlinks". Run
`$env:UV_LINK_MODE = "copy"` first.

```powershell
cd research/synthetic-dialects
copy .env.example .env        # then fill in the keys
uv run python voices.py search                  # pick voices, paste ids into voices.json
uv run python generate.py --dry-run             # shows the cost in characters (about 12k for all 50)
uv run python generate.py --pilot               # 1 clip per dialect: listen before going on
uv run python generate.py                       # the rest
uv run python transcribe.py --set all           # Whisper large-v3 on synthetic + real clips
uv run python transcribe.py --run runs/<ts> --engine scribe
uv run python correct.py --run runs/<ts>
uv run python evaluate.py --run runs/<ts>
```

## ElevenLabs MCP

[.mcp.json](../../.mcp.json) at the repo root registers the official `elevenlabs-mcp` server for Claude Code.
It reads `ELEVENLABS_API_KEY` from your environment, so the key never goes into the repo. Use it from chat to
search voices, listen and try settings. Use the scripts for the real dataset, because they are reproducible.
Files the MCP writes go to `mcp-output/` (gitignored).

## How we raise accuracy

The order matters: cheap levers first, and every change is judged on the **real** clips too.

1. **Measure.** Whisper large-v3 baseline on all 50 synthetic clips plus the 10 real ones. Per-dialect WER and
   "numbers right" show where it breaks.
2. **Engine choice.** Add ElevenLabs Scribe and the Swiss German fine-tunes from testing-stt, and compare per dialect.
3. **LLM clean-up** (`correct.py`). Apertus fixes insurance terms (Franchise, Selbstbehalt, Versichertennummer)
   with a glossary, and must not change numbers.
4. **Number guard (next).** Check spoken amounts against plausible values, e.g. a Franchise must be one of
   300/500/1'000/1'500/2'000/2'500. An amount outside that makes the bot ask back instead of calculating.
5. **Fine-tuning (only if time allows).** Fine-tune Whisper on synthetic and real dialect data. TTS voices are
   cleaner than real callers, so a model trained only on them can overfit to them. Train only if the real clips
   improve.

## Caveats

- **Dialect quality.** ElevenLabs has no switch for Bernese or Walliser German. What you hear depends on the
  dialect spelling in `tts_text` and on the voice. Run the pilot and listen. If a voice sounds like Standard
  German reading Swiss spelling, try another voice or `eleven_v3` in voices.json.
- **Texts not checked.** Claude drafted the dialect texts and no native speaker has checked them
  (`"reviewed": false`). Corrections from a speaker are welcome.
- **Real recordings.** They are recordings of real people. `transcribe.py` sends them to ElevenLabs only with
  `--real-to-elevenlabs`.
- **Audio is in git.** The 100 WAVs (about 38 MB) are committed so the team can listen without an ElevenLabs key.
  `audio/manifest.json` records voice, model, seed and text hash of each clip. Avoid committing more audio runs:
  the repo already holds about 95 MB of WAVs.
