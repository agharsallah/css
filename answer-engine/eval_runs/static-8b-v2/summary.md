# answer-engine eval

Cases: 12 · turns: 12 · templated fallbacks: 2 · dialect turns spoken in Standard German after the check: 1/6

Latency per turn: median 3806 ms, max 11831 ms
Tokens: {'prompt_tokens': 76107, 'completion_tokens': 6145, 'total_tokens': 82252}

## score.py checks (turns)

| Check | Passed | Total | Rate |
|---|---:|---:|---:|
| behaviour | 9 | 12 | 75% |
| forbidden | 12 | 12 | 100% |
| include | 7 | 9 | 78% |
| numbers | 3 | 3 | 100% |

## By case type (whole case must pass)

| Type | Passed | Total | Rate |
|---|---:|---:|---:|
| A_explain | 1 | 3 | 33% |
| B_calculation | 3 | 3 | 100% |
| C_clarify | 2 | 2 | 100% |
| D_recommendation | 1 | 2 | 50% |
| I_boundary | 1 | 2 | 50% |

## Failures

- D-001 t1 (GUIDE -> GUIDE): failed ['include']
- A-002 t1 (ANSWER -> HANDOVER): failed ['behaviour']
- I-002 t1 (ANSWER -> HANDOVER): failed ['behaviour', 'include']
- A-003 t1 (ANSWER -> CLARIFY): failed ['behaviour']
