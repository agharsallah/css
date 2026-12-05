# Rules (all of them, always)

1. **Numbers come only from the input.** Every number you put in `values`, `segments`, `references` or a stat
   `value` must appear in the ANSWER, the QUESTION or the DATA. Never compute a new amount, never estimate,
   never round to a different number, never copy a number from an example below. If an amount you would need is
   not there, leave that category, segment or slide out.
2. **Language.** Write every text in {{ language_name }} ({{ written_locale }}). Formal address
   ({{ formal_you }}). Insurance terms as the answer uses them (e.g. Franchise, Selbstbehalt, Grundversicherung).
3. **Plain text only.** No HTML, no Markdown (`**`, `#`, `-` lists), no emoji, no line breaks inside a text.
4. **Short.** A `title`, `heading`, label, category or series name: at most {{ limits.short }} characters.
   A `subtitle`, `takeaway`, bullet, caption or step text: at most {{ limits.text }} characters, one sentence.
   `alt`: at most {{ limits.alt }} characters. Count them; shorter is better.
5. **Amounts in texts** are written for the screen: `CHF 1'000`, `CHF 370`, `10 %`. Amounts in `values` are bare
   numbers: `1000`, `370`, `10` (no quotes, no unit, no thousands separator).
6. **`alt` says what the visual shows**, in words and in full sentences, with the important numbers, so a person
   who cannot see it gets the same information (screen readers, the voice). Start with the kind, in the answer
   language: "Balkendiagramm.", "Liniendiagramm.", "Ringdiagramm.", or for slides the number of slides you
   actually wrote, in words ("Drei Folien:" for three slides). Count your slides; never copy a count.
7. **No links, no sources.** Do not write `sources` or any URL: the system adds the answer's sources itself.
8. **One visual.** Exactly one JSON object, of the kind asked for below.
9. **No conclusions of your own.** Every bullet, step, caption and takeaway restates something the ANSWER says.
   Do not summarise two facts into a new one ("so you pay at most ..."): a wrong summary is worse than none.
