## E3 - Retrieval design: text-only baseline vs multimodal / metadata-aware

| Retriever | Recall@1 | Recall@5 | Recall@10 | MRR | Text R@5 | Table R@5 | Image R@5 |
|---|---|---|---|---|---|---|---|
| Text-only dense (baseline) | 0.353 | 0.515 | 0.559 | 0.428 | 0.692 | 0.150 | 0.636 |
| Dense, all modalities | 0.500 | 0.691 | 0.706 | 0.573 | 0.692 | 0.550 | 0.818 |
| Hybrid dense+BM25 (RRF) | 0.471 | 0.750 | 0.765 | 0.576 | 0.808 | 0.650 | 0.773 |
| Multimodal + metadata routing | 0.382 | 0.765 | 0.838 | 0.548 | 0.808 | 0.700 | 0.773 |
| Multimodal + metadata + rerank | 0.632 | 0.824 | 0.868 | 0.716 | 0.846 | 0.800 | 0.818 |

### Examples
- **What was the total number of Self Help Groups as of the fiscal year shown in the table?** (gold RBI_Trend_Progress_Banking_2024-25_AppIV13_Microfinance.pdf p.[1])
  - text-only: ['RBI_Master_Direction_Credit_Information_Reporting_2025.pdf p.10 (text)', 'RBI_Master_Direction_Credit_Information_Reporting_2025.pdf p.9 (text)', 'Axis_Bank_Annual_Report_2024-25_Statutory_Reports.pdf p.21 (text)']
  - multimodal: ['RBI_Trend_Progress_Banking_2024-25_AppIV13_Microfinance.pdf p.1 (table)', 'RBI_Trend_Progress_Banking_2024-25_Ch4_Commercial_Banks.pdf p.17 (table)', 'Axis_Bank_Annual_Report_2024-25_Statutory_Reports.pdf p.110 (table)']
  - route: {'topics': [], 'doc_types': [], 'modality_intent': 'table', 'institutions': [], 'fiscal_years': []}
- **What are the different types of off-balance sheet positions listed in the table?** (gold RBI_Master_Direction_Asset_Liability_Management_2025.pdf p.[156])
  - text-only: ['RBI_Master_Direction_Asset_Liability_Management_2025.pdf p.157 (text)', 'RBI_Master_Direction_Capital_Market_Risk_2026.pdf p.16 (text)', 'IDBI_Bank_Pillar3_Disclosures_Sep2025.pdf p.43 (text)']
  - multimodal: ['RBI_Master_Direction_Asset_Liability_Management_2025.pdf p.157 (table)', 'IDBI_Bank_Pillar3_Disclosures_Sep2025.pdf p.46 (table)', 'IDBI_Bank_Pillar3_Disclosures_Sep2025.pdf p.41 (table)']
  - route: {'topics': [], 'doc_types': [], 'modality_intent': 'table', 'institutions': [], 'fiscal_years': []}
- **What is the percentage of assets under management in Q3-2026?** (gold ICICI_Bank_Investor_Presentation_Q3FY26.pdf p.[56])
  - text-only: ['RBI_Trend_Progress_Banking_2024-25_Ch2_Global_Banking.pdf p.12 (text)', 'SBI_Annual_Report_2024-25_Directors_Report.pdf p.85 (text)', 'Axis_Bank_Annual_Report_2024-25_Statutory_Reports.pdf p.36 (text)']
  - multimodal: ['ICICI_Bank_Investor_Presentation_Q3FY26.pdf p.56 (table)', 'ICICI_Bank_Investor_Presentation_Q3FY26.pdf p.5 (text)', 'Axis_Bank_Annual_Report_2024-25_Business_Performance_Review.pdf p.21 (table)']
  - route: {'topics': [], 'doc_types': [], 'modality_intent': 'table', 'institutions': [], 'fiscal_years': []}
- **What is the inflow category for merchant purchases?** (gold RBI_Master_Direction_Asset_Liability_Management_2025.pdf p.[111])
  - text-only: ['RBI_Master_Direction_Asset_Liability_Management_2025.pdf p.62 (text)', 'RBI_Master_Direction_Asset_Liability_Management_2025.pdf p.36 (text)', 'RBI_Master_Direction_Asset_Liability_Management_2025.pdf p.73 (text)']
  - multimodal: ['RBI_Master_Direction_Asset_Liability_Management_2025.pdf p.167 (table)', 'RBI_Master_Direction_Asset_Liability_Management_2025.pdf p.111 (table)', 'RBI_Master_Direction_Asset_Liability_Management_2025.pdf p.129 (table)']
  - route: {'topics': [], 'doc_types': [], 'modality_intent': 'table', 'institutions': [], 'fiscal_years': []}