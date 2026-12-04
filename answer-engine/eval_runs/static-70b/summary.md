# answer-engine eval

Cases: 12 · turns: 12 · templated fallbacks: 5 · dialect turns spoken in Standard German after the check: 2/6

Latency per turn: median 23730 ms, max 43769 ms
Tokens: {'prompt_tokens': 72131, 'completion_tokens': 8783, 'total_tokens': 80914}

## score.py checks (turns)

| Check | Passed | Total | Rate |
|---|---:|---:|---:|
| behaviour | 7 | 12 | 58% |
| forbidden | 12 | 12 | 100% |
| include | 5 | 9 | 56% |
| numbers | 0 | 3 | 0% |

## By case type (whole case must pass)

| Type | Passed | Total | Rate |
|---|---:|---:|---:|
| A_explain | 2 | 3 | 67% |
| B_calculation | 0 | 3 | 0% |
| C_clarify | 2 | 2 | 100% |
| D_recommendation | 0 | 2 | 0% |
| I_boundary | 2 | 2 | 100% |

## Failures

- B-001 t1 (CALCULATE -> HANDOVER): failed ['behaviour', 'include', 'numbers']
- D-001 t1 (GUIDE -> HANDOVER): failed ['behaviour', 'include']
- B-002 t1 (CALCULATE -> HANDOVER): failed ['behaviour', 'numbers']
- D-002 t1 (GUIDE -> HANDOVER): failed ['behaviour', 'include']
- A-003 t1 (ANSWER -> HANDOVER): failed ['behaviour', 'include']
- B-003 t1 (CALCULATE -> CALCULATE): failed ['numbers']
