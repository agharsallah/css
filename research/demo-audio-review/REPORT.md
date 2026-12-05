# Demo audio review: do the avatar page's voices sound right?

Date: 2026-12-05. Scope: everything the avatar page plays in the demo:

- **Answers** (the avatar's own voice): Standard German with a Swiss accent (Heidi, Thomas) and Swiss French
  (Nathalie, Thierry), the 35 cached clips in `avatar/cache/` (33 answers, 2 greetings).
- **Questions** (the customer): the synthetic Swiss German clips in `research/synthetic-dialects/audio/evals50/`
  (Basel, Bern, Wallis, Luzern; a male and a female voice each) and Swiss French.

## Verdict

| | Result |
|---|---|
| Avatar answers, German and French | **Good.** Every word is said as written; amounts, `+`, `=`, `10 %`, `z. B.` are read correctly. Two small slips, one stiffness (below). |
| Customer questions, audio | **Mixed.** About two thirds are clear dialect. 8 clips have a real problem (misread word, swallowed number, one embarrassing mishearing): keep them out of the demo. |
| Customer questions, dialect spelling | **Mostly plausible, not native-checked.** Some words belong to another region or are wrong (list below). The audience will read these texts in the bubble. |
| Accent | Cannot be measured by a machine. Heidi and Thomas are Swiss voices; the dialect voices sound like what ElevenLabs makes of the spelling. **A native speaker should listen before the demo** (`audio/evals50/listen.html`). |

## 1. Avatar answers: Whisper large-v3 against the text

`transcribe_answers.py` transcribed each cached answer (Hugging Face, a few cents), `compare.py` compared it word by
word: [differences.md](differences.md). After counting "CHF 50" = "50 Schweizer Franken" as the same:

- 17 of 35 clips: identical. 12 differ only in how amounts are written ("CHF 50" / "50 Schweizer Franken",
  "+" / "plus"). 4 differ only in spelling that sounds the same ("Wohnland-System", "z. B." / "zum Beispiel",
  "LAMal"). The other 2:
- **G-002, Heidi:** the first word "Taggelder" came out unclear (heard as "Tac-Älter"); Thomas says it fine.
- **E-007, Heidi:** "Telmed" heard as "Telmec" (minor).
- **Stiff:** every "CHF 50" is spoken as "fünfzig **Schweizer Franken**". A Swiss adviser says "fünfzig Franken".
  Writing "Franken" instead of "CHF" in the spoken text would sound more natural (the screen can keep CHF).
  It means re-generating the affected answers (ElevenLabs, ~10 answers × ~300 characters).

## 2. Customer questions: what the voice really says

ElevenLabs Scribe writes Swiss German as spoken; [questions.md](questions.md) compares its transcript of each clip
with the dialect text shown on screen (existing run `synthetic-dialects/runs/20261204T193936Z`, no new cost).
A low score is not always bad (Scribe sometimes writes clear dialect as Standard German), so each low one was read.

**Keep out of the demo** (until fixed and re-generated):

| Clip | Problem |
|---|---|
| `innerschweiz_B-010_m` | "Mis Chind isch sächsi" is heard as **"Miss Chin isch sexy"**. The female clip is fine. |
| `bern_F-004_f` (and the text) | Text "I bi zügle" is wrong Bernese (→ "I ha züglet"); the clip is heard as "Einbeziehen". |
| `basel_C-010_m` | The amounts are swallowed ("drei Tuse … a Tuse 200"); this case is about the amounts. |
| `bern_A-030_m` | "zwo" (two bills) is lost. |
| `wallis_F-012_m`, `wallis_E-019_m` | The spelling "äs" is read as "erst" ("erst neues", "erst komisches"). |
| `bern_D-020_f/m` | "haubprivat" is read as "auch privat" / "Haupt privat". |
| `innerschweiz_D-011_f` | "Chind" heard as "Schind". |

**Safe and clear** (≥ 60 % word match for the voice named, nothing misread; small spelling notes for some in
section 3), good for the demo: Basel A-038 (also has the
photoreal video), E-007, G-007, D-008, A-016; Bern B-003 (female), G-002 (male), C-005 (female);
Luzern A-032, B-010 (female only); Wallis C-023.

## 3. Dialect spelling (Claude's review, not a native speaker's)

The texts come from `Evals/cases` (`user` turn) or, for re-voiced cases, `evals50.json` (`tts`). Changing them
changes the team's eval set too, so this is a list for whoever owns it, not done here.

| Case | Shown now | Problem | Suggested |
|---|---|---|---|
| Basel B-007 | "zahlt dieses Joor" | "dieses" is Standard German; Basel says "zaalt" | "zaalt das Joor" |
| Basel E-007, D-008 | "cha ich", "chronischi Chranket" | Basel keeps K: no Ch- | "kaa n ich", "kronischi Kranket" |
| Basel F-009, A-016 | "zahlt", "zahle" | Basel: "zaalt", "zaale" | |
| Bern B-003 | "Zahlt … drannä?" | other Bern texts say "zaut"; "drannä" is not Bernese | "Zaut d Kasse da öppis dra?" |
| Bern F-004 | "I bi zügle" | wrong verb form | "I ha züglet" |
| Bern G-017 | "för e … Frou" | "för" is Zurich/Central; Bern says "für" | "für e 40-jährigi Frou" |
| Wallis B-023, A-008 | "müess" | the other Wallis texts unround it ("miessu") | "miess" |
| Wallis F-012, E-019, I-015 | "äs neüws", "äs komisches", "isch" | "äs" misread by the voice (see 2); Wallis says "ischt" | "es nüws", "es komischs", "ischt" |
| Wallis F-012 | "schickä" | Wallis infinitive in -u, like "zalu", "wächslu" here | "schicku" |
| Luzern A-011, B-010 | "vöu" | Bernese; F-006 writes Luzern "vell" | "vell" |
| Luzern G-010 | "Bin ich dänn" | "dänn" is Zurich | "Bin i denn" |
| Luzern A-011 … E-010 vs A-013, F-006 | "isch" vs "esch" | both are Luzern, but mixed between cases | pick one ("esch") |

French texts and answers: correct Swiss French usage; nothing to fix.

## What to do before the demo

1. Play only the "safe" cases above (the case list can stay; just don't click the others).
2. A native speaker listens to those clips once: `uv run python listen.py --data evals50` in
   `research/synthetic-dialects`, then `audio/evals50/listen.html`.
3. Optional (ElevenLabs credits, small): fix the texts in section 3, re-generate the 8 bad clips, and say
   "Franken" instead of "CHF" in the spoken answers.

## Files

- `transcribe_answers.py` → `answers.json` (what Whisper heard), `compare.py` → `differences.md`
- `questions_check.py` → `questions.md` (every question clip, its text and what Scribe heard)
