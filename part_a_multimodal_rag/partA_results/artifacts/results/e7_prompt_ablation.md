## E7 - Prompt ablation and benchmark (test split, n=1, 3 runs per query, same model and retrieval)

| Prompt variant | Correctness | Faithfulness | Judge corr. 0-2 | Input tok | Output tok | P50 s | P95 s | Consistency |
|---|---|---|---|---|---|---|---|---|
| zero_shot | 1 | 1 | 2 | 1517 | 173 | 6.086 | 8.003 | 1 |
| fstring | 1 | 1 | 2 | 1566 | 130 | 5.021 | 6.099 | 1 |
| three_shot | 0 | 0 | 2 | 1891 | 38 | 1.974 | 3.306 | 1 |
| jinja2 | 1 | 1 | 2 | 1614 | 69 | 2.778 | 2.874 | 1 |
| create | 0 | 0 | 2 | 1633 | 47 | 2.071 | 3.398 | 1 |
| react | 1 | 1 | 2 | 3293 | 147 | 5.664 | 6.817 | 1 |
| jinja2_optimized | 1 | 1 | 2 | 1614 | 69 | 2.856 | 2.875 | 1 |
| naive baseline (whole pages, zero-shot) | 0 | - | - | 2359 | 126 | 5.851 | 5.851 | - |