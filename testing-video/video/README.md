# video: the 2-minute presentation film

"Heard. Understood. Supported." A product story with a short "under the hood" act, built in code with
[Remotion](https://www.remotion.dev) (React + TypeScript) and styled with `ui-design-token`. Script and the reasoning behind it:
[SCRIPTS.md](SCRIPTS.md) (version C, 2-minute cut).

**The film:** [css-voicebot-film.mp4](css-voicebot-film.mp4) (1:56, 1080p) · transcript [TRANSCRIPT.md](TRANSCRIPT.md) ·
subtitles [css-voicebot-film.srt](css-voicebot-film.srt). After changing the timing or the texts, regenerate both with
`node scripts/transcript.mjs`.

```bash
cd Amine_prompt_injection/video
npx -y pnpm@9 install
./scripts/prepare.sh                      # copies the CSS test recordings into public/audio
hf download Yacinedh/css-voicebot-film --repo-type dataset --local-dir public   # narration, music, B-roll (private)
npx -y pnpm@9 studio                      # http://localhost:3010, scrub and edit live
npx remotion render src/index.ts Film out/film.mp4 --concurrency=4 --crf=16
```

## Where things are

| File | What |
|---|---|
| `src/timeline.ts` | Scene lengths (total must stay ≤ 2:00), voice-over lines and their timing, narration takes, music file |
| `src/content.ts` | Everything the bot "says" on screen, each with its source (answer-engine eval runs, Evals references), clip cut points, B-roll files |
| `src/scenes/` | `act1` (bill → ask → answer → dialect → follow-up), `act2` (no recommendation, personal-data limit), `act3` (architecture), `close` |
| `src/ui/` | Phone, chips, cards, buttons, live waveform from the real audio, type-on text, subtitles |
| `jobs/` | Hugging Face Jobs that made the assets with open models: `narration.py` (Chatterbox, MIT), `music.py` (ACE-Step, Apache-2.0), `broll.py` (Wan 2.2, Apache-2.0) |

Assets are git-ignored (`public/audio`, `public/narration`, `public/music`, `public/broll`); the generated ones live in the
private dataset repo `Yacinedh/css-voicebot-film`. Run a job with
`hf jobs uv run --flavor a10g-small --secrets HF_TOKEN jobs/narration.py Yacinedh/css-voicebot-film`.

## Honest-material rule

Customer voices are the CSS challenge test recordings (cases 2, 7, 10). Numbers and answer texts come from real
answer-engine runs (Apertus 70B) and the calculator; the personal-data reply is the reviewed Evals reference (F-001).
The phone screens are rebuilt from those outputs because the end-to-end app is not wired yet: replace them with live
output (`TODO(live)` in `content.ts`) once the orchestrator runs.
