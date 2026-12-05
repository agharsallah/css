# Form: donut chart (`kind: "chart"`, `chart.type: "donut"`)

Splits ONE total into 2 to {{ limits.segments }} parts: who pays which part of one bill.

```
"chart": {
  "type": "donut",
  "unit": "CHF" | "%" | "none",
  "segments": [ { "label": "...", "value": 300 }, ... ], // 2-{{ limits.segments }} parts, every value >= 0
  "center_label": "CHF 1'000"                           // optional: the total, written out, in the hole
}
```

- The segments must add up to the total the answer talks about. Take every part from the input; do not compute
  "the rest" yourself unless that amount is written in the input.
- No `categories`, `series`, `stacked`, `highlight` or `references` in a donut.
- Labels say who pays: "Franchise (Sie)", "Selbstbehalt (Sie)", "CSS übernimmt".

Reference shape (the numbers here are NOT yours, only the structure is):
```json
{{ example("donut") }}
```
