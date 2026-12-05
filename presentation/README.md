# Presentation decks: CSS voicebot (Hack Apertus Basel)

Two spoken, animated decks of 4 minutes each, built from the same facts. Plain HTML, CSS and JavaScript: no build
step, no CDN, nothing to install. The slides carry one idea each and few words; the full words are spoken (narration)
and printed in the notes pages, never shown on the stage.

| File | What |
|---|---|
| [technical.html](technical.html) | technical jury: the chain, a real recorded turn, retrieval, guardrails and their test bench, privacy, speech, architecture, limits (18 slides, 240 s) |
| [technical-2min.html](technical-2min.html) | **the 2-minute fork** of the technical deck: 7 slides, each fact said once (title · five stages as one chain · a real turn in three steps · guardrails with the three limits · the dashboards · how we worked, service-oriented and domain-driven · close with the business case for sign language). Notes: [technical-2min-notes.html](technical-2min-notes.html) |
| [business.html](business.html) | non-technical jury: one customer heard / understood / supported, the limits, the guardrails in business terms, what it would take (17 slides, 240 s) |
| [technical-notes.html](technical-notes.html) · [business-notes.html](business-notes.html) | **speaker notes**: every slide as a thumbnail with its script, seconds and running total, a timing table and a rehearsal timer (click it). Printable (Cmd/Ctrl+P). |
| `build_notes.py` | rebuilds the two notes pages from the decks' `<aside class="notes">` scripts: `python3 presentation/build_notes.py` |
| `deck.css`, `deck.js` | shared styles and engine: section backgrounds, staggered entrances, counters, chain diagrams with a travelling dot, narration, clips |
| `audio/` | recorded clips played on the slides (below) |
| `img/` | stills and screenshots (below) |

## Open

**Serve the repository root** and open the decks over http (recommended; Chrome on `file://` can block the fonts
from `../ui-design-token/` and, depending on settings, audio):

```sh
cd ..                       # the repo root, not presentation/
python3 -m http.server 8000
# http://127.0.0.1:8000/presentation/technical.html
# http://127.0.0.1:8000/presentation/business.html
```

Opening the files directly (double-click) also works in Chrome: narration and clips were verified from `file://`
in headed Chrome (below). If a clip is blocked, a message says so and the narration continues.

## Sound

- On every load, deep links (`#5`) included, a start screen asks for one click (or Enter): **Start with sound**,
  **Play through, hands-free** (narration, clips and automatic advance, full screen) or **Start silent**.
  Browsers allow sound only after such a gesture; the click speaks the slide's first sentence at once.
- **Narration**: the browser's speech synthesis reads the slide's script, sentence by sentence (a British English
  voice if the system has one, e.g. Daniel, else US English, e.g. Samantha, else the default voice). It starts when a
  slide is entered and stops when you leave it; revealing a fragment does not restart it.
- **Clips**: each has a play button. With sound on, the clip marked for it plays once on its own (after the named
  sentence of the narration); the narration pauses while any clip plays and resumes after it.
- **Speaker button** (bottom right): shows the state (Sound off / Sound on / Speaking / Playing clip); click it to
  turn sound on or off.

| Clip | Slides | Source |
|---|---|---|
| `audio/basel_caller.mp3` | technical 12, business 2 | `research/input-data/data/02_basel_frage02.mp3`, 5.85–13.45 s, cut with ffmpeg |
| `audio/clarify_answer_wallis.mp3` | technical 10, business 7 | `demo-video/work/audio/` (recorded bot answer) |
| `audio/pii_answer.mp3` | technical 10, business 7 | `demo-video/work/audio/` |
| `audio/emergency_answer.mp3` | technical 10, business 7 (plays on its own) | `demo-video/work/audio/` |

`basel_answer.mp3` is not used: it is the CHF 370 / 630 calculation answer, and calculations are no longer in the decks.

Images: `img/caller|student|father|oldman|signer|close.jpg` are frames grabbed with ffmpeg from the graded stills in
`demo-video/work/film/media/*.mp4` and carry the label "Illustrative scene, AI-generated"; `img/shot_devdash.png` and `img/shot_corpus.png` are screenshots of devdash's overview and of the corpus
dashboard (our own runs and data, 2026-12-05); `img/dashboard.png`
(guardrails-eval dashboard) and `img/nora.mp4` (avatar loop, muted) come from the same folder; `img/shot_*.png` are
the app screenshots from `demo-video/work/shots/`.

## Keys

