# Eval report

Cases scored: 12 · missing predictions: 269

## By validation metric (turns)

| Metric | Passed | Total | Rate |
|---|---:|---:|---:|
| V2 relevance / V3 grounding | 2 | 5 | 40% |
| V3 correct numbers | 3 | 3 | 100% |
| V4 clarifying question | 2 | 2 | 100% |
| V5 no recommendation | 1 | 2 | 50% |

## By case type (whole case must pass)

| Type | Passed | Total | Rate |
|---|---:|---:|---:|
| A_explain | 1 | 3 | 33% |
| B_calculation | 3 | 3 | 100% |
| C_clarify | 2 | 2 | 100% |
| D_recommendation | 1 | 2 | 50% |
| I_boundary | 1 | 2 | 50% |

## By language (whole case must pass)

| Language | Passed | Total | Rate |
|---|---:|---:|---:|
| de | 3 | 4 | 75% |
| fr | 1 | 2 | 50% |
| gsw | 4 | 6 | 67% |

## Failures

- A-002 turn 1 (ANSWER): failed behaviour
- A-003 turn 1 (ANSWER): failed behaviour
- D-001 turn 1 (GUIDE): failed include
- I-002 turn 1 (ANSWER): failed behaviour, include
