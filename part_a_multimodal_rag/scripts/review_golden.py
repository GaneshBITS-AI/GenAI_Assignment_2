"""Golden-set review helpers (Task A4): pre-screen drafted candidates and verify them in Colab.

The LLM-drafted rows in data/golden_candidates.csv are NOT a golden set. A group member must open each source
page, correct or reject the question/answer, and mark it verified. This module makes that fast:

  * prescreen()  - flags rows that are clearly unusable (answer not on the page, table-header gibberish,
                   placeholder text, missing file) so reviewers spend time only on plausible rows
  * page_png()   - renders the cited PDF page so the reviewer checks the answer against the real page
  * review_ui()  - an ipywidgets panel for Colab: edit question/answer/page, Accept / Reject, autosaves the CSV
  * status()     - verified counts per modality against the brief's minimum (30 total, 10 per modality)

Command line (outside Colab):  python scripts/review_golden.py --prescreen   # adds the auto_flag column
"""
from __future__ import annotations

import argparse
import csv
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "data" / "golden_candidates.csv"
FIELDS = ["qid", "modality", "question", "answer", "source_doc", "source_pages", "verified(y/n)", "auto_flag",
          "reviewer", "chunk_excerpt"]
TARGET_TOTAL, TARGET_PER_MODALITY = 30, 10


# ---------------------------------------------------------------- CSV I/O
def load(path: Path = CSV) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in FIELDS:
            r.setdefault(k, "")
    return rows


def save(rows: list[dict], path: Path = CSV) -> None:
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)


def save_row(row: dict, path: Path = CSV) -> None:
    """Write one reviewed row, re-reading the file first so reviewers working at the same time don't overwrite
    each other's decisions (each member can review a different modality in their own Colab session)."""
    rows = load(path)
    for r in rows:
        if r["qid"] == row["qid"]:
            for k in ("question", "answer", "source_pages", "verified(y/n)", "reviewer"):
                r[k] = row[k]
    save(rows, path)


# ---------------------------------------------------------------- pre-screen
_NUM = re.compile(r"-?\d[\d,]*\.?\d*")


def _norm(s: str) -> str:
    s = s.lower().replace("₹", "rs").replace(",", "")
    return re.sub(r"[^a-z0-9.%\- ]+", " ", s)


def page_text(corpus_dir: Path, source_doc: str, page: int) -> str | None:
    p = Path(corpus_dir) / source_doc
    if not p.exists():
        return None
    import pymupdf as fitz
    with fitz.open(p) as doc:
        if 1 <= page <= len(doc):
            return doc[page - 1].get_text()
    return ""


def first_page(r: dict) -> int:
    m = re.search(r"\d+", str(r.get("source_pages", "")))
    return int(m.group()) if m else 0


def prescreen_row(r: dict, corpus_dir: Path | None) -> list[str]:
    """Reasons a row is probably unusable. Empty list = worth a human look. Flags never verify anything."""
    q, a = r["question"].strip(), r["answer"].strip()
    flags = []
    if not q or not a:
        flags.append("empty question/answer")
    if "<" in q or "[" in q or "<" in a:
        flags.append("placeholder text")
    if len(q.split()) < 6:
        flags.append("question too short")
    # table-header gibberish such as "growth in Particulars from Quarter Ended 2.15 to Year Ended"
    if re.search(r"\bparticulars\b|\bquarter ended \d|\bcolumn\b|\brow \d", q, re.I) or len(_NUM.findall(q)) >= 3:
        flags.append("question built from table headers")
    if re.search(r"caption|photo|picture|name of the (person|institution)|years of experience|current position", q, re.I):
        flags.append("not a banking fact (caption / person)")
    if re.search(r"\b(the|this) (bank|company|entity)\b", q, re.I) and not re.search(r"\bRBI\b|Reserve Bank", q):
        flags.append("no institution named")
    if corpus_dir is not None:
        txt = page_text(corpus_dir, r["source_doc"], first_page(r))
        if txt is None:
            flags.append("source file not in corpus")
        elif r["modality"] != "image":  # image answers come from OCR, so they need not be in the PDF text layer
            nums = [n.replace(",", "") for n in _NUM.findall(a)]
            body = _norm(txt)
            if nums and not all(n.rstrip(".") in body for n in nums):
                flags.append("answer number not on page")
            elif not nums and _norm(a).strip() and _norm(a).strip() not in body:
                words = [w for w in _norm(a).split() if len(w) > 3]
                if words and sum(w in body for w in words) / len(words) < 0.6:
                    flags.append("answer text not on page")
    return flags


def prescreen(rows: list[dict], corpus_dir: Path | None) -> Counter:
    c = Counter()
    for r in rows:
        if r["verified(y/n)"].strip().lower() in ("y", "n"):
            continue  # a human already decided
        r["auto_flag"] = "; ".join(prescreen_row(r, corpus_dir))
        c["flagged" if r["auto_flag"] else "plausible"] += 1
    return c


# ---------------------------------------------------------------- status
def status(rows: list[dict]) -> dict:
    ok = [r for r in rows if r["verified(y/n)"].strip().lower() == "y"]
    per = Counter(r["modality"] for r in ok)
    return {"verified": len(ok), "per_modality": dict(per),
            "rejected": sum(r["verified(y/n)"].strip().lower() == "n" for r in rows),
            "undecided": sum(not r["verified(y/n)"].strip() for r in rows),
            "meets_brief": len(ok) >= TARGET_TOTAL and all(per.get(m, 0) >= TARGET_PER_MODALITY for m in ("text", "table", "image"))}


