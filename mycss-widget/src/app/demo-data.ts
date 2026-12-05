// Shown only when the voicebot services cannot be reached (offline demo of the UI). Marked as demo in the UI.
// The timeline is real calculator output (answer-engine year_timeline, 2026 parameters), saved as JSON.
import timeline from './demo-timeline.json';
import { AnswerResult, Timeline, TimelineRequest } from './voicebot.types';

export const DEMO_TIMELINE_REQUEST = timeline.request as TimelineRequest;
export const DEMO_TIMELINE = timeline.response as Timeline;

const BAG_COSTS = 'https://www.bag.admin.ch/de/krankenversicherung-praemien-und-kostenbeteiligung';
const BAG_FRANCHISES = 'https://www.bag.admin.ch/de/krankenversicherung-wahlfranchisen';

export const DEMO_ANSWER: AnswerResult = {
  behaviour: 'CALCULATE',
  label: 'CALCULATE',
  speech_text:
    'Bei einer Rechnung von 1000 Franken und einer Franchise von 300 Franken zahlen Sie 370 Franken. ' +
    'Zuerst zahlen Sie die Franchise, danach 10 Prozent Selbstbehalt.',
  display_text:
    'Sie zahlen 370 Franken, die CSS übernimmt 630 Franken. ' +
    'Zuerst zahlen Sie die Franchise von 300 Franken. ' +
    'Vom Rest zahlen Sie 10 % Selbstbehalt, höchstens 700 Franken im Jahr [1]. ' +
    'Eine höhere Franchise senkt die Prämie, aber Sie zahlen im Krankheitsfall mehr selbst [2]. ' +
    'Am besten wählen Sie die Franchise nach Ihren erwarteten Arztkosten.',
  citations: [
    { n: 1, title: 'Prämien und Kostenbeteiligung', url: BAG_COSTS, publisher: 'BAG', section: 'Selbstbehalt' },
    { n: 2, title: 'Wahlfranchisen', url: BAG_FRANCHISES, publisher: 'BAG', section: 'Wahlfranchisen' },
  ],
  numbers: {
    amounts: [300, 370, 630, 700, 1000],
    calculator: {
      bill: 1000, franchise_part: 300, co_payment: 70, customer: 370, insurer: 630,
      co_payment_cap: 700, franchise_remaining_after: 0, co_payment_cap_remaining_after: 630,
    },
  },
  follow_up_question: null,
  next_step: { type: 'mycss', label: 'Rechnung in myCSS einreichen' },
  uncertainty: null,
  locale: 'de-CH',
  speech_locale_used: 'de-CH',
  sentences: [
    { text: 'Sie zahlen 370 Franken, die CSS übernimmt 630 Franken.', status: 'calculated', sources: [], passage: null, overlap: 0 },
    { text: 'Zuerst zahlen Sie die Franchise von 300 Franken.', status: 'calculated', sources: [], passage: null, overlap: 0 },
    {
      text: 'Vom Rest zahlen Sie 10 % Selbstbehalt, höchstens 700 Franken im Jahr.',
      status: 'sourced',
      sources: [1],
      passage:
        'Nach der Franchise zahlen Erwachsene einen Selbstbehalt von 10 Prozent der Kosten, ' +
        'höchstens aber 700 Franken pro Jahr (Kinder 350 Franken).',
      overlap: 0.83,
    },
    {
      text: 'Eine höhere Franchise senkt die Prämie, aber Sie zahlen im Krankheitsfall mehr selbst.',
      status: 'sourced',
      sources: [2],
      passage:
        'Wer eine höhere Franchise wählt, erhält einen Rabatt auf der Prämie, trägt aber im Krankheitsfall ' +
        'einen grösseren Teil der Kosten selbst.',
      overlap: 0.71,
    },
    { text: 'Am besten wählen Sie die Franchise nach Ihren erwarteten Arztkosten.', status: 'general', sources: [], passage: null, overlap: 0.2 },
  ],
  session_id: null,
  fallback: false,
};
