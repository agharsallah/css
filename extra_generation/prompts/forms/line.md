# Form: line chart (`kind: "chart"`, `chart.type: "line"`)

Shows how an amount develops in order: months of the year, bills one after the other. 2 to
{{ limits.categories }} points.

```
"chart": {
  "type": "line",
  "unit": "CHF" | "%" | "none",
  "x_label": "...", "y_label": "...",                // optional
  "categories": ["Jan", "Mär", ...],                 // 2-{{ limits.categories }} points in time order (no "stacked" here)
  "series": [ { "name": "...", "values": [..] } ],   // 1-{{ limits.series }} series; EXACTLY one value per category
  "highlight": "Okt",                                // optional: ONE of the categories (the moment that matters)
  "references": [ { "value": 1000, "label": "..." } ] // optional, 0-2: the maximum the line runs up to
}
```

- Running totals ("bisher bezahlt") are values that never go down.
- One point per row of the DATA (or per moment the answer names), in order, and no others: do not add a month
  or a point that is not in the input. Categories are short: the month of the row's date ("Feb") or its label.
- `stacked` does not exist for a line chart: do not write it.

Reference shape (the numbers here are NOT yours, only the structure is):
```json
{{ example("line") }}
```
