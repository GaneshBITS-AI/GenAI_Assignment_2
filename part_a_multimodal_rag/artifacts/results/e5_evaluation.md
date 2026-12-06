## E5 - Evaluation

### Golden set (hand-curated)

| Slice | n | Recall@5 | MRR | Correct (lexical) | Judge correctness 0-2 | Judge faithfulness 0-2 | Citation correct |
|---|---|---|---|---|---|---|---|
| all | 68 | 0.824 | 0.708 | 0.588 | 1.368 | 1.412 | 0.500 |
| text | 26 | 0.846 | 0.734 | 0.692 | 1.692 | 1.692 | 0.615 |
| table | 20 | 0.800 | 0.742 | 0.600 | 1.400 | 1.500 | 0.650 |
| image | 22 | 0.818 | 0.645 | 0.455 | 0.955 | 1 | 0.227 |

### Automatic approach A - reference-free LLM judge vs golden labels

| Statistic | Value |
|---|---|
| agreement_rate | 0.853 |
| cohen_kappa | 0.659 |
| pearson(auto_relevance, judge_correctness) | 0.705 |
| auto_pass_rate | 0.735 |
| gold_pass_rate | 0.647 |
| false_pass(auto says ok, gold wrong) | 8 |
| false_fail(auto says bad, gold right) | 2 |

### Automatic approach B - synthetic questions generated from corpus chunks (no labels)

| Modality | n | Source chunk in top-5 | Source page in top-5 |
|---|---|---|---|
| text | 15 | 0.733 | 0.800 |
| table | 15 | 0.733 | 0.800 |
| image | 15 | 0.400 | 0.467 |

### Failure analysis

| Failure type | count | Proposed fix |
|---|---|---|
| retrieval_miss | 9 | Improve parsing/OCR for the source page, add synonyms to the ontology, try a larger embedding model or chunk size. |
| generation_error | 6 | Inspect the prompt; add instruction from the optimizer log; check the year/entity filter. |
| output_guard_over_refusal | 5 | Lower grounding_threshold slightly or normalise number formats (crore/lakh, %) before matching. |
| table_reading_error | 3 | Keep header rows in every table split, add row labels to each row, add a table-reading demo. |
| image_ocr_or_interpretation_error | 3 | Upscale before OCR, use YOLO crops for vector charts, or enable VLM captioning for diagrams. |
| generation_refusal_despite_evidence | 2 | Add a demo where the answer is in a table/figure; tell the model partial answers with citations are allowed. |

#### Failure cases (first 6)

- **Q017 (text)** What was the headline CPI inflation rate for October 2025?
  - gold: 0.25 per cent
  - system: According to the Reserve Bank of India's monetary policy report for FY27, the headline CPI inflation rate for October 2025 was 0.3 per cent — its lowest level in the earlier series (2012=100) — before rising to 1.3 per cent in December, the latest available reading under this series [S3].
  - cause: `retrieval_miss` (first relevant rank=None, flags=[])
  - fix: Improve parsing/OCR for the source page, add synonyms to the ontology, try a larger embedding model or chunk size.
- **Q030 (text)** What was the Other OPEX for the previous quarter in crores?
  - gold: 2700
  - system: The Other OPEX for the previous quarter was Rs. 2,700 crores. [S1]
  - cause: `generation_error` (first relevant rank=1, flags=[])
  - fix: Inspect the prompt; add instruction from the optimizer log; check the year/entity filter.
- **Q019 (text)** What was the Other Expenses value for Q1 FY27?
  - gold: 2,773
  - system: According to the table in [S2], the Other Expenses value for Q1 FY27 was Rs. 5,729 Cr.
  - cause: `retrieval_miss` (first relevant rank=None, flags=[])
  - fix: Improve parsing/OCR for the source page, add synonyms to the ontology, try a larger embedding model or chunk size.
- **Q002 (text)** What is the net change in cash and cash equivalents for the period?
  - gold: 718.99
  - system: The net change in cash and cash equivalents for the period is -2508,64,47 as shown in the financial results of Punjab National Bank for the half year ended 30.09.2025 [S1].
  - cause: `generation_error` (first relevant rank=2, flags=[])
  - fix: Inspect the prompt; add instruction from the optimizer log; check the year/entity filter.
- **Q028 (text)** What was the FOB international price of 92RON Singapore Gasoline in March 2024?
  - gold: 148.3
  - system: The FOB international price of 92RON Singapore Gasoline in March 2024 was 211.4. [S1]
  - cause: `generation_error` (first relevant rank=1, flags=[])
  - fix: Inspect the prompt; add instruction from the optimizer log; check the year/entity filter.
- **Q029 (text)** How many Pradhan Mantri Suraksha Bima Yojana (PMSBY) accounts were there in March 2025?
  - gold: 542.89
  - system: According to the data provided in [S1], the number of Pradhan Mantri Suraksha Bima Yojana (PMSBY) accounts in March 2025 was 560.51 million.
  - cause: `generation_error` (first relevant rank=1, flags=[])
  - fix: Inspect the prompt; add instruction from the optimizer log; check the year/entity filter.