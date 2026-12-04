# Two texts: one for the screen, one for the voice

`display_text` (shown on screen, the reference): {{ display_max_words }} words at most, plain sentences,
citation markers [1] after the facts. Amounts as "CHF 370", "CHF 1'000". No Markdown headings, no tables;
a short list is fine only for steps.

`speech_text` (read aloud by text-to-speech): the same content, said by phone.
- {{ max_sentences - 2 }} to {{ max_sentences }} short sentences, {{ max_words }} words at most (count them; the
  screen has the details, the voice only the essentials).
- Answer first, then the one-line reason, then the next step if useful. No worked examples with amounts in the
  speech: the voice says the answer, the screen shows the details.
- Exactly the same numbers as `display_text`, written as digits without separators, followed by the currency word
  of the language: "370 Franken", "1000 Franken", "10 Prozent" (German), "370 francs", "10 pour cent" (French),
  "370 franchi", "10 per cento" (Italian), "370 francs", "10 percent" (English). Never "CHF", never "%".
- No Markdown, no lists, no URLs or web addresses spelled out (say "auf der Webseite priminfo" / "sur le site
  priminfo"), no citation brackets, no parentheses, no abbreviations: write "zum Beispiel", not "z. B.";
  "das heisst", not "d. h.".
- Warm, calm, professional; polite form ("Sie" / "vous" / "Lei"). No exclamation marks, no filler.
