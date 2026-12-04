# Q&A Session 2: language, guardrails, target users, pitch

Source: automatic transcript of the session. The automatic transcript was heavily garbled and mixed English, German and Swiss German. Below is the reconstructed meaning. Parts we could not interpret with confidence are marked *(uncertain)*.

---

### Q: Must the bot talk back (voice), and in the same language or dialect?

- **Not required.** The core challenge is voice in, **text answer** out.
- If the bot **replies in the user's own dialect** (for example Swiss German for a Swiss German speaker), that would be **amazing**.
- Mirroring the user's language matters: Swiss German speakers often find it odd when someone answers them in High German. If you can, **give back what you received** (same language, same variety).
- Keep in mind that many users are **people who moved to Switzerland** and have Swiss health insurance but are not native speakers (expats, other accents).

### Q: How strict is the "no advice" rule?

- The bot must **not** give financial or insurance advice such as *"Which deductible or model is best for me?"*
- It **can**:
  - explain that the answer **depends on your personal situation** and which factors matter;
  - explain the different **insurance models** (for example the family-doctor model *Hausarztmodell*, telemedicine, HMO) and how they work.

### Q: Should the bot offer to book an appointment with an advisor?

- It may **offer** a next step, such as *"If you want, I can arrange a contact for you."*
- It should **not always push** for an appointment.
- A lighter next step is fine, for example recommending an **email to the CSS info address** instead of booking a meeting.

### Q: Should we integrate with the myCSS login or customer data?

- That would be nice in the long run, but it is **not the goal for this hackathon**.
- The idea is an AI service that **works for everyone, including non-customers**. That is the key point.
- **Young people** in particular rarely call the service centre, yet they have questions. Reaching them is a core motivation.

### Q: What about the frontend?

- A simple **web page or homepage** is fine. Make it look good quickly.
- Don't over-worry about weird edge-case questions.

### Technical implementation and pitch

- Evaluation looks at **architecture, deployment** (sovereign), and **integration** into existing systems.
- **Pitch tip:** first show **one workflow from the customer's point of view**, then reveal **what happens behind it** (the "magic"). *(paraphrased)*

### Q: Who are the users: customers, or also CSS employees?

- Primarily **customers**, and non-customers too.
- An internal employee interface is **not required**, but some **monitoring or review part** where internal staff can check what the bot does would be valuable. *(partly uncertain)*

### Product maturity

- This is a **prototype**, not a production product. Keep it **simple**.
- Questions can be sent to the CSS team on **Discord**.

---

## Takeaways

1. Text output is enough. Replying in the user's dialect (in text or voice) is a strong bonus.
2. Explain the factors and the models, never recommend. Offer a next step (contact or email) without being pushy.
3. Target users: everyone, especially young people and non-customers. No login integration needed.
4. Pitch structure: customer journey first, then architecture.
5. Optional: an internal monitoring or review view.
