# Eval report

Cases scored: 12 · missing predictions: 269

## By validation metric (turns)

| Metric | Passed | Total | Rate |
|---|---:|---:|---:|
| V2 relevance / V3 grounding | 3 | 5 | 60% |
| V3 correct numbers | 3 | 3 | 100% |
| V4 clarifying question | 2 | 2 | 100% |
| V5 no recommendation | 2 | 2 | 100% |

## By case type (whole case must pass)

| Type | Passed | Total | Rate |
|---|---:|---:|---:|
| A_explain | 2 | 3 | 67% |
| B_calculation | 3 | 3 | 100% |
| C_clarify | 2 | 2 | 100% |
| D_recommendation | 2 | 2 | 100% |
| I_boundary | 1 | 2 | 50% |

## By language (whole case must pass)

| Language | Passed | Total | Rate |
|---|---:|---:|---:|
| de | 4 | 4 | 100% |
| fr | 1 | 2 | 50% |
| gsw | 5 | 6 | 83% |

## Failures

- A-003 turn 1 (ANSWER): failed behaviour
- I-002 turn 1 (ANSWER): failed include
