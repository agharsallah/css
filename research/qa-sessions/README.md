# Challenge Q&A Sessions (CSS Voicebot)

Cleaned notes from the on-site CSS challenge presentation and the three Q&A sessions with the CSS team. Challenge template: <https://github.com/HackApertus/basel-css>. Full challenge text: [`../input-data/challenge_description.md`](../input-data/challenge_description.md).

The original automatic transcripts were very noisy (mixed English, German and Swiss German, with many misheard words). The cleaned files keep only the content we could reconstruct with reasonable confidence. Anything unclear is marked *(uncertain)*.

| File | Content |
|---|---|
| [00_challenge_presentation.md](00_challenge_presentation.md) | CSS pitch: company context, myCSS app, requirements, engineering expectations (arc42, Angular, Java), evaluation, data, knowledge sources |
| [01_qa_session_1.md](01_qa_session_1.md) | General vs. personal questions, question types and guardrails, open-weight vs. cloud STT/TTS |
| [02_qa_session_2.md](02_qa_session_2.md) | Dialect mirroring, limits of "no advice", appointments, non-customers, pitch structure |
| [03_qa_session_3.md](03_qa_session_3.md) | Paper documents and scanning, accessibility, text vs. voice output, synthetic data, jury validation |

---

## Consolidated key takeaways

### Scope
- **Voice in, text out** is the core. TTS, and especially **answering in the user's dialect**, is a strong bonus.
- **General, sourced information** for **everyone, including non-customers and people who are not logged in**. No personal data, no login integration.
- Primary audience: **young people** who don't call the service centre. Also expats, older people and anyone with accessibility needs.

### Guardrails
- **No personal insurance advice** (for example which deductible or model to pick). Explain the **factors** and the **models** instead, then offer a next step.
- **No medical advice.** Redirect to the CSS medical hotline.
- **No official blacklist** will be provided. Teams design their own guardrails.
- Next steps: offer a contact, an email to the info address, or an advisor, **without being pushy**.
- Be transparent: the user knows it is an AI, sees its limits, and knows how to reach a human.

### Knowledge and data
- Main source: **FOPH/BAG** health-insurance pages. Other verified sources and the **CSS website** may be scraped too.
- 10 sample audio files with `.txt` transcripts and **expected behaviour** (`data_description.md`). Synthetic bills are provided.
- You may **generate more audio with ElevenLabs** to augment the data. Check it against the text transcripts.

### Feature ideas validated by CSS
- **Scan or upload a paper document** (for example the Leistungsabrechnung) and ask about it by voice.
- An internal **monitoring or review view** for CSS staff (optional).

### Engineering
- **arc42** architecture documentation. CSS stack: **Angular SPA** frontend, **Java** backend.
- **Sovereign deployment** preferred (local or Swiss cloud, Apertus). For external services, document what is sent. Give a clear **recommendation**, ideally local vs. cloud variants.
- **Scalability:** the benchmark is about 1 million users. It must not break under concurrent use.

### Evaluation
- **10 hidden questions** on similar topics. The jury tests **live** by speaking to the solution.
- Validation dimensions (from the team's notes): **V1** speech understanding · **V2** answer relevance · **V3** source citation for answerable questions · **V4** clarifying question for ambiguous ones · **V5** guardrail (no recommendation) · V6 *(not captured)*.
- Pitch: show **one customer workflow first**, then what happens behind it.