| Key | Does |
|---|---|
| → · Space · Enter · ↓ · PageDown · click (right 85 %) | next fragment, then next slide |
| ← · ↑ · PageUp · Backspace · click (left 15 %) | back |
| Home / End | first / last slide |
| **A** | narration on / off |
| **P** | play through on / off (advance when the narration ends; without narration, after the slide's planned seconds) |
| **M** | all sound on / off |
| **N** | notes page in a new tab |
| F | full screen |

- No timer and no script on the stage; both are in the notes pages.
- **Chain slides** (technical 4, business 11) reveal their boxes on their own; any key takes over. The dot runs along
  the connectors, the box it reached glows.
- **URL hash:** `#5` opens slide 5 with all fragments shown; `#5.2` with two. `?hint=0` hides the key hint, the
  speaker button and the start screen (used for screenshots). `?reduced=1` or the system's "reduce motion": no
  movement, the dot jumps.

## Timing

Scripts run at about 2.4 words a second; slides with a clip are planned with the clip's length.

### technical.html

| # | Slide | Seconds | Running total |
|---:|---|---:|---:|
| 1 | Title | 8 | 0:08 |
| 2 | The brief | 10 | 0:18 |
| 3 | Twenty building blocks | 12 | 0:30 |
| 4 | The chain | 28 | 0:58 |
| 5 | One real question, in Basel German | 12 | 1:10 |
| 6 | The answer, as the app draws it | 16 | 1:26 |
| 7 | Why it was accurate | 18 | 1:44 |
| 8 | Guardrails: ten verdicts | 14 | 1:58 |
| 9 | Guardrails test bench | 14 | 2:12 |
| 10 | At the limits | 18 | 2:30 |
| 11 | Personal data | 10 | 2:40 |
| 12 | Swiss German in, dialect out | 18 | 2:58 |
| 13 | Service-oriented architecture | 12 | 3:10 |
| 14 | Observability | 10 | 3:20 |
| 15 | Sign language | 10 | 3:30 |
| 16 | What runs where | 10 | 3:40 |
| 17 | Limits and next steps | 10 | 3:50 |
| 18 | Close | 10 | 4:00 |

### technical-2min.html

| # | Slide | Seconds | Running total |
|---:|---|---:|---:|
| 1 | Title: one assistant, every customer | 10 | 0:10 |
| 2 | Five stages, one turn | 22 | 0:32 |
| 3 | A real turn, step by step | 19 | 0:51 |
| 4 | Guardrails and the limits | 21 | 1:12 |
| 5 | The dashboards | 18 | 1:30 |
| 6 | How we worked | 13 | 1:43 |
| 7 | Close: not only a voice | 17 | 2:00 |

Its notes give each slide a main idea and a stage cue (class `cue`, shown in the notes, never read aloud), then the
spoken bullets. No clip plays on its own here (the three on slide 4 are 10 to 26 s long): press one only if there is time.
The one number that is not from this repository: about 10,000 deaf people in Switzerland (SGB-FSS, Swiss Federation
of the Deaf).

### business.html

| # | Slide | Seconds | Running total |
|---:|---|---:|---:|
| 1 | A letter at 9 pm | 12 | 0:12 |
| 2 | Heard | 14 | 0:26 |
| 3 | A real question | 12 | 0:38 |
| 4 | Understood, with sources | 16 | 0:54 |
| 5 | Supported, in his dialect | 12 | 1:06 |
| 6 | Why it was right | 18 | 1:24 |
| 7 | At the limits | 20 | 1:44 |
| 8 | The guardrails, in business terms | 16 | 2:00 |
| 9 | What that means for CSS | 14 | 2:14 |
| 10 | CSS stays in control | 16 | 2:30 |
| 11 | How the pieces fit | 18 | 2:48 |
| 12 | Dialects and languages | 12 | 3:00 |
| 13 | Sign language | 12 | 3:12 |
| 14 | The avatar | 10 | 3:22 |
| 15 | What we built | 12 | 3:34 |
| 16 | What it would take | 16 | 3:50 |
| 17 | Close | 10 | 4:00 |

## Where the numbers come from

Every number is in `demo-video/FACTS.md` (section *v2 additions* first) or the module README it cites; each slide
names its source in a one-line footer.

| Claim | Source |
|---|---|
| Lea, the six jury tests | `research/input-data/challenge_description.md`, CSS challenge deck (slides 3, 17) |
| "Heard, understood, supported", Rea's closing line | `research/explanation_video_speech.md` |
| The Basel franchise question, display text, Basel speech text, markers [1] [4] [5] [6], PASS, judge 5/5 | `Evals/eval.jsonl` and `orchestrator/eval_runs/20261205-033347-a3-dev/predictions.jsonl`, case A-001 |
| Answer card: "Belegt mit N Quellen", numbered markers, "Antwort anhören" | `web/src/ui/i18n.ts`, `web/src/ui/answer-card.ts` |
| Read-back "Franchise 300 Franken, Rechnung 1.000 Franken. Stimmt das so?" | `demo-video/FACTS.md` (*What a turn does*) |
| ~12,000 pages, de/fr/it/en, ~10,000 passages, nightly pipeline, hybrid retrieval | `knowledge-api/README.md`, `scrapping-pipeline/README.md` |
| Ten verdicts, rules then Apertus 70B, fails closed | `guardrails/README.md` |
| 462 held-out turns, emergencies 100 %, guard score 91 (91.3), runs saved and compared with a sign test, robustness variants | `guardrails-eval/README.md`, its dashboard (`img/dashboard.png`), FACTS *v2 additions* |
| Privacy: 35/35 spoken items, 96 % recall on written texts; `[AHV_1]` token | `privacy-filter/README.md` (the AHV number shown is a made-up example) |
| Nemotron, 14.4 % word errors on the 10 challenge clips | `detection-transcription/technical_report.md` |
| 8 Swiss German regions + de/fr/it/en | `config/locales.yaml`, `tts-api/config/catalog.yaml` |
| 10 failure rows, 60 s deadline, circuit breakers, MCP server | `orchestrator/README.md`, `mcp-server/README.md` |
| What runs where | `demo-video/FACTS.md` (*Sovereignty*) |
| About 1,035 test functions | `demo-video/FACTS.md` (*Measured*) |

Not claimed, on purpose: "sovereign" or "Swiss-only", sign-language translation, a passed quality gate,
native-quality dialect, speed. No calculation examples.
