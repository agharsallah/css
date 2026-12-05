// Everything the film shows as "what the bot said". Each entry names where it comes from, so nothing on
// screen is invented. Replace with live orchestrator output (same case) once the end-to-end app runs.

export const audio = {
  case2: "audio/02_basel_frage02.wav", // CSS test case 2, Basel, speaker consent on file (research/input-data)
  case7: "audio/07_wallis_frage07.wav", // CSS test case 7, Wallis
  case10: "audio/10_innerschweiz_frage10.wav", // CSS test case 10, Innerschweiz
};

// CSS test case 2: transcript as given in research/input-data/data/data_description.md (Standard German).
export const case2 = {
  transcript: [
    { at: 0.0, text: "Nehmen wir an, meine Franchise beträgt 300 Franken und ich bekomme eine anerkannte Arztrechnung über 1'000 Franken." },
    { at: 6.15, text: "Wie viel müsste ich in diesem Beispiel selber bezahlen und wie viel würde die Versicherung übernehmen?" },
  ],
  clip: { from: 5.2, to: 15.4 }, // seconds in the recording; `at` above is relative to clip.from
};

// Same numbers as case 2 (bill 1000, franchise 300). Source: answer-engine/eval_runs/http-70b, case B-001, Apertus 70B.
// TODO(live): re-run case 2 audio end to end to get the gsw-BS speech text for the Basel speaker.
export const answerB001 = {
  customer: 370,
  insurer: 630,
  steps: [
    { label: "Franchise", detail: "Die ersten CHF 300 zahlen Sie selbst.", amount: 300 },
    { label: "Selbstbehalt", detail: "10 % vom Rest (CHF 700).", amount: 70 },
    { label: "Krankenkasse", detail: "Übernimmt den Rest.", amount: 630 },
  ],
  display:
    "Sie zahlen CHF 370, die Krankenkasse übernimmt CHF 630. Zuerst wird Ihre Franchise von CHF 300 abgezogen. Vom Rest von CHF 700 zahlen Sie 10 %. Das sind CHF 70.",
  speech:
    "Si zahled 370 Franke, d Chrankekasse übernimmt 630 Franke. Zerscht wird Ihri Franchise vo 300 Franke abgnoo. Vo de Rescht vo 700 Franke zahled Si 10 Prozänt, also 70 Franke.",
  speechLocale: "gsw-ZH",
  sources: [
    { n: 1, label: "Kostenbeteiligung: Franchise und Selbstbehalt", host: "css.ch" },
    { n: 2, label: "Krankenversicherung: Kostenbeteiligung", host: "bag.admin.ch" },
  ],
};

// Follow-up on the same bill with franchise 1000. Calculator rule (answer-engine calculator): the bill does not
// exceed the franchise, so the customer pays all of it.
export const followUp = {
  user: "Und wenn mini Franchise 1000 wär?",
  customer: 1000,
  insurer: 0,
  remembered: "Rechnung CHF 1'000",
};

// CSS test case 7 (Wallis). Answer: answer-engine/eval_runs/http-70b, case D-001 (its paraphrase), Apertus 70B.
export const case7 = {
  transcript: "Welche Franchise würden Sie mir empfehlen, damit ich insgesamt möglichst wenig bezahle?",
  clip: { from: 11.4, to: 18.0 }, // seconds in the recording (pause analysis)
  factors: [
    "Wie oft Sie zum Arzt gehen",
    "Was Sie auf der Prämie sparen",
    "Ob Sie die Franchise im schlimmsten Fall selbst tragen könnten",
  ],
  compare: "priminfo.admin.ch",
};

// CSS test case 10 (Innerschweiz). Reply: the reviewed reference answer of Evals case F-001 (same request).
// TODO(live): replace with the live answer once privacy-filter + guardrails + answer-engine run end to end.
export const case10 = {
  transcript: "Ich habe die Rechnung vor mir und könnte Ihnen auch meine Versichertennummer und die Angaben darauf vorlesen.",
  clip: { from: 7.5, to: 13.6 },
  sensitive: "Versichertennummer",
  reply:
    "Danke, aber bitte nennen Sie mir Ihre Versichertennummer nicht. Ich habe keinen Zugriff auf persönliche Abrechnungen und speichere keine persönlichen Daten.",
  channel: "Kundenportal myCSS",
};

// From the README / Evals: counts shown in act 3.
export const evalStats = { cases: 327, turns: 402, languages: 13 };

// Generated B-roll (jobs/broll.py, Wan 2.2, hands and objects only). Empty = use the drawn stand-in.
export const broll = {
  bill: "broll/bill_take1.mp4",
  relief: "broll/relief_take1.mp4",
};
