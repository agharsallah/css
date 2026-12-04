# Q&A Session 3: paper documents, accessibility, data, validation

Source: automatic transcript of the session plus the team's side notes. The automatic transcript was heavily garbled. This reconstruction relies mainly on the side notes taken live. Parts we could not interpret with confidence are marked *(uncertain)*.

---

### Q: Does CSS still send physical documents to customers?

- **Yes.** Documents such as the **Leistungsabrechnung** (benefit statement) are still sent **by post**, or arrive as PDFs in the inbox.
- CSS also has **agency offices** where people go in person with these documents.
- Our idea was well received: **scan or photograph the paper document with a phone and ask the bot about it by voice.**
  - Older people who receive letters often ask younger relatives for help because they are not comfortable with technology. The bot can play that "helper" role.
- Young people have questions but **don't call**. Studies from other insurers show they would rather turn to quicker channels.

### Accessibility and hardware

- Anyone can have a **temporary disability** (for example being sick right now), so voice access helps everybody at some point.
- Some scenarios need **specific hardware** (for example smart glasses). A figure of roughly **80% adoption within about five years** was mentioned. *(uncertain figure, verify before using it)*
- These ideas **can go in the pitch** as a vision.

### Q: Text or voice output?

- **Text back is sufficient.**
- Voice output (TTS) is a **technical challenge**: current quality is not great, especially for dialects. If you solve it well, that would be **amazing**.

### Q: Can we use ElevenLabs, or must everything be local? What about more data?

- You only have **10 files**. If you need more, you **may generate more samples** with ElevenLabs (or similar).
- Data-processing steps with external tools are acceptable for synthetic data. Otherwise, push **Apertus to its limits**.
- In the **deployed solution**, prefer sovereign and local components.

### Q: How will the jury validate solutions?

- There is a **secret test set** that works as validation data. It covers **similar topics** to the open samples.
- The jury will **walk through your solution live** and speak questions to it.

### Q: Where do the data and the knowledge come from?

- **Samples** and **"Erwartetes Verhalten"** (expected behaviour) are in the repo (and in Notion).
- **Main knowledge source: FOPH/BAG** (Federal Office of Public Health). It has a lot of text. Other **verified** sources are welcome.
- You may also **scrape the CSS website**.

### Uploading documents

- Users can **upload a document** (for example the synthetic bill) to the bot and **ask questions about it**.

### Demo of the CSS app

- In the myCSS app, without logging in, the voicebot would sit behind the help entry point. The plan is to make it available to **non-customers too**.
- Slides will be uploaded. Contact on **Discord**.

---

## Takeaways

1. **Document scanning or upload** of paper statements is a validated, well-received feature idea.
2. Accessibility (older people, temporary disability, future hardware) is a good pitch angle.
3. Text output is enough. Good dialect TTS is a bonus.
4. Synthetic data augmentation with ElevenLabs is allowed. Keep the runtime sovereign.
5. Expect a **live jury walkthrough** with hidden questions on the same topics.
6. Knowledge sources: FOPH/BAG first, plus CSS website and other verified sources.
