# Demo: a deaf customer asks CSS a question in sign language

**Story (30 seconds):** About 10,000 people in Switzerland are deaf, and many of them sign first and write German
second. A phone voicebot does not work for them. Here they sign the question to the camera, the bot shows what it
understood, they confirm, and the same grounded Brain that answers callers answers them in text.

## Before the demo

```bash
cd answer-engine && uv run answer-engine serve                   # :8040, the Brain (needs knowledge-api + Apertus key)
cd sign-language/backend && uv sync --extra import
uv run sign-api import-signsuisse                                # once: ~100 reference signs from Signsuisse
uv run sign-api demo-clips                                       # builds the replay clips for the Demo tab
uv run sign-api serve                                            # :8050
cd sign-language/frontend && pnpm dev                            # http://localhost:5173
```

Optional, for a proper German sentence instead of the word-by-word gist: start sign-api with
`SIGN_API_COMPOSER__NAME=apertus uv run sign-api serve`.

## Script

| # | Show | Say |
|---|---|---|
| 1 | **Demo** tab → "Franchise wechseln" | "The customer signs ICH FRANCHISE WECHSELN WANN, in DSGS word order with the question word last." The skeleton replays: only body and hand points, no video. |
| 2 | Chips appear with confidences | "Each sign is recognised against Signsuisse, the national DSGS dictionary, including regional variants (4 signs for WECHSELN)." |
| 3 | The sentence box | "The bot never acts on a guess: it shows what it understood. The customer corrects it or confirms it." Click the suggestion, then **Stimmt so · Antwort holen**. |
| 4 | The answer panel | "Same Brain as the voice channel: grounded in BAG and CSS sources, with citations, as text." |
| 4b | Click a sign, show 0.25× with the path and hand zoom | "Anyone can learn the exact sign: slow motion, the hand's path, the hand shape." Then **Jetzt du** and sign it. |
| 5 | **Wort für Wort** tab, live | Sign **NOTFALL**, lower your hands, tap it among the 4 choices; sign **BEZAHLEN**, tap it; **Satz bilden** → "Bezahlt die Krankenkasse einen Notfall?" → confirm. "A new user never needs perfect recognition: they pick the word, and each pick teaches the system their signing." (Whole sentences in one take: **Übersetzen** tab.) Sign the easy question yourself. Learn both from the links under the "Einfach" scenario (BEZAHLEN = variant 4). "Recording starts when the hands come up and ends when they go down." |
| 6 | **Trainieren** tab | "Adding a sign: pick it and record 5 takes, or import it from the dictionary. It works immediately; nothing is retrained." |

## Learning the signs (Demo tab player)

Pick a scenario. The signs play as an avatar with a caption (gloss, German word, sign 2/4) and a progress bar
where each block is one sign.

| Control | What it does |
|---|---|
| 0.25× · 0.5× · 0.75× · 1× (↑ ↓) | Slow motion. In-between frames are interpolated, so 0.25× stays fluid |
| ◀\| \|▶ (← →), slider | Step frame by frame, or scrub |
| ⏮ ⏭ ([ ]), sign buttons | Jump to a sign. Clicking a sign loops it at 0.5× |
| Spiegelbild (on) | Mirror view: copy it like a mirror, your right hand is on the right |
| Bewegungsspur | The hand's recent trail, plus the whole sign's path: ring = start, arrow = end |
| Handform gross | The hand shapes enlarged (top right) with their name (e.g. "Faust, Daumen gestreckt"). Each finger has its own colour: thumb red, index yellow, middle green, ring blue, little finger violet |
| Glätten | Removes tracking jitter and one-off false hand detections |
| **Jetzt du: GLOSS** | Practice: the sign loops slowly in the corner, the camera records you (hands up, sign, hands down) and says if it recognised the sign, or which sign it saw instead |

Under the controls, **So geht „…“** describes the current sign in steps, generated from the landmarks: which
hand, hand shape, palm direction, start position, movement (direction, circle, back and forth, how often), end.
The step for the current phase lights up while it plays; click a step or a Start / Mitte / Ende picture to jump
there. Faint hands mark where the sign starts and ends. The text is a heuristic: when in doubt, the animation
or the Signsuisse video is right. The same player and guide appear in Wort für Wort (▶ next to a word) and in
Trainieren (▶ ansehen).

Rehearse the live part with **Jetzt du** on the easy scenario until both signs come back with ✓.

## Scenarios (backend/config/demo.yaml)

| Scenario | Signs | Meant |
|---|---|---|
| **notfall-easy** | NOTFALL BEZAHLEN | Bezahlt die Krankenkasse einen Notfall? Two short one-handed signs, clearly different from all others: the one to sign live |
| franchise-wechseln | ICH FRANCHISE WECHSELN WANN | Wann kann ich meine Franchise wechseln? |
| arztrechnung | ARZT RECHNUNG BEZAHLEN WER | Wer bezahlt die Arztrechnung? |
| praemie | MEIN PRAEMIE MONAT KOSTEN WIE VIEL | Wie viel kostet meine Prämie pro Monat? |
| unfall-spital | UNFALL SPITAL KOSTEN KRANKENKASSE BEZAHLEN | Bezahlt die Krankenkasse die Spitalkosten nach einem Unfall? |
| zahnarzt | ZAHNARZT KOSTEN KRANKENKASSE ZURUECKZAHLEN | Zahlt die Krankenkasse die Zahnarztkosten zurück? |
| kuendigen | ICH KRANKENKASSE KUENDIGEN WOLLEN WIE | Wie kann ich meine Krankenkasse kündigen? |
| franchise-300 | MEIN FRANCHISE 3 0 0 FRANKEN | Meine Franchise ist 300 Franken. |

Add one: write it in `demo.yaml` with glosses from the vocabulary, then run `uv run sign-api demo-clips` again.

## Be honest about it

- All 7 replay clips are recognised correctly, but they are made from the same reference signs the recognizer
  compares against, so of course they work.
  They show the pipeline, not accuracy. `sign-api eval` on the Signsuisse samples alone gives about 14 %, because
  holding out one regional variant leaves only *other* variants to match. That number says nothing about a
  live user, but it shows there is one reference per variant and no tolerance yet. Live accuracy for a new
  signer will be well below the replay. Record 3–5 takes per demo sign from 2–3 signers to raise it.
- Live: **lower your hands between signs** (that is how sentences are cut), and sign the Signsuisse variant.
- The sign order and the sentence are DSGS, but the vocabulary is about 60 signs, not the language.
- Signsuisse content belongs to the SGB-FSS. Reuse needs their written consent: the import is for this internal
  demo. Ask them before anything public. They are also the right partner to involve deaf users.
