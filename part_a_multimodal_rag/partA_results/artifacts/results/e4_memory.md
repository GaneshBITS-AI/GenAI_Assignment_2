## E4 - Multi-turn memory demonstration

Design: short-term memory keeps the last 3 turns per session; follow-ups are detected (pronouns, ellipsis, 'what about...') and rewritten with the previous turn's entity/year/topic filters (heuristic, 0 extra LLM tokens). The previous Q/A (<=200 chars) goes into the prompt. Repeated questions are served from the semantic cache.

### Session M1
- **User:** What was IndusInd Bank's gross NPA ratio in Q2 FY26?
  - rewritten: `What was IndusInd Bank's gross NPA ratio in Q2 FY26?` | route: {'topics': ['asset_quality'], 'doc_types': ['financial_results'], 'modality_intent': 'table', 'institutions': ['IndusInd Bank'], 'fiscal_years': ['FY26']}
  - **Assistant:** IndusInd Bank's gross NPA ratio in Q2 FY26 was 4.68% [S2].
  - sources: ['IndusInd_Bank_Investor_Presentation_Q2FY26.pdf p.28 (table)']
- **User:** And its net NPA?
  - rewritten: `IndusInd Bank's net NPA in FY26?` | route: {'topics': ['asset_quality'], 'doc_types': [], 'modality_intent': 'table', 'institutions': ['IndusInd Bank'], 'fiscal_years': ['FY26']}
  - **Assistant:** IndusInd Bank's net NPA ratio in Q2 FY26 was 1.04% [S3].
  - sources: ['IndusInd_Bank_Investor_Presentation_Q4FY26.pdf p.26 (table)']
- **User:** What was its net interest margin?
  - rewritten: `What was IndusInd Bank's net interest margin in FY26?` | route: {'topics': ['profitability'], 'doc_types': [], 'modality_intent': 'table', 'institutions': ['IndusInd Bank'], 'fiscal_years': ['FY26']}
  - **Assistant:** I could not find enough evidence in the indexed documents to answer this reliably.
  - sources: []
### Session M2
- **User:** What does the RBI Know Your Customer direction say about periodic updation of KYC?
  - rewritten: `What does the RBI Know Your Customer direction say about periodic updation of KYC?` | route: {'topics': ['kyc_aml'], 'doc_types': [], 'modality_intent': None, 'institutions': ['Reserve Bank of India'], 'fiscal_years': []}
  - **Assistant:** According to the Reserve Bank of India's (RBI) (Commercial Banks – Know Your Customer) Directions, 2025, banks are required to adopt a risk-based approach for periodic updation of KYC. High-risk customers need to have their KYC updated at least once every two years, medium-risk customers once every eight years, and low-risk customers once every ten years from the date of account opening or last KYC updation. [S2]
  - sources: ['RBI_Master_Direction_Know_Your_Customer_2025.pdf p.42 (text)']
- **User:** How often for high-risk customers?
  - rewritten: `How often for high-risk customers?` | route: {'topics': [], 'doc_types': [], 'modality_intent': None, 'institutions': [], 'fiscal_years': []}
  - **Assistant:** I could not find enough evidence in the indexed documents to answer this reliably.
  - sources: []
- **User:** And what about low-risk customers?
  - rewritten: `what about low-risk customers for often high-risk customers?` | route: {'topics': [], 'doc_types': [], 'modality_intent': None, 'institutions': [], 'fiscal_years': []}
  - **Assistant:** For low-risk customers, banks are required to update KYC at least once every two years [S1]. This periodic updation policy does not specify a different frequency for high-risk customers, focusing instead on more intensive monitoring for them [S1].
  - sources: ['RBI_Master_Direction_Know_Your_Customer_2025.pdf p.42 (text)']
### Session M3
- **User:** What was Axis Bank's capital adequacy ratio in FY 2024-25 according to its annual report?
  - rewritten: `What was Axis Bank's capital adequacy ratio in FY 2024-25 according to its annual report?` | route: {'topics': ['capital_adequacy'], 'doc_types': ['annual_report'], 'modality_intent': 'table', 'institutions': ['Axis Bank'], 'fiscal_years': ['FY24', 'FY25']}
  - **Assistant:** Axis Bank's capital adequacy ratio in FY 2024-25 was 17.07% [S1].
  - sources: ['Axis_Bank_Annual_Report_2024-25_Statutory_Reports.pdf p.38 (table)']
- **User:** And its CASA?
  - rewritten: `Axis Bank's CASA in FY24?` | route: {'topics': ['liquidity'], 'doc_types': [], 'modality_intent': 'table', 'institutions': ['Axis Bank'], 'fiscal_years': ['FY24', 'FY25']}
  - **Assistant:** I could not find enough evidence in the indexed documents to answer this reliably.
  - sources: []