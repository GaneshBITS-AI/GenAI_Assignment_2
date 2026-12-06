## E2 - Chunking and embedding configurations (dense retrieval only, no reranker)

| Configuration | #chunks | avg tokens | Recall@1 | Recall@5 | MRR | Table R@5 | Image R@5 |
|---|---|---|---|---|---|---|---|
| fixed-256 + bge-small | 15187 | 188 | 0.485 | 0.691 | 0.567 | 0.700 | 0.818 |
| structure-320 + bge-small | 13014 | 211 | 0.500 | 0.691 | 0.573 | 0.550 | 0.818 |
| structure-600 + bge-small | 9743 | 276 | 0.441 | 0.603 | 0.514 | 0.550 | 0.818 |
| structure-320 + e5-base | 13014 | 211 | 0.544 | 0.765 | 0.646 | 0.700 | 0.682 |