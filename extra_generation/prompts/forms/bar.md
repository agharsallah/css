# Form: bar chart (`kind: "chart"`, `chart.type: "bar"`)

Compares an amount across 1 to {{ limits.categories }} options.

```
"chart": {
  "type": "bar",
  "unit": "CHF" | "%" | "none",
  "x_label": "what the categories are (optional)",
  "y_label": "what the values are (optional)",
  "categories": ["300", "500", ...],               // 1-{{ limits.categories }} short labels, in a natural order
  "series": [ { "name": "...", "values": [..] } ], // 1-{{ limits.series }} series; EXACTLY one value per category, same order
  "stacked": false,                                // true: the series are parts of one total per category
  "highlight": "300",                              // ONLY if the input names the customer's own option: that category, same spelling
  "references": [ { "value": 700, "label": "..." } ] // optional, 0-2 dashed lines (a cap, a maximum)
}
```

- Every series has as many `values` as there are `categories`. Count them.
- `stacked: true` only when the series add up to one meaningful total per category (franchise + co-payment).
- `highlight` is the customer's own option, and only when the input says which one it is ("Ihre Franchise ist
  300"). The example highlights one because its input said so; when yours does not, write no `highlight`.
- A `reference` only for a number from the input that is a limit (the CHF 700 co-payment cap, a maximum).

Reference shape (the numbers here are NOT yours, only the structure is):
```json
{{ example("bar") }}
```
