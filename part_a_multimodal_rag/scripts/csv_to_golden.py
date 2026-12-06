"""Convert verified rows of data/golden_candidates.csv (verified = y) into data/golden_set.jsonl.
Adds a stratified dev/test split (50/50 per modality) used by E7/E8 so prompts are never tuned on test questions."""
import csv
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "golden_candidates.csv"
rows = [r for r in csv.DictReader(src.open(encoding="utf-8")) if r.get("verified(y/n)", "").strip().lower() == "y"]
by = defaultdict(list)
for r in rows:
    by[r["modality"]].append(r)
rng = random.Random(42)
out = []
for m, rs in by.items():
    rng.shuffle(rs)
    for i, r in enumerate(rs):
        out.append({"qid": r["qid"], "question": r["question"], "answer": r["answer"], "source_doc": r["source_doc"],
                    "source_pages": [int(p) for p in str(r["source_pages"]).replace(";", ",").split(",") if p.strip()],
                    "modality": m, "split": "dev" if i < len(rs) / 2 else "test"})
dst = ROOT / "data" / "golden_set.jsonl"
dst.write_text("\n".join(json.dumps(o, ensure_ascii=False) for o in out) + "\n")
print(f"{len(out)} verified questions -> {dst} | per modality: { {m: len(v) for m, v in by.items()} }")
if len(out) < 30:
    print("WARNING: the brief requires at least 30 golden questions covering text, table and image.")
