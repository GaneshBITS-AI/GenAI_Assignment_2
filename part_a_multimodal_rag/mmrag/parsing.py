"""Multimodal parsing of PDFs and PowerPoint decks into text / table / image Elements.

PDF  (PyMuPDF):
  text   - layout blocks, heading detection by font size, table regions removed to avoid duplication
  tables - page.find_tables() -> markdown (header row kept)
  images - embedded rasters -> OCR (Tesseract) + caption heuristics (nearby "Figure/Chart/Source" text)
           scanned pages (no text layer) -> full-page OCR
           optional DocLayout-YOLO: render page, detect figure/table regions (incl. vector charts) -> crop -> OCR
PPTX (python-pptx):
  text   - title + text frames (group shapes recursed) + speaker notes
  tables - native tables -> markdown
  charts - native chart XML -> categories x series table (exact numbers, zero OCR error)
  images - picture shapes -> OCR
Legacy .ppt/.doc are converted to .pptx/.pdf with LibreOffice when available.
"""
from __future__ import annotations

import hashlib
import io
import logging
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path

from .types import Element

log = logging.getLogger(__name__)
CAPTION_RE = re.compile(r"^\s*(fig(ure)?|chart|graph|exhibit|diagram|source|table)\b[\s.:\-\d]*", re.I)


# ----------------------------------------------------------------------------- helpers
def table_to_markdown(rows: list[list]) -> str:
    rows = [[re.sub(r"\s+", " ", str(c or "")).strip() for c in r] for r in rows if r and any(c for c in r)]
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    head, body = rows[0], rows[1:]
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * width]
    out += ["| " + " | ".join(r) + " |" for r in body]
    return "\n".join(out)


def clean_ocr(text: str) -> str:
    lines = []
    for ln in text.splitlines():
        ln = re.sub(r"\s+", " ", ln).strip()
        if len(re.sub(r"[^A-Za-z0-9]", "", ln)) >= 2:  # drop OCR noise lines
            lines.append(ln)
    return "\n".join(lines)


class OCR:
    def __init__(self, engine: str = "tesseract", lang: str = "eng", passes: int = 2):
        self.engine, self.lang, self._reader, self.passes = engine, lang, None, passes

    def __call__(self, img, mode: str = "sparse") -> str:  # PIL image
        """mode='sparse' (figures/charts: psm 12 finds scattered labels and bar values) | 'page' (scanned pages: psm 3)."""
        try:
            if self.engine == "easyocr":
                import numpy as np
                if self._reader is None:
                    import easyocr
                    self._reader = easyocr.Reader([self.lang[:2]], gpu=True, verbose=False)
                return clean_ocr("\n".join(self._reader.readtext(np.array(img), detail=0, paragraph=True)))
            import pytesseract
            from PIL import Image as _I
            g = img.convert("L")
            if max(g.size) < 2000:  # upscale: large OCR gain for small chart labels / bar values
                f = min(2.0, 2000 / max(g.size)) if max(g.size) > 1000 else 2.0
                g = g.resize((int(g.width * f), int(g.height * f)), _I.LANCZOS)
            if mode == "page":
                return clean_ocr(pytesseract.image_to_string(g, lang=self.lang, config="--psm 3"))
            if self.passes == 1:   # fast mode: one sparse pass (keeps chart labels/values, may miss some diagram text)
                return clean_ocr(pytesseract.image_to_string(g, lang=self.lang, config="--psm 11"))
            # figures: union of block layout (psm 3: diagram boxes, sentences) and sparse text (psm 12: chart
            # labels, bar values), de-duplicated so the extra recall costs few tokens
            block = clean_ocr(pytesseract.image_to_string(g, lang=self.lang, config="--psm 3")).splitlines()
            sparse = clean_ocr(pytesseract.image_to_string(g, lang=self.lang, config="--psm 12")).splitlines()
            seen = " ".join(block).lower()
            return "\n".join(block + [l for l in sparse if l.lower() not in seen])
        except Exception as e:  # noqa: BLE001
            log.warning("OCR failed: %s", e)
            return ""


def phash(img, size: int = 8) -> str:
    g = img.convert("L").resize((size, size))
    px = list(g.getdata())
    avg = sum(px) / len(px)
    return "".join("1" if p > avg else "0" for p in px)


