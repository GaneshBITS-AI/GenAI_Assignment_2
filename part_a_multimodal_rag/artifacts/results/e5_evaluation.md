## E5 - Evaluation

### Golden set (hand-curated)

| Slice | n | Recall@5 | MRR | Correct (lexical) | Judge correctness 0-2 | Judge faithfulness 0-2 | Citation correct |
|---|---|---|---|---|---|---|---|
| all | 3 | 0 | 0.000 | 0.333 | 0.667 | 0.667 | 0 |
| text | 1 | 0 | 0.000 | 1 | 2 | 2 | 0 |
| table | 1 | 0 | 0.000 | 0 | 0 | 0 | 0 |
| image | 1 | 0 | 0.000 | 0 | 0 | 0 | 0 |

### Automatic approach A - reference-free LLM judge vs golden labels

| Statistic | Value |
|---|---|
| agreement_rate | 0.667 |
| cohen_kappa | 0.400 |
| pearson(auto_relevance, judge_correctness) | 0.500 |
| auto_pass_rate | 0.667 |
| gold_pass_rate | 0.333 |
| false_pass(auto says ok, gold wrong) | 1 |
| false_fail(auto says bad, gold right) | 0 |

### Automatic approach B - synthetic questions generated from corpus chunks (no labels)

| Modality | n | Source chunk in top-5 | Source page in top-5 |
|---|---|---|---|
| text | 15 | 0.733 | 0.800 |
| table | 15 | 0.600 | 0.667 |
| image | 15 | 0.400 | 0.467 |

### Failure analysis

| Failure type | count | Proposed fix |
|---|---|---|
| retrieval_miss | 2 | Improve parsing/OCR for the source page, add synonyms to the ontology, try a larger embedding model or chunk size. |

#### Failure cases (first 6)

- **Q001 (table)** What was the Gross NPA ratio of <Bank> as of 31 March 2024?
  - gold: 2.24%
  - system: The Gross NPA ratio of Axis Bank as of 31 March 2024 was 1.43%. [S4]
  - cause: `retrieval_miss` (first relevant rank=None, flags=[])
  - fix: Improve parsing/OCR for the source page, add synonyms to the ontology, try a larger embedding model or chunk size.
- **Q003 (image)** According to the chart in the Q2 FY25 investor presentation, what share of <Bank>'s transactions were digital?
  - gold: 97%
  - system: I could not find enough evidence in the indexed documents to answer this reliably.
  - cause: `retrieval_miss` (first relevant rank=None, flags=['refusal'])
  - fix: Improve parsing/OCR for the source page, add synonyms to the ontology, try a larger embedding model or chunk size.