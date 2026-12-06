"""Vector store: FAISS exact inner-product index + BM25 + JSONL metadata store.

Exact (Flat) search is used deliberately: with ~10-50k chunks it is fast enough on CPU and it is
fully deterministic, which the consistency requirement (NFR1) needs. ANN indexes (HNSW/IVF) trade
determinism and recall for speed we do not need at this corpus size.
"""
from __future__ import annotations

import json
import pickle
import re
from pathlib import Path

import numpy as np

from .types import Chunk

_TOK = re.compile(r"[a-z0-9][a-z0-9.%]*")


def bm25_tokens(text: str) -> list[str]:
    return _TOK.findall(text.lower())


class HybridIndex:
    def __init__(self, chunks: list[Chunk], vectors: np.ndarray, embedder_name: str):
        import faiss
        from rank_bm25 import BM25Okapi
        self.chunks, self.vectors, self.embedder_name = chunks, vectors, embedder_name
        self.faiss = faiss.IndexFlatIP(vectors.shape[1])
        self.faiss.add(vectors)
        self.bm25 = BM25Okapi([bm25_tokens(c.embed_text) for c in chunks])
        self.meta_cols = {k: np.array([str(c.meta.get(k, "")) for c in chunks]) for k in ("institution", "fiscal_year", "doc_type")}
        self.modality = np.array([c.modality for c in chunks])

    def mask(self, hard_filters: dict) -> np.ndarray:
        m = np.ones(len(self.chunks), dtype=bool)
        for k, vals in hard_filters.items():
            m &= np.isin(self.meta_cols[k], list(vals))
        return m

    def dense_search(self, qv: np.ndarray, k: int, mask: np.ndarray | None = None):
        n = len(self.chunks) if mask is not None and not mask.all() else min(k, len(self.chunks))
        D, I = self.faiss.search(qv, n)
        out = [(int(i), float(d)) for i, d in zip(I[0], D[0]) if i >= 0 and (mask is None or mask[i])]
        return sorted(out, key=lambda x: (-x[1], x[0]))[:k]

    def bm25_search(self, query: str, k: int, mask: np.ndarray | None = None):
        scores = self.bm25.get_scores(bm25_tokens(query))
        if mask is not None:
            scores = np.where(mask, scores, -1e9)
        order = np.lexsort((np.arange(len(scores)), -scores))[:k]   # deterministic tie-break by index
        return [(int(i), float(scores[i])) for i in order if scores[i] > 0]

    # ------------------------------------------------------------ persistence
    def save(self, d: Path):
        d.mkdir(parents=True, exist_ok=True)
        np.save(d / "vectors.npy", self.vectors)
        with (d / "chunks.jsonl").open("w", encoding="utf-8") as f:
            for c in self.chunks:
                f.write(json.dumps(c.to_dict(), ensure_ascii=False) + "\n")
        (d / "index_meta.json").write_text(json.dumps({"embedder": self.embedder_name, "n": len(self.chunks),
                                                       "dim": int(self.vectors.shape[1])}))

    @staticmethod
    def load(d: Path) -> "HybridIndex":
        chunks = [Chunk.from_dict(json.loads(l)) for l in (d / "chunks.jsonl").read_text(encoding="utf-8").splitlines() if l]
        vecs = np.load(d / "vectors.npy")
        meta = json.loads((d / "index_meta.json").read_text())
        return HybridIndex(chunks, vecs, meta["embedder"])


def save_embedder_state(embedder, d: Path):
    if hasattr(embedder, "vec"):   # tfidf fallback must persist its fitted vocabulary
        with (d / "tfidf.pkl").open("wb") as f:
            pickle.dump((embedder.vec, embedder.svd, embedder.dim), f)


def load_embedder_state(embedder, d: Path):
    p = d / "tfidf.pkl"
    if hasattr(embedder, "vec") and p.exists():
        with p.open("rb") as f:
            embedder.vec, embedder.svd, embedder.dim = pickle.load(f)
