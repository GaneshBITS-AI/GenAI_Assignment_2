"""Ingestion path: corpus -> parse (text/table/image + OCR) -> chunk + ontology -> embed -> index.
Writes a preprocessing record (per-document stats) and corpus inventory for E1/FR1."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import logging
import time
from collections import Counter
from pathlib import Path

from .chunking import chunk_document
from .config import Config
from .embeddings import make_embedder
from .index import HybridIndex, save_embedder_state
from .ontology import Ontology
from .parsing import build_parsers, parse_file
from .types import Chunk, Element

log = logging.getLogger(__name__)
EXTS = {".pdf", ".pptx", ".ppt"}


def list_corpus(cfg: Config) -> list[Path]:
    root = cfg.path("corpus_dir")
    return sorted(p for p in root.rglob("*") if p.suffix.lower() in EXTS and not p.name.startswith("~$"))


_WORKER: dict = {}


def _init_worker(pcfg: dict, conv_dir: str):
    """Runs once per worker process: build parsers (OCR, optional YOLO) once, not per file."""
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")      # one Tesseract thread per process -> no CPU oversubscription
    _WORKER["parsers"] = build_parsers(pcfg)
    _WORKER["conv"] = Path(conv_dir)


def _parse_one(args: tuple[str, str]) -> tuple[str, list[dict], float, str]:
    path, rel = args
    pdfp, pptp = _WORKER["parsers"]
    t0 = time.perf_counter()
    try:
        els = [e.to_dict() for e in parse_file(Path(path), rel, pdfp, pptp, _WORKER["conv"])]
        err = ""
    except Exception as e:  # noqa: BLE001
        els, err = [], f"{type(e).__name__}: {e}"
    return rel, els, round(time.perf_counter() - t0, 2), err


def _cache_key(f: Path, pcfg: dict) -> str:
    st = f.stat()
    knobs = json.dumps({k: pcfg.get(k) for k in ("ocr_engine", "ocr_passes", "layout_detection", "image_captioning",
                                                    "min_image_px", "table_min_drawings", "ocr_scanned_pages")}, sort_keys=True)
    return hashlib.md5(f"{f.name}|{st.st_size}|{int(st.st_mtime)}|{knobs}".encode()).hexdigest()[:16]


def parse_corpus(cfg: Config, limit: int = 0) -> tuple[list[Element], list[dict]]:
    """Parse every document in parallel. Each parsed file is cached (artifacts/parse_cache), so an interrupted or
    repeated run only parses new/changed files."""
    root, art = cfg.path("corpus_dir"), cfg.path("artifacts")
    art.mkdir(parents=True, exist_ok=True)
    pcfg = dict(cfg["parsing"])
    cache_dir = art / "parse_cache"
    use_cache = pcfg.get("parse_cache", True)
    cache_dir.mkdir(exist_ok=True)
    files = list_corpus(cfg)[: limit or None]
    results: dict[str, tuple[list[dict], float, str, bool]] = {}
    todo = []
    for f in files:
        rel = str(f.relative_to(root))
        cp = cache_dir / f"{_cache_key(f, pcfg)}.json"
        if use_cache and cp.exists():
            d = json.loads(cp.read_text(encoding="utf-8"))
            results[rel] = (d["elements"], d["seconds"], d["error"], True)
        else:
            todo.append((str(f), rel, cp))
    workers = pcfg.get("workers") or os.cpu_count() or 2
    print(f"{len(files)} documents: {len(files) - len(todo)} from cache, {len(todo)} to parse with {workers} worker(s)")
    t_all = time.perf_counter()
    if todo:
        from concurrent.futures import ProcessPoolExecutor, as_completed
        cp_for = {rel: cp for _, rel, cp in todo}
        # largest files first -> better load balance across workers
        todo.sort(key=lambda t: -Path(t[0]).stat().st_size)
        with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker,
                                 initargs=(pcfg, str(art / "converted"))) as ex:
            futs = [ex.submit(_parse_one, (p, rel)) for p, rel, _ in todo]
            for i, fut in enumerate(as_completed(futs), 1):
                rel, els, secs, err = fut.result()
                results[rel] = (els, secs, err, False)
                if use_cache and not err:
                    cp_for[rel].write_text(json.dumps({"elements": els, "seconds": secs, "error": err}, ensure_ascii=False),
                                           encoding="utf-8")
                c = Counter(e["modality"] for e in els)
                eta = (time.perf_counter() - t_all) / i * (len(todo) - i)
                print(f"[{i}/{len(todo)}] {rel[:60]:60s} p={max((e['page'] for e in els), default=0):>4} "
                      f"txt={c['text']:>4} tab={c['table']:>3} img={c['image']:>3} {secs:6.1f}s  ETA {eta / 60:5.1f} min"
                      f"{' ERR ' + err if err else ''}", flush=True)
                if err:
                    log.warning("failed %s: %s", rel, err)
    all_els, record = [], []
    for f in files:
        rel = str(f.relative_to(root))
        dicts, secs, err, cached = results[rel]
        els = [Element(**{**d, "bbox": tuple(d["bbox"]) if d.get("bbox") else None}) for d in dicts]
        c = Counter(e.modality for e in els)
        record.append({"file": rel, "type": f.suffix.lower().lstrip("."), "pages_or_slides": max((e.page for e in els), default=0),
                       "text_elements": c["text"], "tables": c["table"], "images": c["image"],
                       "ocr_chars": sum(e.meta.get("ocr_chars", 0) for e in els),
                       "chart_xml": sum(1 for e in els if e.meta.get("extractor") == "pptx.chart_xml"),
                       "scanned_pages_ocr": sum(1 for e in els if e.meta.get("extractor") == "full_page_ocr"),
                       "parse_seconds": secs, "cached": cached, "error": err})
        all_els += els
    print(f"Parsing done in {(time.perf_counter() - t_all) / 60:.1f} min ({len(all_els)} elements)")
    with (art / "elements.jsonl").open("w", encoding="utf-8") as fh:
        for e in all_els:
            fh.write(json.dumps(e.to_dict(), ensure_ascii=False) + "\n")
    with (art / "preprocessing_record.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(record[0].keys()) if record else ["file"])
        w.writeheader(); w.writerows(record)
    return all_els, record


def chunk_corpus(cfg: Config, els: list[Element] | None = None, out_name: str = "chunks.jsonl") -> list[Chunk]:
    art = cfg.path("artifacts")
    if els is None:
        els = [Element(**json.loads(l)) for l in (art / "elements.jsonl").read_text(encoding="utf-8").splitlines() if l]
    onto = Ontology(cfg.path("ontology"), cfg.path("manifest"))
    by_doc: dict[str, list[Element]] = {}
    for e in els:
        by_doc.setdefault(e.doc_id, []).append(e)
    chunks = []
    for did, de in by_doc.items():
        chunks += chunk_document(de, onto, cfg["chunking"], cfg["llm"]["tokenizer"])
    with (art / out_name).open("w", encoding="utf-8") as fh:
        for c in chunks:
            fh.write(json.dumps(c.to_dict(), ensure_ascii=False) + "\n")
    return chunks


def build_index(cfg: Config, chunks: list[Chunk] | None = None, index_dir: str = "index") -> HybridIndex:
    art = cfg.path("artifacts")
    if chunks is None:
        chunks = [Chunk.from_dict(json.loads(l)) for l in (art / "chunks.jsonl").read_text(encoding="utf-8").splitlines() if l]
    emb = make_embedder(cfg["embedding"])
    t0 = time.perf_counter()
    vecs = emb.embed_passages([c.embed_text for c in chunks])
    idx = HybridIndex(chunks, vecs, emb.name)
    idx.save(art / index_dir)
    save_embedder_state(emb, art / index_dir)
    print(f"Indexed {len(chunks)} chunks with {emb.name} (dim={vecs.shape[1]}) in {time.perf_counter() - t0:.1f}s")
    return idx


def inventory(cfg: Config) -> dict:
    art = cfg.path("artifacts")
    rec = list(csv.DictReader((art / "preprocessing_record.csv").open()))
    chunks = [json.loads(l) for l in (art / "chunks.jsonl").read_text(encoding="utf-8").splitlines() if l]
    cm = Counter(c["modality"] for c in chunks)
    inv = {"documents": len(rec), "pdf": sum(r["type"] == "pdf" for r in rec),
           "ppt_pptx": sum(r["type"] in ("ppt", "pptx") for r in rec),
           "pages_slides": sum(int(r["pages_or_slides"]) for r in rec),
           "tables": sum(int(r["tables"]) for r in rec), "images": sum(int(r["images"]) for r in rec),
           "docs_with_tables": sum(int(r["tables"]) > 0 for r in rec),
           "docs_with_images": sum(int(r["images"]) > 0 for r in rec),
           "ocr_chars": sum(int(r["ocr_chars"]) for r in rec), "parse_errors": sum(bool(r["error"]) for r in rec),
           "chunks": len(chunks), "chunks_text": cm["text"], "chunks_table": cm["table"], "chunks_image": cm["image"],
           "doc_types": dict(Counter(c["meta"]["doc_type"] for c in chunks)),
           "topics": dict(Counter(c["meta"]["topic"] for c in chunks).most_common(12))}
    (art / "corpus_inventory.json").write_text(json.dumps(inv, indent=2))
    return inv
