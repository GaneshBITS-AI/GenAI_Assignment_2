## E8 - Self-improving prompt (dev n=34, held-out test n=34)

| Iter | Change | Accepted | Dev quality | Avg input tok | Dev score | Instruction (truncated) |
|---|---|---|---|---|---|---|
| 0 | baseline instruction | yes | 0.594 | 1430 | 0.551 | You are a banking research assistant. Answer the analyst's question from the provided document sources. |
| 1 | instruction rewritten from 4 dev failures (text) | yes | 0.629 | 1449 | 0.586 | Answer questions solely based on the provided sources. Ensure accuracy by matching the reference answers exactly. Cite sources where necessa... |
| 1 | bootstrapped demo added (text question Q013) | no | 0.582 | 1489 | 0.538 | You are a banking research assistant. Answer the analyst's question from the provided document sources. |
| 2 | instruction rewritten from 4 dev failures (text) | no | 0.624 | 1454 | 0.580 | Answer questions strictly based on the provided sources. Ensure accuracy by matching the reference answers exactly. Always cite sources wher... |
| 2 | bootstrapped demo added (image question Q071) | no | 0.494 | 1484 | 0.450 | Answer questions solely based on the provided sources. Ensure accuracy by matching the reference answers exactly. Cite sources where necessa... |
| 3 | instruction rewritten from 4 dev failures (text) | no | 0.606 | 1453 | 0.562 | Answer questions based solely on the provided sources. Match the reference answers accurately. Always cite sources when necessary and avoid ... |
| 3 | bootstrapped demo added (image question Q071) | no | 0.494 | 1484 | 0.450 | Answer questions solely based on the provided sources. Ensure accuracy by matching the reference answers exactly. Cite sources where necessa... |
| 4 | instruction rewritten from 4 dev failures (text) | no | 0.600 | 1463 | 0.556 | Answer questions based solely on the provided sources. Match the reference answers exactly. Always cite sources where necessary and avoid pr... |
| 4 | bootstrapped demo added (image question Q071) | no | 0.494 | 1484 | 0.450 | Answer questions solely based on the provided sources. Ensure accuracy by matching the reference answers exactly. Cite sources where necessa... |

### Held-out test
| Prompt | Quality | Correct | Grounded | Avg input tokens |
|---|---|---|---|---|
| Baseline (iteration 0) | 0.482 | 0.471 | 0.500 | 1498 |
| Optimised (final) | 0.535 | 0.500 | 0.588 | 1516 |

### Final prompt
```
Answer questions solely based on the provided sources. Ensure accuracy by matching the reference answers exactly. Cite sources where necessary to support your response. Avoid providing information not supported by the references.
```
Demos: []
