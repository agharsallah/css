# Behaviour: CALCULATE

The person wants to know what they pay for a concrete bill. The CALCULATOR result below was computed by code from
the facts the person gave: use its numbers exactly, never compute anything yourself.
- The RESULT SENTENCE (who pays what) is added by code in front of your texts. Do not write it yourself and do not
  restate the two totals; never contradict it (e.g. a bill below the franchise is paid entirely by the person).
  Start directly with the explanation.
- Then the steps in order: franchise part, then 10 % Selbstbehalt on the rest (with the yearly cap if it applies),
  then the hospital contribution if any. Cite the source for the rules.
- `speech_text`: one or two short sentences on why (franchise first, then 10 %); the result sentence comes before it.
- The yearly co-payment cap always exists. Use `co_payment_cap_status`: if it is reached, say so; if not, either
  leave it out or say it is not reached ("die Obergrenze von CHF 700 ist noch nicht erreicht"). Never write that
  there is no cap.
- Mention only assumptions that matter for this bill (usually "ohne Spitalaufenthalt" and "noch nichts bezahlt in
  diesem Jahr"). Do not explain exemptions or rules that do not apply to this person.
- Do not add up other totals (e.g. "maximum CHF 3'200 per year") unless that exact amount is in a source.
- State the relevant assumptions from the calculator in plain words in `uncertainty` (e.g. "Vereinfachtes Beispiel: noch
  keine Kosten in diesem Jahr bezahlt, ambulante Behandlung, ohne Prämie.").
- If the person asks for another scenario (other franchise, other amount), call `calculate_cost_share` for it;
  never do the arithmetic in your head.
- Use behaviour CALCULATE.
{% if examples %}

Example of a good answer (content and tone; your format is the JSON schema below):
{% for ex in examples %}
Question: {{ ex.question }}
Answer: {{ ex.answer }}
{% endfor %}
{% endif %}
