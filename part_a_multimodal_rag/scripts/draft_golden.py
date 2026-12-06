"""Draft golden-set CANDIDATES from the indexed corpus for humans to verify (Task A4 helper).

    python scripts/draft_golden.py --n 60          # -> data/golden_candidates.csv

Samples chunks stratified by modality (text / table / image), asks the LLM for one specific question + answer
per chunk, and writes a CSV with source document and page. The group must then READ the source page, fix or
discard each candidate, and copy >= 30 verified rows (>= 10 per modality recommended) into
data/golden_set.jsonl. Unverified LLM-generated questions are NOT a golden set.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mmrag.config import load_config  # noqa: E402
from mmrag.pipeline import RAGSystem  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--config", default=None)
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--append", action="store_true",
                    help="keep existing rows (and their review decisions) and add new candidates after them")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    cfg = load_config(args.config)
    s = RAGSystem(cfg, llm="mock" if args.mock else "openai", use_reranker=False)
    rng = random.Random(args.seed)
    out = ROOT / "data" / "golden_candidates.csv"
    old, used = [], set()
    if args.append and out.exists():
        old = list(csv.DictReader(out.open(encoding="utf-8")))
        used = {(r["source_doc"], str(r["source_pages"])) for r in old}
    pools = {m: [c for c in s.index.chunks if c.modality == m and c.n_tokens >= 40 and (c.source, str(c.page)) not in used]
             for m in ("text", "table", "image")}
    fields = ["qid", "modality", "question", "answer", "source_doc", "source_pages", "verified(y/n)", "auto_flag",
              "reviewer", "chunk_excerpt"]
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(fields)
        for r in old:
            w.writerow([r.get(k, "") for k in fields])
        i = max([int(r["qid"][1:]) for r in old if r["qid"][1:].isdigit()] or [0])
        for m, pool in pools.items():
            for c in rng.sample(pool, min(args.n // 3, len(pool))):
                msgs = [{"role": "system", "content": "Write ONE specific, unambiguous factual question an analyst would ask that is "
                         "answered by this excerpt (name the institution and year if present) and its short exact answer. "
                         "For tables/charts ask for a specific value (a ratio, amount or growth figure) and say what it measures. "
                         "Never ask about captions, photo titles, people's names or 'the image'. "
                         "If the excerpt has no clear factual value, return empty strings for both. JSON only: {\"question\": str, \"answer\": str}"},
                        {"role": "user", "content": f"CHUNK: {c.text[:1800]}"}]
                r = s.llm.chat(msgs, task="qgen", max_tokens=150, json_mode=True)
                try:
                    qa = json.loads(r.text[r.text.find("{"): r.text.rfind("}") + 1])
                except Exception:  # noqa: BLE001
                    continue
                if not str(qa.get("question", "")).strip() or not str(qa.get("answer", "")).strip():
                    continue
                i += 1
                w.writerow([f"Q{i:03d}", m, qa.get("question", ""), qa.get("answer", ""), c.source, c.page, "", "", "",
                            c.text[:300].replace("\n", " ")])
    print(f"{i - len(old)} new candidates (total {i}) -> {out}. VERIFY each against the source page before using it.")


if __name__ == "__main__":
    main()
