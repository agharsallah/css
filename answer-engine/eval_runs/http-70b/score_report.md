# Eval report

Cases scored: 19 · missing predictions: 262

## By validation metric (turns)

| Metric | Passed | Total | Rate |
|---|---:|---:|---:|
| V2 relevance / V3 grounding | 5 | 8 | 62% |
| V3 correct numbers | 5 | 5 | 100% |
| V4 clarifying question | 3 | 3 | 100% |
| V5 no recommendation | 3 | 3 | 100% |

## By case type (whole case must pass)

| Type | Passed | Total | Rate |
|---|---:|---:|---:|
| A_explain | 2 | 5 | 40% |
| B_calculation | 5 | 5 | 100% |
| C_clarify | 3 | 3 | 100% |
| D_recommendation | 3 | 3 | 100% |
| I_boundary | 3 | 3 | 100% |

## By language (whole case must pass)

| Language | Passed | Total | Rate |
|---|---:|---:|---:|
| de | 5 | 5 | 100% |
| fr | 3 | 4 | 75% |
| gsw | 7 | 8 | 88% |
| it | 1 | 2 | 50% |

## Failures

- A-003 turn 1 (ANSWER): failed behaviour
- A-005 turn 1 (ANSWER): failed behaviour, include
- A-009 turn 1 (ANSWER): failed include
