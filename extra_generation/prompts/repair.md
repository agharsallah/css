The renderer rejected your JSON. Problems (path: what is wrong):
{% for e in errors %}
- {{ e }}
{% endfor %}

Fix exactly these problems and keep everything else. Remember: one value per category, only the fields listed for
each form, texts within their length, and only the NUMBERS listed{% if has_data %} (from the ANSWER and the DATA){% endif %}.
A number that is not allowed cannot simply be deleted: its field is required. Remove the whole slide, segment or
category it belongs to (and its value in every series), or turn the slide into `steps`, `bullets` or `compare`.
A problem marked UNSUPPORTED comes from the reviewer: that text says something the ANSWER does not say (or the
opposite). Rewrite it to say only what the answer says, or remove it; remove a slide that is then empty. A text
marked MEDICAL_REFER, PII_HANDOVER, REFUSE, DISCLOSE or REDIRECT: remove it.
{% if form == "auto" %}
If the input does not hold the amounts your chart needs, send a `slides` visual instead (no chart, no stat).
{% endif %}
Send the whole corrected JSON object again, nothing else.
