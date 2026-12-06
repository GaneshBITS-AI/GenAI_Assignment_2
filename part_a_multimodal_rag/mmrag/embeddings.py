"""Embedding backends. SentenceTransformers in Colab; deterministic TF-IDF+SVD fallback for offline tests."""
from __future__ import annotations

import logging

import numpy as np

log = logging.getLogger(__name__)


class STEmbedder:
    def __init__(self, ecfg):
        from sentence_transformers import SentenceTransformer
        import torch
        dev = ecfg["device"] if ecfg["device"] != "auto" else ("cuda" if torch.cuda.is_available() else "cpu")
        self.model = SentenceTransformer(ecfg["model"], device=dev)
        self.qi, self.pp, self.bs = ecfg["query_instruction"], ecfg["passage_prefix"], ecfg["batch_size"]
        self.name = ecfg["model"]
        self.dim = self.model.get_sentence_embedding_dimension()

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        return self.model.encode([self.pp + t for t in texts], batch_size=self.bs, normalize_embeddings=True,
                                 show_progress_bar=len(texts) > 500, convert_to_numpy=True).astype("float32")

    def embed_query(self, q: str) -> np.ndarray:
        return self.model.encode([self.qi + q], normalize_embeddings=True, convert_to_numpy=True).astype("float32")


class TfidfEmbedder:
    """Offline fallback (no model download). Fitted on the corpus; NOT the reported configuration."""

    def __init__(self, ecfg, dim: int = 256):
        from sklearn.feature_extraction.text import TfidfVectorizer
        self.vec = TfidfVectorizer(sublinear_tf=True, ngram_range=(1, 2), min_df=1, max_features=60000)
        self.dim, self.svd, self.name = dim, None, "tfidf-svd (offline fallback)"

    def fit(self, texts):
        from sklearn.decomposition import TruncatedSVD
        X = self.vec.fit_transform(texts)
        k = max(2, min(self.dim, X.shape[1] - 1, X.shape[0] - 1))
        self.svd = TruncatedSVD(n_components=k, random_state=0).fit(X)
        self.dim = k

    def _t(self, texts):
        Z = self.svd.transform(self.vec.transform(texts)).astype("float32")
        return Z / (np.linalg.norm(Z, axis=1, keepdims=True) + 1e-9)

    def embed_passages(self, texts):
        if self.svd is None:
            self.fit(texts)
        return self._t(texts)

    def embed_query(self, q):
        return self._t([q])


def make_embedder(ecfg):
    if ecfg["model"] == "tfidf":
        return TfidfEmbedder(ecfg)
    try:
        return STEmbedder(ecfg)
    except Exception as e:  # noqa: BLE001
        log.warning("SentenceTransformer unavailable (%s) - using TF-IDF fallback", e)
        return TfidfEmbedder(ecfg)


class Reranker:
    def __init__(self, name: str):
        from sentence_transformers import CrossEncoder
        self.model = CrossEncoder(name, max_length=512)

    def score(self, query: str, texts: list[str]) -> list[float]:
        return [float(s) for s in self.model.predict([(query, t) for t in texts], batch_size=32)]
