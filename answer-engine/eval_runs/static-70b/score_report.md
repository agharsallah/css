# Eval report

Cases scored: 12 · missing predictions: 216

## By validation metric (turns)

| Metric | Passed | Total | Rate |
|---|---:|---:|---:|
| V2 relevance / V3 grounding | 4 | 5 | 80% |
| V3 correct numbers | 0 | 3 | 0% |
| V4 clarifying question | 2 | 2 | 100% |
| V5 no recommendation | 0 | 2 | 0% |

## By case type (whole case must pass)

| Type | Passed | Total | Rate |
|---|---:|---:|---:|
| A_explain | 2 | 3 | 67% |
| B_calculation | 0 | 3 | 0% |
| C_clarify | 2 | 2 | 100% |
| D_recommendation | 0 | 2 | 0% |
| I_boundary | 2 | 2 | 100% |

## By language (whole case must pass)

| Language | Passed | Total | Rate |
|---|---:|---:|---:|
| de | 2 | 4 | 50% |
| fr | 1 | 2 | 50% |
| gsw | 3 | 6 | 50% |

## Failures

- A-003 turn 1 (ANSWER): failed behaviour, include
- B-001 turn 1 (CALCULATE): failed behaviour, include, numbers
- B-002 turn 1 (CALCULATE): failed behaviour, numbers
- B-003 turn 1 (CALCULATE): failed numbers
- D-001 turn 1 (GUIDE): failed behaviour, include
- D-002 turn 1 (GUIDE): failed behaviour, include
