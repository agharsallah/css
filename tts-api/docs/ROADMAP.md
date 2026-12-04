# Roadmap and known limitations

Based on `research/testing-tts/REPORT.md`, `research/testing-stt/REPORT.md` and the current code.

## Known limitations

| Limitation | Impact | Source |
|---|---|---|
| Dialect test text was drafted by an AI, not by native speakers | Benchmark scores may be off, most likely for Wallis. Wrong spelling hurts every system. | TTS report |
| Round-trip WER measures intelligibility, not dialect authenticity | A voice closer to Standard German can score better while sounding less like the dialect. | TTS report, "The big caveat" |
| ElevenLabs dialect voices are Swiss-accented library voices, not native speakers of each dialect | Basel, Bern, Wallis and Luzern now have voices chosen per dialect by measured intelligibility (research/synthetic-dialects). Intelligible is not the same as native-sounding. Zürich, Aargau, Graubünden and St. Gallen still use the general Swiss voices. | `config/catalog.yaml` |
| Voice choice rests on 10 clips per voice and dialect, with AI-drafted dialect text | One clip changes a voice's WER by several points; a native listening test can overturn the ranking. | research/synthetic-dialects |
| Only Basel, Bern, Wallis and Luzern were measured | Zürich, Aargau, Graubünden and St. Gallen are served without benchmark or listening evidence. research/synthetic-dialects/voices.json already lists candidate voices for them (Dominic, Andres, Aleks, Elias); generate and score clips before adding them to the catalog. | TTS report, catalog |
| `gain_db` is unmeasured (0) for de-DE, it-CH, en and Piper voices, and for Peter (fr-CH) | Those voices are not loudness-matched to the rest. | catalog |
| The API does not translate | Callers must send dialect text for `gsw-*` locales. Standard German text only gets a warning. | `services/text.py` |
| Native dialect voices (Piper SwissDial) are CC-BY-NC | Not usable commercially. Piper also mispronounces "Franchise" half the time. | TTS report |
| Rate limit is in memory, per instance | With N instances the effective limit is N times the setting. | `governance/ratelimit.py` |
| Piper concurrency is limited | At most two syntheses at a time per instance; requests for the same voice queue. | `providers/piper.py` |
| No commercial second provider for dialects | In `prod`, Piper is excluded by licence policy, so runtime failover has nothing to fall back to. | `core/settings.py` |
| Italian uses standard Italian voices | No Swiss Italian voices in the ElevenLabs library yet. | catalog |
| Negation warning is a simple word list | It can miss negations or flag harmless words. `safe_mode` is the real safeguard. | `services/text.py` |

## Next steps

In rough priority order.

1. **Native dialect text and listening test.** Have native speakers correct the dialect sentences in
   `research/testing-tts/sentences.json`, re-run the round-trip test, and run the prepared blind listening
   test (`runs/20261204T140511Z/listening/`, about 10 minutes per rater for their own dialect). This
   decides whether ElevenLabs v4 or a native voice is right per dialect. Extend it to Zürich, Aargau,
   Graubünden and St. Gallen.
2. **Native ElevenLabs voices per dialect via consented cloning.** If Piper sounds more authentic and v4
   more understandable, clone one native speaker per dialect with ElevenLabs voice cloning, with written
   speaker consent for commercial use. Add them as catalog voices ahead of the shared voices for each
   `gsw-*` locale, after the checks in [GOVERNANCE.md](GOVERNANCE.md).
3. **Standard German to dialect text step.** Add an optional translation step (for example an LLM with a
   native-reviewed glossary per dialect) so callers can send Standard German with
   `input_variety: "standard"` and get dialect speech. Keep safety-critical sentences on `safe_mode` or on
   native-reviewed fixed texts.
4. **Request access to i4ds VoxCPM2** (FHNW fine-tune, gated on Hugging Face). It is the most promising open
   model and could replace the non-commercial Piper voices if its licence allows. Also watch for the
   XTTS-v2 Swiss German weights (Stucki et al., Interspeech 2025), which take Standard German text and output
   dialect speech.
5. **Distributed rate limiter.** Move the limit to a shared store (for example Redis) or to the API
   gateway, so it holds across instances.
6. **Swiss Italian voices.** Add Swiss Italian voices for `it-CH` when available, or clone one with consent.
7. **Read-back of numbers in the voicebot.** Not a TTS change, but the STT report recommends that the bot
   reads back amounts and key facts ("A franchise of 300 francs, correct?"). Speak these read-backs with
   `safe_mode=true` for dialect callers.
8. **Commercial second provider for dialects**, so failover also works in production (follows from 2
   or 4).