def convert_legacy(path: Path, out_dir: Path) -> Path | None:
    target = {".ppt": "pptx", ".doc": "pdf"}.get(path.suffix.lower())
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not target or not soffice:
        return None
    out_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run([soffice, "--headless", "--convert-to", target, "--outdir", str(out_dir), str(path)],
                   capture_output=True, timeout=180)
    out = out_dir / f"{path.stem}.{target}"
    return out if out.exists() else None


# ----------------------------------------------------------------------------- YOLO layout (optional)
class LayoutDetector:
    """DocLayout-YOLO wrapper; returns [(label, (x0,y0,x1,y1)), ...] in pixel coords of the rendered page."""

    def __init__(self, weights: str):
        from huggingface_hub import hf_hub_download
        try:
            from doclayout_yolo import YOLOv10 as YOLO
        except ImportError:
            from ultralytics import YOLO
        local = hf_hub_download(repo_id=weights, filename="doclayout_yolo_docstructbench_imgsz1024.pt") \
            if "/" in weights and not weights.endswith(".pt") else weights
        self.model = YOLO(local)

    def __call__(self, img) -> list[tuple[str, tuple[float, float, float, float]]]:
        res = self.model.predict(img, imgsz=1024, conf=0.35, verbose=False)[0]
        names = res.names
        return [(names[int(c)], tuple(map(float, b))) for c, b in zip(res.boxes.cls, res.boxes.xyxy)]


