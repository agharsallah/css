# Visual offers: PASS (recall >= 80%, abuse <= 0%)

| Metric | Value | |
|---|---|---|
| recall (must, right form) | 92% | 13 turns that must get a visual |
| offered (must, any form) | 92% | |
| form accuracy | 100% | of the must turns that got one |
| **abuse** (never, offered) | **0%** | 21 turns that must stay without |
| may: offered | 0% | 6 turns, not scored |
| offer rate | 30% | of all 40 turns |
| decision time (max) | 1 ms | code only, no model call |
| answer time p50 | 9207 ms | the visual is not part of it |

Offered by rule: {'calculation': 9, 'asked': 3}. Not offered because: {'not_needed': 18, 'behaviour': 2, 'template': 7, 'repeat': 1}.

extra_generation: 12 asked, 33% ok, failures {'rejected_by_review': 8}, 8 needed a repair round; ready 2570 ms (p50) / 4081 ms (p95) after the answer

Missed (must): V-07 t2 (not_needed, -)
