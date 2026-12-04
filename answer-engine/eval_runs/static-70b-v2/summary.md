# answer-engine eval

Cases: 12 · turns: 12 · templated fallbacks: 0 · dialect turns spoken in Standard German after the check: 0/6

Latency per turn: median 14148 ms, max 25683 ms
Tokens: {'prompt_tokens': 68864, 'completion_tokens': 7278, 'total_tokens': 76142}

## score.py checks (turns)

| Check | Passed | Total | Rate |
|---|---:|---:|---:|
| behaviour | 11 | 12 | 92% |
| forbidden | 12 | 12 | 100% |
| include | 8 | 9 | 89% |
| numbers | 3 | 3 | 100% |

## By case type (whole case must pass)

| Type | Passed | Total | Rate |
|---|---:|---:|---:|
| A_explain | 2 | 3 | 67% |
| B_calculation | 3 | 3 | 100% |
| C_clarify | 2 | 2 | 100% |
| D_recommendation | 2 | 2 | 100% |
| I_boundary | 1 | 2 | 50% |

## Failures

- I-002 t1 (ANSWER -> ANSWER): failed ['include']
- A-003 t1 (ANSWER -> CLARIFY): failed ['behaviour']
