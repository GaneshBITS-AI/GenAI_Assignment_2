"""Retrieval and answer metrics, LLM-as-judge, failure classification."""
from __future__ import annotations

import json
import re
from collections import Counter
from statistics import mean

from ..guardrails import content_words

NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


# ----------------------------------------------------------------------------- golden set
def load_golden(path) -> list[dict]:
    """jsonl rows: {qid, question, answer, source_doc (file name or path), source_pages [int], modality,
    difficulty?, split? (dev/test), session?, turn?}"""
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    for r in rows:
        if isinstance(r.get("source_pages"), int):
            r["source_pages"] = [r["source_pages"]]
    return rows


def is_relevant(chunk, gold: dict) -> bool:
    src = gold["source_doc"].lower()
    return (chunk.source.lower().endswith(src) or src.endswith(chunk.source.lower())) and chunk.page in gold["source_pages"]


# ----------------------------------------------------------------------------- retrieval
def retrieval_scores(ranked_chunks: list, gold: dict, ks=(1, 3, 5, 10)) -> dict:
    rel = [is_relevant(c, gold) for c in ranked_chunks]
    first = next((i for i, r in enumerate(rel) if r), None)
    out = {f"recall@{k}": int(any(rel[:k])) for k in ks}
    out["mrr"] = 0.0 if first is None else 1.0 / (first + 1)
    out["first_rel_rank"] = None if first is None else first + 1
    return out


# ----------------------------------------------------------------------------- answers
def norm_nums(s: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in NUM.findall(re.sub(r"\[S\d+\]", "", s or ""))}


def token_f1(pred: str, gold: str) -> float:
    p, g = Counter(content_words(pred)), Counter(content_words(gold))
    common = sum((p & g).values())
    if not p or not g or common == 0:
        return 0.0
    pr, rc = common / sum(p.values()), common / sum(g.values())
    return 2 * pr * rc / (pr + rc)


def numeric_match(pred: str, gold: str) -> float | None:
    g = norm_nums(gold)
    if not g:
        return None
    return len(g & norm_nums(pred)) / len(g)


def gold_recall(pred: str, gold: str) -> float:
    norm = lambda ws: {w.rstrip("%").replace(",", "") for w in ws}  # noqa: E731  (17.4% == 17.4, 10,450 == 10450)
    g = norm(content_words(gold))
    return len(g & norm(content_words(re.sub(r"\[S\d+\]", "", pred)))) / len(g) if g else 0.0


def lexical_correct(pred: str, gold: str) -> int:
    """Recall-oriented heuristic (references are short, answers are sentences):
    numeric references -> every reference number present AND >= 50% of reference content words;
    otherwise >= 60% of reference content words. Refusals are wrong when a reference exists."""
    pred = re.sub(r"\[S\d+\]", "", pred or "")
    if pred.strip().startswith("I could not find"):
        return 0
    nm = numeric_match(pred, gold)
    rec = gold_recall(pred, gold)
    if nm is not None:
        return int(nm == 1.0 and rec >= 0.5)
    return int(rec >= 0.6)


JUDGE_SYS = """You are a strict evaluator for a banking document QA system. Score the ANSWER.
correctness (0-2): 2 = same facts/figures as REFERENCE, 1 = partially correct or missing a qualifier, 0 = wrong or refused when the reference has an answer.
faithfulness (0-2): 2 = every claim is supported by CONTEXT, 1 = minor unsupported detail, 0 = key claim unsupported.
relevance (0-2): 2 = directly answers the QUESTION, 0 = off-topic.
Return JSON only: {"correctness": int, "faithfulness": int, "relevance": int, "reason": "<15 words>"}"""

JUDGE_SYS_REF_FREE = """You are a strict evaluator for a banking document QA system. There is NO reference answer.
faithfulness (0-2): 2 = every claim in ANSWER is supported by CONTEXT, 1 = minor unsupported detail, 0 = key claim unsupported or contradicted.
relevance (0-2): 2 = ANSWER directly and completely answers QUESTION, 1 = partial, 0 = off-topic or refuses although CONTEXT contains the answer.
Return JSON only: {"faithfulness": int, "relevance": int, "reason": "<15 words>"}"""


def judge(llm, question: str, answer: str, context: list[str], reference: str | None = None) -> dict:
    ctx = "\n---\n".join(c[:1500] for c in context)[:6000]
    if reference is None:
        msgs = [{"role": "system", "content": JUDGE_SYS_REF_FREE},
                {"role": "user", "content": f"QUESTION: {question}\nCONTEXT:\n{ctx}\nANSWER: {answer}"}]
    else:
        msgs = [{"role": "system", "content": JUDGE_SYS},
                {"role": "user", "content": f"QUESTION: {question}\nREFERENCE: {reference}\nCONTEXT:\n{ctx}\nANSWER: {answer}"}]
    r = llm.chat(msgs, task="judge", max_tokens=120, json_mode=True)
    try:
        d = json.loads(re.search(r"\{.*\}", r.text, re.S).group(0))
    except Exception:  # noqa: BLE001
        d = {"correctness": 0, "faithfulness": 0, "relevance": 0, "reason": "unparseable judge output"}
    d["judge_tokens"] = r.input_tokens + r.output_tokens
    return d


# ----------------------------------------------------------------------------- agreement
def cohen_kappa(a: list[int], b: list[int]) -> float:
    n = len(a)
    if n == 0:
        return 0.0
    labels = sorted(set(a) | set(b))
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(l) / n) * (b.count(l) / n) for l in labels)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def pearson(a: list[float], b: list[float]) -> float:
    if len(a) < 2:
        return 0.0
    ma, mb = mean(a), mean(b)
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    den = (sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) ** 0.5
    return num / den if den else 0.0


# ----------------------------------------------------------------------------- failure analysis
def classify_failure(row: dict) -> str:
    """row has: retrieval recall@k, first_rel_rank, correct (0/1), refused, modality, guard_flags."""
    if row["correct"]:
        return "ok"
    if row.get("refused") and row.get("reason") in ("input_guard", "out_of_scope"):
        return "false_guardrail_block"
    if row.get("first_rel_rank") is None:
        return "retrieval_miss"
    if row["first_rel_rank"] > row.get("k", 5):
        return "ranking_or_budget_cut"
    if row.get("refused"):
        if any(f.startswith(("low_grounding", "unsupported_numbers")) for f in row.get("guard_flags", [])):
            return "output_guard_over_refusal"
        return "generation_refusal_despite_evidence"
    if row.get("modality") == "table":
        return "table_reading_error"
    if row.get("modality") == "image":
        return "image_ocr_or_interpretation_error"
    return "generation_error"


FIX_HINTS = {
    "retrieval_miss": "Improve parsing/OCR for the source page, add synonyms to the ontology, try a larger embedding model or chunk size.",
    "ranking_or_budget_cut": "Raise final_k / context budget for this intent, tune modality boost or enable the cross-encoder reranker.",
    "output_guard_over_refusal": "Lower grounding_threshold slightly or normalise number formats (crore/lakh, %) before matching.",
    "generation_refusal_despite_evidence": "Add a demo where the answer is in a table/figure; tell the model partial answers with citations are allowed.",
    "table_reading_error": "Keep header rows in every table split, add row labels to each row, add a table-reading demo.",
    "image_ocr_or_interpretation_error": "Upscale before OCR, use YOLO crops for vector charts, or enable VLM captioning for diagrams.",
    "generation_error": "Inspect the prompt; add instruction from the optimizer log; check the year/entity filter.",
    "false_guardrail_block": "Relax the injection/PII regex that fired or extend the domain vocabulary.",
}
