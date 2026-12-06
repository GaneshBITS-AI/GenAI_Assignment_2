## E3 - Retrieval design: text-only baseline vs multimodal / metadata-aware

| Retriever | Recall@1 | Recall@5 | Recall@10 | MRR | Text R@5 | Table R@5 | Image R@5 |
|---|---|---|---|---|---|---|---|
| Text-only dense (baseline) | 0 | 0 | 0 | 0.000 | 0 | 0 | 0 |
| Dense, all modalities | 0 | 0 | 0 | 0.000 | 0 | 0 | 0 |
| Hybrid dense+BM25 (RRF) | 0 | 0 | 0 | 0.000 | 0 | 0 | 0 |
| Multimodal + metadata routing | 0 | 0 | 0 | 0.000 | 0 | 0 | 0 |
| Multimodal + metadata + rerank | 0 | 0 | 0 | 0.000 | 0 | 0 | 0 |

### Examples
- **What was the Gross NPA ratio of <Bank> as of 31 March 2024?** (gold <Bank>_Annual_Report_2023-24.pdf p.[45])
  - text-only: ['Axis_Bank_Annual_Report_2024-25_Statutory_Reports.pdf p.35 (text)', 'RBI_Trend_Progress_Banking_2024-25_Ch4_Commercial_Banks.pdf p.15 (text)', 'RBI_Annual_Report_2025-26_12_RBI_Accounts.pdf p.21 (text)']
  - multimodal: ['Axis_Bank_Annual_Report_2024-25_Statutory_Reports.pdf p.35 (text)', 'RBI_Trend_Progress_Banking_2024-25_Ch5_Cooperative_Banks.pdf p.10 (text)', 'IDBI_Bank_Pillar3_Disclosures_Sep2025.pdf p.15 (table)']
  - route: {'topics': ['asset_quality'], 'doc_types': [], 'modality_intent': 'table', 'institutions': [], 'fiscal_years': []}
- **According to the chart in the Q2 FY25 investor presentation, what share of <Bank>'s transactions were digital?** (gold <Bank>_Investor_Presentation_Q2FY25.pptx p.[9])
  - text-only: ['SBI_Analyst_Presentation_Q4FY25.pdf p.46 (text)', 'SBI_Analyst_Presentation_Q4FY26.pdf p.36 (text)', 'Punjab_Sind_Bank_Investor_Presentation_Q3FY26.pdf p.39 (text)']
  - multimodal: ['SBI_Analyst_Presentation_Q4FY25.pdf p.46 (text)', 'SBI_Analyst_Presentation_Q4FY25.pdf p.50 (text)', 'Axis_Bank_Press_Release_Investor_Presentation_Q3FY26.pdf p.5 (text)']
  - route: {'topics': ['digital_banking'], 'doc_types': ['financial_results'], 'modality_intent': 'image', 'institutions': [], 'fiscal_years': ['FY25']}