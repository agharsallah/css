# Choosing the form

Pick the form that matches the SHAPE of the numbers, not the topic:

| The numbers are ... | Form | Example question |
|---|---|---|
| one amount per option, to compare (franchises, years, models) | `bar` (`chart.type: "bar"`) | "Was zahle ich mit Franchise 300 und mit 2'500?" |
| one amount split into parts of the same kind (`stacked` bars) | `bar` with `"stacked": true` | "Franchise plus Selbstbehalt, je Franchise" |
| an amount that grows through time (months, bills one after the other) | `line` | "Wie viel habe ich dieses Jahr schon bezahlt?" |
| one total split into 2 to 5 parts that add up to it | `donut` | "Wer zahlt welchen Teil meiner Rechnung?" |
{% if form == "auto" %}
| no amounts to draw, or a process / a rule / two options to weigh | `slides` | "Wie funktioniert die Kostenbeteiligung?" |

A chart needs the AMOUNT of every bar, point or segment in the input. The names of options are not amounts:
"Franchise 300 or 2'500, the premium is higher or lower" gives two categories but no value for either, so it is
`slides` (a `compare` slide), never a chart with premiums you would have to invent. When the input lacks any value
the chart would need, make `slides`.
{% endif %}
