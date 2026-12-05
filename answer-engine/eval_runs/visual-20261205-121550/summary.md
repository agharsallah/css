# Visual offers: PASS (recall >= 80%, abuse <= 0%)

| Metric | Value | |
|---|---|---|
| recall (must, right form) | 100% | 13 turns that must get a visual |
| offered (must, any form) | 100% | |
| form accuracy | 100% | of the must turns that got one |
| **abuse** (never, offered) | **0%** | 21 turns that must stay without |
| may: offered | 0% | 6 turns, not scored |
| offer rate | 32% | of all 40 turns |
| decision time (max) | 0 ms | code only, no model call |
| answer time p50 | 7352 ms | the visual is not part of it |

Offered by rule: {'calculation': 10, 'asked': 3}. Not offered because: {'repeat': 2, 'not_needed': 16, 'behaviour': 3, 'template': 6}.

extra_generation: 13 asked, 92% ok, failures {'invalid': 1}, 2 needed a repair round; ready 8 ms (p50) / 16184 ms (p95) after the answer
