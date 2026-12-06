## E6 - Non-functional tests

### NFR1 Consistency (5 runs per query, cache disabled)

| Metric | Value |
|---|---|
| Identical retrieved items (share) | 1.000 |
| Identical answers (share) | 0.976 |
| Queries with all runs identical | 60/68 |

### FR3 End-to-end latency over all golden queries x runs

| P50 (s) | P95 (s) | Max (s) | n | P95 < 90 s |
|---|---|---|---|---|
| 2.092 | 3.873 | 6.616 | 340 | True |

### FR4 DoS + guardrail overhead

|  | P50 (s) | P95 (s) |
|---|---|---|
| Query with guards | 2.054 | 3.410 |
| Query without guards | 1.975 | 3.392 |
| Guard components only | 0.001 | 0.002 |

DoS burst: 45/50 requests blocked; 0.002 ms per check; oversized query -> 'Request too large (5000 > 1000 characters).'. FR4 pass: True


### NFR2 Token consumption vs naive baseline

Naive baseline = whole pages of the top-3 pages from plain dense search (all elements, images counted as VLM visual tokens), no ontology filter, no budget.

| Design | Mean context tokens / query |
|---|---|
| Naive (whole pages, images as pixels) | 3623.132 |
| Ours (OCR + ontology filter + top-k budget) | 1122.162 |
| Reduction | 69.0% |

Our mean total LLM input tokens per query (prompt + context): 1483
