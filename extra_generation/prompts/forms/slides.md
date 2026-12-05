# Form: slides (`kind: "slides"`)

A short deck that explains a process, a rule or a choice: 1 to {{ max_slides }} slides (never more). Each slide has
a `layout`, a `heading` (at most {{ limits.short }} characters) and an optional `say`. The fields of each layout are
fixed: use exactly these, no others.

| `layout` | Required fields | Optional | Use for |
|---|---|---|---|
| `title` | `heading` | `subheading` | the first slide: what this is about |
| `bullets` | `heading`, `bullets` (1-5 texts) | | a few facts side by side |
| `steps` | `heading`, `steps` (2-4 `{ "title", "text" }`) | | a process in order |
| `stat` | `heading`, `value` (at most 20 characters, e.g. "CHF 370"), `caption` | | one number that matters |
| `compare` | `heading`, `left`, `right` (each `{ "title", "points": [1-4 texts] }`) | | two options |
| `chart` | `heading`, `chart` (a bar, line or donut chart, as below) | `caption` | numbers as a picture |

- `say` (every layout, optional, at most 400 characters): what the voice says while this slide is shown. Spoken
  style: numbers and symbols in words ("dreihundertsiebzig Franken", "zehn Prozent"), no "CHF", no "%", no brackets.
- Start with a `title` slide when there are 3 or more slides. One idea per slide.
- A `stat` value and a `chart` slide follow rule 1: only numbers listed under NUMBERS. When the amounts a `stat`
  or `chart` slide would need are not there (an explanation without an example bill), do not make that slide:
  use `steps`, `bullets` or `compare` instead.
- A slides visual has no `chart`, `subtitle` or `takeaway` at the top level; those belong to a chart visual.

Reference shape (the content here is NOT yours, only the structure is{% if data_json %}; its amounts came from
ITS input, use those of yours{% endif %}):
```json
{{ example("slides_with_data" if data_json else "slides") }}
```
