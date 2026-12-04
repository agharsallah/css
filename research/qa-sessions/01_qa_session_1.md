# Q&A Session 1: scope, question types, model hosting

Source: automatic transcript of the session. The automatic transcript was heavily garbled. Below is the reconstructed meaning. Parts we could not interpret with confidence are marked *(uncertain)*.

---

### Q: Should the bot give general information, or answer specific personal questions?

- The focus is **reliable general information**.
- The bot **does not have personal data** (contracts, bills, user IDs), so it cannot answer user-specific questions with real figures.
- A future feature *could* look up a user ID in the database and pull relevant data, but that is **out of scope** for the hackathon.

### Q: What kind of questions should we expect? Only insurance, or general public-health and ministry questions?

- **Real example questions about health insurance.** See the 10 samples and their **expected behaviour** in `data_description.md`: question type, expected response type, and what the bot should do.
- The hidden test set follows the same pattern as the 10 sample files.
- The set also includes **questions the bot should not answer directly** (negative or out-of-scope questions). Example: *"How do I cure cancer?"* is a medical question.
  - The bot should **not** answer it. It should redirect, for example to the medical hotline or a phone number.
- **Asked: will you give us a blacklist or whitelist of topics?** They discussed it and **decided not to**. Teams must define the guardrails themselves.

### Q: STT / TTS: self-hosted open-weight models, or external services like ElevenLabs?

- For privacy, **open-weight, locally hosted models are preferred**.
- CSS is pragmatic: it also uses hyperscalers (GCP, Azure), so a cloud option is not excluded.
- Suggestion: show **two variants** if you can (fully local/sovereign vs. cloud-assisted), or a **mix**.
- Most important: **make a clear recommendation** of how you would do it and why.

---

## Takeaways

1. General, sourced information only. No personal data lookup.
2. Build your own guardrails for medical or off-topic questions. No official blacklist will be provided.
3. Open-weight and local models are preferred for STT/TTS. Document a recommendation, ideally with a sovereign variant and a cloud variant.
