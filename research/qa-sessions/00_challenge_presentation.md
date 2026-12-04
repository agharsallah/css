# Challenge Presentation (CSS): cleaned summary

Source: an automatic transcript of the CSS challenge pitch on site. Speaker 1 is the CSS challenge owner. Speaker 2 is the recorded briefing video by Rea (CSS Chief Data Officer).
The automatic transcript misheard many words, so this is a reconstruction. Misheard terms were fixed where the meaning is clear (for example "Bundesliga of sunche ministerium" means the **Federal Office of Public Health, FOPH/BAG**, and "app for you to design principles" means **arc42**).

---

## 1. About CSS

- One of the large Swiss health insurers, with about **1.7 million insured people**. It gets thousands of customer questions every day.
- It has its own budget and investment for in-house software.
- Communication matters a lot to CSS: customers should not be surprised by an unexpected bill.
- Its values are **quality first** (a reliable answer from the company, not just a fast one), sustainability, and supporting young people. CSS runs foundations and has won an award for its work with young people.

## 2. The myCSS app (entry point)

- myCSS is the official app (web, iOS, Android). **Anyone can download it without being a customer or logging in.**
- Logged-in customers can already upload invoices and see what CSS pays. Some small AI features already exist behind the login.
- **The challenge sits one step before that.** It helps people *before* they are logged in or even customers.
- Planned entry point: the **"?" (help) icon** in the app, and contact outside service-centre hours.
- Login is **not** part of the challenge, but it helps to understand how the app works.

## 3. What the voicebot must do

| Requirement | Detail |
|---|---|
| Explain health insurance | Help people understand the basic insurance (deductible, co-payment, and so on). |
| **Show sources** | Cite official sources, mainly the **FOPH/BAG** health-insurance pages. |
| **No personal insurance advice** | Never advise on someone's own policy or choice (for example which deductible to take). |
| **No medical advice** | CSS has a separate medical hotline. Point users there instead. |
| Follow-up questions | The bot may ask clarifying questions, and the user can ask more. |
| Scale | CSS has **over 1 million users**, so the solution must not break when several people use it at once. Treat "1 million users" as the benchmark. |

## 4. Briefing video (Rea, CDO)

The video's message is fully transcribed and structured in [`../explanation_video_speech.md`](../explanation_video_speech.md). Key points:

- Ask in **your own words, in your own language**, instead of searching the website or waiting on the phone.
- This is not a chatbot or a smarter phone menu. It is a **conversation designed around people**: it asks meaningful follow-up questions, remembers context, and handles uncertainty, complexity and every language.
- Success is not measured by how human the voice sounds but by whether the **person feels understood** and knows what to do next.
- **Sovereignty / control:** CSS wants to choose or change technologies and partners without losing control of the customer touchpoint.
- **Transparency:** users must know they are talking to an AI, understand its limits, and know how to reach a human.
- "Show us what happens when the AI reaches its limits."
- Rea is on the jury and will see every solution.

## 5. Engineering expectations

- **arc42** software design principles are very important. Structure the architecture so that CSS could take it over without starting from scratch.
- **Frontend:** CSS uses an **Angular single-page application**.
- **Backend:** CSS's official backend language is **Java**.
- CSS is training internal "AI champions" and using AI frameworks for engineering. Looking at those frameworks is optional.

## 6. Evaluation

- You get **10 sample questions**. The jury has **10 hidden questions** to validate your product, so test it thoroughly.
- Criteria (repeated from the challenge description):
  - Meaningfulness: creative approaches are welcome.
  - Technical depth: good software design principles.
  - Scalability: would it hold up with 1 million users?
  - Sovereignty and feasibility.
  - Guardrails: does **not** answer medical questions, yet stays **helpful**.

## 7. Provided data

- **Audio questions** in `.mp3` and `.wav` (wav is easier to process), plus prepared **`.txt` transcripts**. Step 1 is speech-to-text.
- If the 10 files are not enough, you may **generate more with ElevenLabs** (similar voices and dialects). Check them against the written text files. If you don't understand the dialects yourself, you can't easily tell whether the output still makes sense.
- **`data_description.md`** gives the **expected behaviour** for each of the 10 questions.
- The **explanation video**: rewatch it to see what the CDO cares about.
- **Synthetic bills** (`synthetic_leistungsabrechnung*.pdf`) to understand a real statement.

## 8. Main knowledge source

- The **FOPH/BAG health-insurance website** (also available in English). It is written by the federal government, so it is public and authoritative, but not always easy to understand. Making it understandable is part of the challenge.
- How you ingest it is up to you: scrape it, or turn it into PDFs, chunk them, and feed them into a data pipeline.
