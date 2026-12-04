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
uv run python listen.py                         # audio/listen.html: every clip with its text
```

## Second set: 50 cases from the team's eval set

[evals50.json](evals50.json) picks 50 single-turn cases from [evals/cases](../../evals/cases), with a reason for
each. They were chosen to be unique (no variant of the 10 official test questions), specific to Swiss health
insurance, and likely in the CSS app. 10 cases each in Basel, Bern, Wallis and Luzern German and in French.
The eval set had too few good cases in Wallis, Luzern and Basel, so 7 cases from other dialects are re-voiced
(`as` and `tts` in evals50.json; dialect text not checked by a native speaker). Each case is spoken by a male
and a female voice: 100 clips in `audio/evals50/`, named `<dialect>_<case>_<m|f>.wav`, e.g.
`basel_A-016_f.wav` (the case id is the one in `evals/cases`). The text is the
case's `user` turn, and Swiss German is scored against its `std_de`. Every script takes `--data evals50`:

```powershell
uv run python generate.py --data evals50 --dry-run
uv run python generate.py --data evals50
uv run python listen.py --data evals50          # audio/evals50/listen.html
uv run python transcribe.py --data evals50 --engine scribe
uv run python evaluate.py                       # reads the dataset from the run's manifest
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
3. **Dialect → Standard German rewrite** (`dialect.py`, done). Scribe writes Swiss German as spoken
   ("Ich ha e Rächnig vo 800 Franke übercho"). A lexicon of about 300 Swiss German words plus a few spelling
   rules (-ig → -ung, Ch- → K- in Krankenkasse) turns it into Standard German. It needs no model, runs offline,
   costs nothing, and never touches numbers. It was tuned only on the `questions` set and tested on `evals50`,
   which it had not seen. Scribe word error rate on the Swiss German clips:

   | | Scribe | Scribe + dialect.py |
   |---|---:|---:|
   | questions, 80 clips (tuning set) | 33.3% | 13.0% |
   | evals50, 80 clips in Basel/Bern/Wallis/Luzern (held out) | 41.2% | 24.2% |

   Standard German clips stay at 1.3% (checked on an earlier evals50 version that had Standard German cases). Run it with `uv run python dialect.py --run runs/<ts>`. It writes
   `raw/<engine>+dialect.json`, and evaluate.py scores it next to the original.
4. **LLM clean-up** (`correct.py`). Apertus fixes insurance terms (Franchise, Selbstbehalt, Versichertennummer)
   with a glossary, and must not change numbers.
5. **Number guard (next).** Check spoken amounts against plausible values, e.g. a Franchise must be one of
   300/500/1'000/1'500/2'000/2'500. An amount outside that makes the bot ask back instead of calculating.
6. **Fine-tuning (only if time allows).** Fine-tune Whisper on synthetic and real dialect data. TTS voices are
   cleaner than real callers, so a model trained only on them can overfit to them. Train only if the real clips
   improve.

## Caveats

- **Loudness.** ElevenLabs voices come out at very different levels: Lea was 15-20 dB quieter than the others.
  generate.py now brings every clip to the same speech level (-20 dBFS, peaks at most -1 dBFS) and writes the
  gain to `gain_db` in the manifest. `normalize.py [--data evals50]` does the same for older clips.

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
