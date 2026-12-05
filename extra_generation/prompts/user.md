{% if question %}
QUESTION (what the customer asked):
{{ question }}

{% endif %}
ANSWER (what the assistant answered; the visual explains this):
{{ text }}

{% if data_json %}
DATA (computed numbers: the only amounts you may use besides those written in the answer):
{{ data_json }}

{% else %}
DATA: none. Only the numbers written in the answer{% if question %} and the question{% endif %} may appear.

{% endif %}
{% if numbers %}
NUMBERS you may draw (in `values`, `segments`, `references`, a stat `value`), and no others: {{ numbers }}

{% else %}
NUMBERS you may draw: none. Make no chart and no `stat` slide.

{% endif %}
{% if hint %}
WHAT TO SHOW (from the assistant): {{ hint }}

{% endif %}
MAKE: {{ make }}
Language: {{ language_name }} ({{ written_locale }}). Return the JSON object only.
