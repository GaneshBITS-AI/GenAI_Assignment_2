"""Structure-aware chunking per modality + ontology tagging.

text  : paragraphs grouped within a section up to max_tokens, overlap carried by trailing paragraph(s)
        ('fixed' strategy = plain sliding token window, used as the E2 comparison baseline)
table : one chunk per table; large tables split into row groups with the header repeated
image : one chunk per image (OCR text + caption [+ chart data]); tiny OCR noise dropped
Each chunk gets a contextual header ("[institution | doc_type | FY | section]") prepended ONLY to the
embedded text, so retrieval sees context while the LLM gets compact text.
"""
from __future__ import annotations

from collections import defaultdict

from .ontology import Ontology
from .tokens import count_tokens
from .types import Chunk, Element


def _split_words(text: str, max_tok: int, overlap: int, tok) -> list[str]:
    words = text.split()
    if tok(text) <= max_tok:
        return [text]
    approx = max(20, int(len(words) * max_tok / max(tok(text), 1)))
    step = max(10, approx - int(approx * overlap / max_tok))
    return [" ".join(words[i:i + approx]) for i in range(0, len(words), step) if words[i:i + approx]]


def chunk_document(els: list[Element], onto: Ontology, ccfg, tokenizer: str) -> list[Chunk]:
    if not els:
        return []
    tok = lambda s: count_tokens(s, tokenizer)  # noqa: E731
    rel = els[0].source
    first_text = " ".join(e.content for e in els if e.modality == "text" and e.page <= 2)
    dmeta = onto.doc_meta(rel, first_text)
    chunks: list[Chunk] = []
    max_t, ov = ccfg["max_tokens"], ccfg["overlap_tokens"]

    def add(page, modality, text, section, extra=None):
        text = text.strip()
        if not text:
            return
        n = len(chunks)
        header = f"[{dmeta['institution']} | {dmeta['doc_type']} | {dmeta['fiscal_year'] or 'n/a'} | {section[:80]}] " \
            if ccfg["contextual_header"] else ""
        topics = onto.chunk_topics(f"{section} {text}")
        meta = {**dmeta, "topics": topics, "topic": topics[0] if topics else "general", **(extra or {})}
        chunks.append(Chunk(f"{els[0].doc_id}::p{page}::{modality[0]}{n}", els[0].doc_id, rel, page, modality,
                            text, header + text, section, tok(text), meta))

    # ---- text
    by_page_sec = defaultdict(list)
    for e in els:
        if e.modality == "text":
            by_page_sec[(e.page, e.section)].append(e.content)
    if ccfg["strategy"] == "fixed":
        for (page, sec), paras in sorted(by_page_sec.items(), key=lambda kv: kv[0][0]):
            for piece in _split_words(" ".join(paras), max_t, ov, tok):
                add(page, "text", piece, sec)
    else:
        for (page, sec), paras in sorted(by_page_sec.items(), key=lambda kv: kv[0][0]):
            buf: list[str] = []
            for p in paras:
                for piece in _split_words(p, max_t, ov, tok):
                    if buf and tok(" ".join(buf + [piece])) > max_t:
                        add(page, "text", "\n".join(buf), sec)
                        tail = buf[-1] if tok(buf[-1]) <= ov * 2 else ""
                        buf = [tail] if tail else []
                    buf.append(piece)
            if buf:
                add(page, "text", "\n".join(buf), sec)

    # ---- tables
    for e in els:
        if e.modality != "table":
            continue
        lines = e.content.splitlines()
        head, rows = lines[:2], lines[2:]
        if tok(e.content) <= ccfg["table_max_tokens"]:
            add(e.page, "table", e.content, e.section, {"table_rows": len(rows)})
        else:
            group: list[str] = []
            for r in rows:
                if group and tok("\n".join(head + group + [r])) > ccfg["table_max_tokens"]:
                    add(e.page, "table", "\n".join(head + group), e.section, {"table_rows": len(group), "table_part": True})
                    group = []
                group.append(r)
            if group:
                add(e.page, "table", "\n".join(head + group), e.section, {"table_rows": len(group), "table_part": True})

    # ---- images
    for e in els:
        if e.modality != "image":
            continue
        if len(e.content) < 25:      # OCR noise only
            continue
        text = e.content if tok(e.content) <= max_t * 1.5 else _split_words(e.content, int(max_t * 1.5), 0, tok)[0]
        add(e.page, "image", text, e.section, {k: e.meta.get(k) for k in ("img_w", "img_h", "extractor") if k in e.meta})
    return chunks
