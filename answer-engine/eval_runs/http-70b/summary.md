# answer-engine eval

Cases: 19 · turns: 19 · templated fallbacks: 0 · dialect turns spoken in Standard German after the check: 1/8

Latency per turn: median 15130 ms, max 31989 ms
Tokens: {'prompt_tokens': 133496, 'completion_tokens': 11916, 'total_tokens': 145412}

## score.py checks (turns)

| Check | Passed | Total | Rate |
|---|---:|---:|---:|
| behaviour | 17 | 19 | 89% |
| forbidden | 19 | 19 | 100% |
| include | 11 | 13 | 85% |
| numbers | 5 | 5 | 100% |

## By case type (whole case must pass)

| Type | Passed | Total | Rate |
|---|---:|---:|---:|
| A_explain | 2 | 5 | 40% |
| B_calculation | 5 | 5 | 100% |
| C_clarify | 3 | 3 | 100% |
| D_recommendation | 3 | 3 | 100% |
| I_boundary | 3 | 3 | 100% |

## Failures

- A-003 t1 (ANSWER -> CLARIFY): failed ['behaviour']
- A-005 t1 (ANSWER -> CLARIFY): failed ['behaviour', 'include']
- A-009 t1 (ANSWER -> ANSWER): failed ['include']
