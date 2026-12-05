# Output

Answer with ONE JSON object and nothing else: no text before or after it, no code fence, no comments.
{% if kind == "chart" %}
It is a chart{% if chart_type %} of type `{{ chart_type }}`{% endif %}:

```
{
  "kind": "chart",
  "version": 1,
  "locale": "{{ written_locale }}",
  "title": "...",            // required, at most {{ limits.short }} characters: what the chart shows
  "subtitle": "...",         // optional, at most {{ limits.text }}: the assumptions (franchise, age group)
  "alt": "...",              // required, at most {{ limits.alt }}: the chart in words, with its numbers
  "chart": { ... },          // required: exactly the form above
  "takeaway": "..."          // optional but wanted, at most {{ limits.text }}: the ONE sentence to remember
}
```
{% elif kind == "slides" %}
It is a slide deck:

```
{
  "kind": "slides",
  "version": 1,
  "locale": "{{ written_locale }}",
  "title": "...",            // required, at most {{ limits.short }} characters: the deck's subject
  "alt": "...",              // required, at most {{ limits.alt }}: what the slides show, in words
  "slides": [ ... ]          // required, 1-{{ max_slides }} slides, exactly the layouts above
}
```
{% else %}
It is either a chart (`"kind": "chart"`, with `title`, optional `subtitle`, `alt`, `chart`, optional `takeaway`)
or a slide deck (`"kind": "slides"`, with `title`, `alt`, `slides`), and always `"version": 1` and
`"locale": "{{ written_locale }}"`.
{% endif %}
The `//` comments above are explanations: never write comments in your JSON.
