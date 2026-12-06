# Corpus: Banking & Finance (121 public PDFs, ready to download)

The PDFs live in the **`financial files`** folder next to this repo (`GenAI_Assignment2/financial files/` in Google Drive). The location is set by `paths.corpus_dir` in `config.yaml`.

`corpus/sources.csv` lists 121 public documents from the Reserve Bank of India and 13 Indian banks and NBFCs.
Each row has a direct PDF link, collected from the publishers' own index pages (rbi.org.in, bank investor
relations sites, exchange filings) in November 2026. Download them in Colab, or on any machine with internet:

```bash
python scripts/download_corpus.py            # -> ../financial files/*.pdf, corpus/manifest.csv, corpus/download_report.csv
```

The script validates every file (real PDF, opens, larger than 20 KB), removes byte-identical duplicates, and
writes `manifest.csv` automatically. The manifest holds institution, aliases, doc_type and fiscal year, which
drive the ontology filters. It prints whether FR1 (at least 100 documents) passes.

| Category | Documents |
|---|---|
| RBI Master Direction | 29 |
| RBI Trend & Progress of Banking | 27 |
| Bank investor presentation | 26 |
| RBI annual report (chapter/appendix) | 19 |
| Bank annual report (section) | 10 |
| Monetary Policy Report | 2 |
| FSR | 2 |
| Bank press release | 2 |
| Basel III Pillar 3 | 2 |
| Bank financial results | 1 |
| Bank economic research | 1 |
| **Total** | **121** |

**Modalities.** Investor presentations and annual-report sections are slide-style PDFs full of charts and
infographics (image questions). RBI appendix tables, Pillar 3 disclosures and financial results are
table-dense (table questions). Master Directions and RBI chapters are mostly text (text questions).

**If some downloads fail.** Exchange-filing hosts such as `nsearchives.nseindia.com` and some bank sites
occasionally block automated downloads. The list has about 20 extra documents so that at least 100 should
still succeed. If not:
1. Open the failed URLs from `corpus/download_report.csv` in a browser.
2. Save the PDFs into the `financial files` folder using the file names in that report.
3. Run `python scripts/download_corpus.py --check`.

You can add your own PDFs or PPTX files too. Drop them in the `financial files` folder and add a row to
`corpus/manifest.csv`.

**PowerPoint files.** Indian banks publish their investor decks as PDFs, so this list has no `.pptx` files.
The PPTX parser (native tables, chart XML and pictures) still works; it is tested on `tests/fixtures`. To show
it on real data, add a few public `.pptx` decks, or say in the report that the presentations are distributed
as PDF.

**Before building.** Get the corpus approved by the instructor. All material is public. Keep `sources.csv`
in the submission so the inventory is reproducible.
