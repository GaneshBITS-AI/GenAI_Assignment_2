# Part A – Multimodal Document Retrieval System (Banking & Finance)

PCAM* ZG516 Applied Generative AI – Assignment 2, Part A (group).

The system answers analyst questions over 100+ public banking documents (annual reports, investor decks,
RBI circulars, Basel disclosures). It reads **text, tables and images** the way a reader would, and
returns grounded, cited answers quickly, consistently and with few tokens.

```
INGESTION  PDF/PPTX ─► parse text | tables (find_tables / pptx tables) | images (OCR, chart XML, optional YOLO crops)
                     ─► structure-aware chunking + ontology tags (0 LLM tokens) ─► bge embeddings ─► FAISS + BM25
QUERY      question ─► DoS check ─► input guardrail ─► ontology route ─► follow-up rewrite (memory) ─► semantic cache
                     ─► hybrid retrieval (dense+BM25, RRF, metadata filter, modality boost, rerank, token budget)
                     ─► Jinja2 prompt (ontology placeholders, self-optimised instruction) ─► LLM (Qwen2.5-7B via Ollama)
                     ─► output guardrail (citations, grounding, numbers) ─► answer + sources
```

## Layout

```
config.yaml                 all settings (parsing, chunking, embedding, retrieval, memory, guardrails, LLM, prompt)
ontology/ontology.yaml      metadata ontology: doc_type, topic, modality, sensitivity, query intents, FY patterns
mmrag/
  parsing.py                PDF (PyMuPDF) + PPTX (python-pptx) parsers, OCR, chart-XML extraction, YOLO option
  chunking.py               per-modality chunking, contextual headers, ontology tagging
  ontology.py               tagger (ingestion) and router (query)
  embeddings.py index.py    SentenceTransformer / CrossEncoder; FAISS exact IP + BM25 + metadata store
  retriever.py              hybrid, metadata-aware, multimodal fusion, rerank, token budget
  memory.py                 conversation memory (follow-up rewrite) + semantic cache
  guardrails.py             rate limiter, injection / PII / scope checks, citation + grounding checks
  prompts/                  7 prompt variants (zero-shot, f-string, 3-shot, Jinja2, CREATE, ReAct, optimised)
  optimizer.py              self-improving prompt loop (critique-and-rewrite + bootstrapped few-shot, dev/test)
  pipeline.py               end-to-end query path with timings and token accounting
  evaluation/metrics.py     Recall@k, MRR, correctness, faithfulness, LLM judge, agreement, failure taxonomy
scripts/run.py              experiments E1–E10 (one sub-command each) + report collation
scripts/draft_golden.py     drafts golden-set candidates for human verification
data/                       golden_set.jsonl (yours), guardrail_tests.jsonl, memory_dialogues.json
corpus/                     sources.csv (121 public PDF links) -> download_corpus.py -> ../financial files/ + manifest.csv
notebooks/PartA_Colab.ipynb end-to-end Colab run (GPU)
tests/                      synthetic fixtures + smoke-test config (no GPU needed)
```

## Run (Google Colab GPU, from Google Drive – see the notebook)

Upload the whole `GenAI_Assignment2` folder to *My Drive* and open `part_a_multimodal_rag/notebooks/PartA_Colab.ipynb` in Colab. It mounts Drive, works in place, downloads the corpus into `financial files/` only once, and caches the model weights in `ollama_models/`.

```bash
pip install -r requirements.txt && apt-get install -y tesseract-ocr libreoffice
ollama serve & ; ollama pull qwen2.5:7b-instruct
python scripts/download_corpus.py      # 121 public RBI + bank PDFs -> ../financial files (once; FR1 check)
python scripts/run.py ingest            # E1 (writes artifacts/preprocessing_record.csv, corpus_inventory.json)
python scripts/draft_golden.py --n 90   # draft candidates -> VERIFY -> python scripts/csv_to_golden.py
python scripts/run.py e2                # chunking x embedding comparison
python scripts/run.py e3                # text-only vs multimodal/metadata retrieval
python scripts/run.py e8 --iterations 4 # self-improving prompt (writes artifacts/optimized_prompt.json)
python scripts/run.py e7 --runs 3 --judge
python scripts/run.py e5                # golden + automatic evaluation + failures
python scripts/run.py e6                # consistency, latency, guardrail overhead, DoS, tokens vs naive
python scripts/run.py e4 ; python scripts/run.py e9
python scripts/run.py report            # -> docs/results_partA.md (paste into the report)
python scripts/run.py ask --chat        # E10 interactive demo
```

Smoke test with no GPU or downloads (synthetic fixtures, TF-IDF embedder, extractive mock LLM):
```bash
python tests/make_test_corpus.py
python scripts/run.py ingest --config tests/config_test.yaml --mock
python scripts/run.py e5 --config tests/config_test.yaml --mock
```
Mock numbers only prove that the code runs. **Never report them.**

## Design decisions mapped to constraints

| Constraint | Design decision |
|---|---|
| FR1 ≥ 100 docs | Batch ingestion with per-file error isolation; inventory + preprocessing record |
| FR2 text/table/image searchable | Tables → markdown chunks; images → OCR (block + sparse modes, upscaled) + captions; PPT charts → exact data from chart XML; optional YOLO figure crops and VLM captions |
| FR3 P95 < 90 s | Exact FAISS + BM25 on CPU (ms); one LLM call; budgeted context; semantic cache |
| FR4 guards < 6 s | All guards are regex/arithmetic/lexical (sub-millisecond); measured with and without |
| FR5 self-improving prompts | `optimizer.py` loop on the dev split → `optimized_prompt.json` loaded by the pipeline |
| NFR1 consistency | temperature 0 + fixed seed, exact search, deterministic tie-breaks, cache for repeats |
| NFR2 tokens | OCR text instead of pixels, ontology hard filters, top-k + token budget, compact source labels, cache |
