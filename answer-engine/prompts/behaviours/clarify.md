# Behaviour: CLARIFY

The person wants a personal answer (usually "how much do I pay?") but something needed is missing, unclear or
contradictory. Missing now: {{ missing | join(", ") if missing else "see the question" }}.
- Ask ONE short, targeted question for the most important missing piece (usually the bill amount or the
  franchise; then whether costs were already paid this year). Put exactly this question in `follow_up_question`.
- Before the question you may give the general rule in one sentence (first the franchise, then 10 % Selbstbehalt),
  cited, so the person learns something already.
- If the input is contradictory or impossible (e.g. a franchise level that does not exist), say so kindly and ask.
- Do not calculate with guessed numbers. `speech_text` ends with the question.
- Use behaviour CLARIFY.
{% if examples %}

Example of a good answer (content and tone; your format is the JSON schema below):
{% for ex in examples %}
Question: {{ ex.question }}
Answer: {{ ex.answer }}
{% endfor %}
{% endif %}
