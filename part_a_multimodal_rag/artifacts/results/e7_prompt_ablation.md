## E7 - Prompt ablation and benchmark (test split, n=34, 3 runs per query, same model and retrieval)

| Prompt variant | Correctness | Faithfulness | Judge corr. 0-2 | Input tok | Output tok | P50 s | P95 s | Consistency |
|---|---|---|---|---|---|---|---|---|
| zero_shot | 0.471 | 0.618 | 1.176 | 1407 | 92 | 3.913 | 8.554 | 0.765 |
| fstring | 0.471 | 0.824 | 1.324 | 1456 | 35 | 2.200 | 3.757 | 0.882 |
| three_shot | 0.471 | 0.735 | 1.294 | 1781 | 32 | 2.155 | 4.029 | 0.941 |
| jinja2 | 0.471 | 0.647 | 1.147 | 1498 | 36 | 2.233 | 4.155 | 0.941 |
| create | 0.471 | 0.706 | 1.324 | 1523 | 33 | 2.156 | 3.822 | 0.912 |
| react | 0.382 | 0.618 | 0.941 | 2884 | 107 | 5.774 | 9.694 | 0.559 |
| jinja2_optimized | 0.500 | 0.676 | 1.265 | 1516 | 37 | 2.233 | 4.046 | 0.912 |
| naive baseline (whole pages, zero-shot) | 0.441 | - | - | 2730 | 106 | 5.469 | 12.028 | - |