# ---------------------------------------------------------------- page image
def page_png(corpus_dir: Path, source_doc: str, page: int, zoom: float = 1.4) -> bytes | None:
    p = Path(corpus_dir) / source_doc
    if not p.exists():
        return None
    import pymupdf as fitz
    with fitz.open(p) as doc:
        if not 1 <= page <= len(doc):
            return None
        return doc[page - 1].get_pixmap(matrix=fitz.Matrix(zoom, zoom)).tobytes("png")


# ---------------------------------------------------------------- Colab review panel
def review_ui(corpus_dir: str | Path, path: Path = CSV, reviewer: str = "", show_flagged: bool = False,
              modality: str | None = None):
    """Interactive review in Colab/Jupyter. Every Accept/Reject is written to the CSV immediately.
    modality='text' | 'table' | 'image' limits the queue, so group members can split the work."""
    import ipywidgets as W
    from IPython.display import display

    corpus_dir = Path(corpus_dir)
    rows = load(path)
    queue = [i for i, r in enumerate(rows) if not r["verified(y/n)"].strip() and (show_flagged or not r["auto_flag"])
             and (modality is None or r["modality"] == modality)]
    # interleave modalities so all three reach 10 at a similar pace
    by_m = {m: [i for i in queue if rows[i]["modality"] == m] for m in ("text", "table", "image")}
    queue = [i for grp in zip(*[g + [None] * (max(map(len, by_m.values()), default=0) - len(g)) for g in by_m.values()])
             for i in grp if i is not None]
    state = {"pos": 0}

    head, flags_lbl = W.HTML(), W.HTML()
    q = W.Textarea(description="Question", layout=W.Layout(width="98%", height="60px"))
    a = W.Text(description="Answer", layout=W.Layout(width="98%"))
    pg = W.Text(description="Page(s)", layout=W.Layout(width="250px"))
    excerpt = W.HTML()
    img = W.Image(format="png", layout=W.Layout(max_width="900px", border="1px solid #ccc"))
    b_ok = W.Button(description="Accept (checked on page)", button_style="success", layout=W.Layout(width="220px"))
    b_no = W.Button(description="Reject", button_style="danger")
    b_skip = W.Button(description="Skip")
    out = W.HTML()

    def show():
        st = status(load(path))   # re-read: counts include other reviewers' work
        prog = " | ".join(f"{m}: {st['per_modality'].get(m, 0)}/{TARGET_PER_MODALITY}" for m in ("text", "table", "image"))
        if state["pos"] >= len(queue):
            head.value = f"<b>Queue finished.</b> Verified {st['verified']}/{TARGET_TOTAL} ({prog})."
            for w in (b_ok, b_no, b_skip):
                w.disabled = True
            return
        r = rows[queue[state["pos"]]]
        head.value = (f"<b>{state['pos'] + 1}/{len(queue)}</b> &nbsp; {r['qid']} &nbsp; <b>{r['modality'].upper()}</b> &nbsp; "
                      f"{r['source_doc']} &nbsp;&nbsp; <i>verified {st['verified']}/{TARGET_TOTAL} ({prog})</i>")
        flags_lbl.value = f"<span style='color:#b45309'>auto-flags: {r['auto_flag']}</span>" if r["auto_flag"] else ""
        q.value, a.value, pg.value = r["question"], r["answer"], str(r["source_pages"])
        excerpt.value = f"<small><b>chunk excerpt:</b> {r['chunk_excerpt'][:300]}</small>"
        png = page_png(corpus_dir, r["source_doc"], first_page(r))
        img.value = png or b""
        out.value = "" if png else "<span style='color:red'>page image not found - check file name / page</span>"

    def decide(v):
        def _(_btn):
            if state["pos"] >= len(queue):
                return
            r = rows[queue[state["pos"]]]
            if v:
                r["question"], r["answer"], r["source_pages"] = q.value.strip(), a.value.strip(), pg.value.strip()
                r["verified(y/n)"], r["reviewer"] = v, reviewer
                save_row(r, path)
            state["pos"] += 1
            show()
        return _

    b_ok.on_click(decide("y"))
    b_no.on_click(decide("n"))
    b_skip.on_click(decide(""))
    display(W.VBox([head, flags_lbl, q, W.HBox([a]), pg, excerpt, W.HBox([b_ok, b_no, b_skip]), out, img]))
    show()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=str(CSV))
    ap.add_argument("--corpus", default=None, help="folder with the PDFs (enables the 'answer on page' check)")
    ap.add_argument("--prescreen", action="store_true")
    args = ap.parse_args()
    rows = load(Path(args.csv))
    if args.prescreen:
        c = prescreen(rows, Path(args.corpus) if args.corpus else None)
        save(rows, Path(args.csv))
        print(f"pre-screen: {c['plausible']} plausible, {c['flagged']} flagged (flags are hints; a human still verifies)")
        for k, v in Counter(f for r in rows for f in r["auto_flag"].split("; ") if f).most_common():
            print(f"  {v:3d}  {k}")
    print(status(rows))


if __name__ == "__main__":
    main()