# ----------------------------------------------------------------------------- PDF
class PDFParser:
    def __init__(self, cfg, ocr: OCR, layout: LayoutDetector | None = None, captioner=None):
        self.cfg, self.ocr, self.layout, self.captioner = cfg, ocr, layout, captioner
        self.seen_hashes: Counter = Counter()

    def parse(self, path: Path, doc_id: str, rel: str) -> list[Element]:
        import pymupdf
        from PIL import Image
        els: list[Element] = []
        doc = pymupdf.open(path)
        self.seen_hashes = Counter()          # logo de-duplication is per document (deterministic in parallel runs)
        dicts = [p.get_text("dict") for p in doc]   # parse each page layout once, reuse below
        sizes = [s["size"] for d in dicts for b in d["blocks"] if b.get("type") == 0
                 for l in b["lines"] for s in l["spans"] if s["text"].strip()][:20000]
        body = sorted(sizes)[len(sizes) // 2] if sizes else 10
        section = ""
        for pno, page in enumerate(doc, start=1):
            # --- tables first (so their regions can be excluded from text)
            table_boxes = []
            try:
                n_draw = len(page.get_cdrawings()) if self.cfg.get("table_min_drawings", 0) else 999
                tables = page.find_tables().tables if n_draw >= self.cfg.get("table_min_drawings", 0) else []
                for t in tables:
                    md = table_to_markdown(t.extract())
                    if md and md.count("\n") >= 2:
                        table_boxes.append(pymupdf.Rect(t.bbox))
                        els.append(Element(doc_id, rel, pno, "table", md, section, tuple(t.bbox),
                                           {"extractor": "pymupdf.find_tables", "rows": md.count("\n") - 1}))
            except Exception as e:  # noqa: BLE001
                log.debug("find_tables failed p%d: %s", pno, e)
            # --- text blocks with heading detection
            d = dicts[pno - 1]
            text_chars = 0
            blocks_txt = []
            for b in d["blocks"]:
                if b.get("type") != 0:
                    continue
                r = pymupdf.Rect(b["bbox"])
                if any(r.intersects(tb) and (r & tb).get_area() > 0.5 * r.get_area() for tb in table_boxes):
                    continue
                spans = [s for l in b["lines"] for s in l["spans"] if s["text"].strip()]
                if not spans:
                    continue
                txt = " ".join(" ".join(s["text"] for s in l["spans"]) for l in b["lines"]).strip()
                txt = re.sub(r"\s+", " ", txt)
                text_chars += len(txt)
                maxsize = max(s["size"] for s in spans)
                is_bold = all("bold" in s["font"].lower() for s in spans)
                if (maxsize >= body * 1.25 or (is_bold and len(txt) < 90)) and len(txt) < 140:
                    section = txt
                blocks_txt.append((r, txt))
            for r, txt in blocks_txt:
                els.append(Element(doc_id, rel, pno, "text", txt, section, tuple(r), {}))
            # --- images
            els += self._page_images(page, pno, doc_id, rel, section, blocks_txt, Image)
            # --- scanned page fallback
            if self.cfg["ocr_scanned_pages"] and text_chars < 30 and not table_boxes:
                pix = page.get_pixmap(dpi=self.cfg["render_dpi"])
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                txt = self.ocr(img, mode="page")
                if txt:
                    els.append(Element(doc_id, rel, pno, "text", txt, section, None,
                                       {"extractor": "full_page_ocr", "ocr_chars": len(txt)}))
            # --- optional YOLO: catches vector-drawn charts that have no embedded raster
            if self.layout is not None:
                els += self._yolo_regions(page, pno, doc_id, rel, section, Image)
        doc.close()
        return els

    def _caption_for(self, rect, blocks_txt) -> str:
        best, bestd = "", 1e9
        for r, txt in blocks_txt:
            vertical_gap = min(abs(r.y0 - rect.y1), abs(rect.y0 - r.y1))
            overlap_x = min(r.x1, rect.x1) - max(r.x0, rect.x0) > 0
            if overlap_x and vertical_gap < 60:
                score = vertical_gap - (100 if CAPTION_RE.match(txt) else 0)
                if score < bestd:
                    best, bestd = txt[:300], score
        return best

    def _page_images(self, page, pno, doc_id, rel, section, blocks_txt, Image) -> list[Element]:
        out = []
        min_px = self.cfg["min_image_px"]
        for info in page.get_image_info(xrefs=True):
            xref = info.get("xref")
            if not xref:
                continue
            try:
                pix = page.parent.extract_image(xref)
                img = Image.open(io.BytesIO(pix["image"])).convert("RGB")
            except Exception:  # noqa: BLE001
                continue
            if min(img.size) < min_px:
                continue
            h = phash(img)
            self.seen_hashes[h] += 1
            if self.cfg["dedupe_images"] and self.seen_hashes[h] > 2:  # repeated logo/banner
                continue
            import pymupdf
            rect = pymupdf.Rect(info["bbox"])
            ocr = self.ocr(img)
            caption = self._caption_for(rect, blocks_txt)
            vlm = self.captioner(img) if self.captioner else ""
            content = "\n".join(x for x in [f"Caption: {caption}" if caption else "", f"Image text: {ocr}" if ocr else "",
                                            f"Description: {vlm}" if vlm else ""] if x)
            if not content:
                continue
            out.append(Element(doc_id, rel, pno, "image", content, section, tuple(rect),
                               {"extractor": "embedded_image+ocr", "img_w": img.width, "img_h": img.height,
                                "ocr_chars": len(ocr), "caption": caption, "phash": h}))
        return out

    def _yolo_regions(self, page, pno, doc_id, rel, section, Image) -> list[Element]:
        dpi = self.cfg["render_dpi"]
        pix = page.get_pixmap(dpi=dpi)
        img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
        out = []
        for label, (x0, y0, x1, y1) in self.layout(img):
            if label.lower() not in {"figure", "picture", "chart"}:
                continue
            crop = img.crop((x0, y0, x1, y1))
            if min(crop.size) < self.cfg["min_image_px"]:
                continue
            ocr = self.ocr(crop)
            if ocr:
                s = 72 / dpi
                out.append(Element(doc_id, rel, pno, "image", f"Image text: {ocr}", section,
                                   (x0 * s, y0 * s, x1 * s, y1 * s),
                                   {"extractor": "yolo_crop+ocr", "img_w": crop.width, "img_h": crop.height,
                                    "ocr_chars": len(ocr), "label": label}))
        return out


# ----------------------------------------------------------------------------- PPTX
class PPTXParser:
    def __init__(self, cfg, ocr: OCR, captioner=None):
        self.cfg, self.ocr, self.captioner = cfg, ocr, captioner
        self.seen_hashes: Counter = Counter()

    def parse(self, path: Path, doc_id: str, rel: str) -> list[Element]:
        from pptx import Presentation
        from pptx.enum.shapes import MSO_SHAPE_TYPE
        from PIL import Image
        prs = Presentation(str(path))
        self.seen_hashes = Counter()
        els: list[Element] = []
        for sno, slide in enumerate(prs.slides, start=1):
            title = slide.shapes.title.text.strip() if slide.shapes.title is not None and slide.shapes.title.has_text_frame else ""
            texts: list[str] = []

            def walk(shapes):
                for sh in shapes:
                    if sh.shape_type == MSO_SHAPE_TYPE.GROUP:
                        walk(sh.shapes); continue
                    if getattr(sh, "has_table", False) and sh.has_table:
                        rows = [[c.text for c in r.cells] for r in sh.table.rows]
                        md = table_to_markdown(rows)
                        if md:
                            els.append(Element(doc_id, rel, sno, "table", md, title, None,
                                               {"extractor": "pptx.table", "rows": len(rows) - 1}))
                    elif getattr(sh, "has_chart", False) and sh.has_chart:
                        md, ctitle = self._chart_table(sh.chart)
                        if md:
                            els.append(Element(doc_id, rel, sno, "image",
                                               f"Chart: {ctitle or title}\nChart data:\n{md}", title, None,
                                               {"extractor": "pptx.chart_xml", "chart_type": str(sh.chart.chart_type)}))
                    elif sh.shape_type == MSO_SHAPE_TYPE.PICTURE:
                        try:
                            img = Image.open(io.BytesIO(sh.image.blob)).convert("RGB")
                        except Exception:  # noqa: BLE001
                            continue
                        if min(img.size) < self.cfg["min_image_px"]:
                            continue
                        h = phash(img); self.seen_hashes[h] += 1
                        if self.cfg["dedupe_images"] and self.seen_hashes[h] > 2:
                            continue
                        ocr = self.ocr(img)
                        vlm = self.captioner(img) if self.captioner else ""
                        alt = (sh._element.xpath("./p:nvPicPr/p:cNvPr/@descr") or [""])[0]
                        content = "\n".join(x for x in [f"Slide: {title}" if title else "", f"Alt text: {alt}" if alt else "",
                                                        f"Image text: {ocr}" if ocr else "", f"Description: {vlm}" if vlm else ""] if x)
                        if ocr or alt or vlm:
                            els.append(Element(doc_id, rel, sno, "image", content, title, None,
                                               {"extractor": "pptx.picture+ocr", "img_w": img.width, "img_h": img.height,
                                                "ocr_chars": len(ocr), "phash": h}))
                    elif getattr(sh, "has_text_frame", False) and sh.has_text_frame:
                        t = "\n".join(p.text.strip() for p in sh.text_frame.paragraphs if p.text.strip())
                        if t and t != title:
                            texts.append(t)

            walk(slide.shapes)
            notes = ""
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
                notes = slide.notes_slide.notes_text_frame.text.strip()
            body = "\n".join(([f"{title}"] if title else []) + texts + ([f"Speaker notes: {notes}"] if notes else []))
            if body.strip():
                els.insert(len(els), Element(doc_id, rel, sno, "text", body, title, None, {"extractor": "pptx.text"}))
        return els

    @staticmethod
    def _chart_table(chart) -> tuple[str, str]:
        try:
            plot = chart.plots[0]
            cats = [str(c) for c in plot.categories]
            series = [(s.name, list(s.values)) for p in chart.plots for s in p.series]
            rows = [["Category"] + [n for n, _ in series]]
            for i, c in enumerate(cats):
                rows.append([c] + [("" if i >= len(v) or v[i] is None else f"{v[i]:g}") for _, v in series])
            title = chart.chart_title.text_frame.text if chart.has_title else ""
            return table_to_markdown(rows), title
        except Exception:  # noqa: BLE001
            return "", ""


# ----------------------------------------------------------------------------- orchestration
def doc_id_for(rel: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9]+", "_", Path(rel).stem).strip("_")[:48]
    return f"{stem}_{hashlib.md5(rel.encode()).hexdigest()[:6]}"


def build_parsers(pcfg, llm_captioner=None):
    ocr = OCR(pcfg["ocr_engine"], pcfg["ocr_lang"], pcfg.get("ocr_passes", 2))
    layout = None
    if pcfg.get("layout_detection") == "yolo":
        try:
            layout = LayoutDetector(pcfg["yolo_weights"])
        except Exception as e:  # noqa: BLE001
            log.warning("YOLO layout detection unavailable (%s); continuing without it", e)
    cap = llm_captioner if pcfg.get("image_captioning") == "vlm" else None
    return PDFParser(pcfg, ocr, layout, cap), PPTXParser(pcfg, ocr, cap)


def parse_file(path: Path, rel: str, pdf_parser: PDFParser, pptx_parser: PPTXParser, tmp_dir: Path) -> list[Element]:
    ext = path.suffix.lower()
    if ext in {".ppt", ".doc"}:
        conv = convert_legacy(path, tmp_dir)
        if conv is None:
            log.warning("cannot convert %s (install LibreOffice)", rel); return []
        path, ext = conv, conv.suffix.lower()
    did = doc_id_for(rel)
    if ext == ".pdf":
        return pdf_parser.parse(path, did, rel)
    if ext == ".pptx":
        return pptx_parser.parse(path, did, rel)
    return []
