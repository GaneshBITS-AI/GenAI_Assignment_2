"""Rule-based ontology tagger (ingestion) and query router (query time). Zero LLM tokens."""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml


def _kw_score(text: str, kws: list[str]) -> int:
    t = text.lower()
    return sum(len(re.findall(r"(?<![a-z])" + re.escape(k.lower()) + r"(?![a-z])", t)) for k in kws)


def norm_fy(y: str) -> str:
    """'2023-24' / 'FY24' / 'FY2024' / '2024' -> 'FY24' (Indian fiscal year label of the END year)."""
    y = y.strip()
    m = re.match(r"(20\d{2})\s?[-/–]\s?(\d{2,4})", y)
    if m:
        return f"FY{m.group(2)[-2:]}"
    m = re.match(r"(?i)FY\s?(\d{2,4})", y)
    if m:
        return f"FY{m.group(1)[-2:]}"
    m = re.match(r"(20\d{2})", y)
    return f"FY{m.group(1)[-2:]}" if m else ""


@dataclass
class Route:
    topics: list[str] = field(default_factory=list)
    doc_types: list[str] = field(default_factory=list)
    modality_intent: str | None = None          # table | image | None
    institutions: list[str] = field(default_factory=list)
    fiscal_years: list[str] = field(default_factory=list)

    def hard_filters(self) -> dict:
        f = {}
        if self.institutions:
            f["institution"] = set(self.institutions)
        if self.fiscal_years:
            # a report for FY(n+1) carries FY(n) comparatives, so FY(n) questions may be answered from either
            nxt = {f"FY{(int(y[2:]) + 1) % 100:02d}" for y in self.fiscal_years if y[2:].isdigit()}
            f["fiscal_year"] = set(self.fiscal_years) | nxt
        return f

    def as_dict(self):
        return {"topics": self.topics, "doc_types": self.doc_types, "modality_intent": self.modality_intent,
                "institutions": self.institutions, "fiscal_years": self.fiscal_years}


class Ontology:
    def __init__(self, path: str | Path, manifest: str | Path | None = None):
        self.spec = yaml.safe_load(Path(path).read_text())
        d = self.spec["dimensions"]
        self.doc_types = d["doc_type"]["values"]
        self.topics = d["topic"]["values"]
        self.intent = self.spec["query_intent"]
        self.manifest: dict[str, dict] = {}
        self.inst_alias: dict[str, str] = {}
        if manifest and Path(manifest).exists():
            with open(manifest, newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    self.manifest[row["file"].strip()] = row
                    inst = (row.get("institution") or "").strip()
                    if inst:
                        for a in [inst] + [x.strip() for x in (row.get("aliases") or "").split(";") if x.strip()]:
                            self.inst_alias[a.lower()] = inst

    # ---------------------------------------------------------------- ingestion
    def doc_meta(self, rel: str, first_text: str) -> dict:
        m = self.manifest.get(rel) or self.manifest.get(Path(rel).name) or {}
        probe = f"{Path(rel).stem.replace('_', ' ')} {first_text[:4000]}"
        doc_type = m.get("doc_type") or max(self.doc_types, key=lambda k: _kw_score(probe, self.doc_types[k]))
        if not m.get("doc_type") and _kw_score(probe, self.doc_types[doc_type]) == 0:
            doc_type = "research_report"
        fy = norm_fy(m.get("fiscal_year", "")) or self._first_fy(probe)
        inst = m.get("institution") or self._find_inst(probe) or "unknown"
        return {"doc_type": doc_type, "fiscal_year": fy, "institution": inst,
                "sensitivity": m.get("sensitivity", "public"), "source_url": m.get("source_url", "")}

    def chunk_topics(self, text: str) -> list[str]:
        scores = {k: _kw_score(text, v) for k, v in self.topics.items()}
        ranked = [k for k, s in sorted(scores.items(), key=lambda kv: -kv[1]) if s > 0]
        return ranked[:3]

    def _first_fy(self, text: str) -> str:
        for pat in self.spec["fiscal_year_patterns"]:
            m = re.search(pat, text)
            if m:
                return norm_fy(m.group(0))
        return ""

    def _find_inst(self, text: str) -> str:
        t = text.lower()
        for alias, inst in sorted(self.inst_alias.items(), key=lambda kv: -len(kv[0])):
            if re.search(r"(?<![a-z])" + re.escape(alias) + r"(?![a-z])", t):
                return inst
        return ""

    # ---------------------------------------------------------------- query time
    def route(self, query: str) -> Route:
        q = query.lower()
        topics = self.chunk_topics(query)
        dts = [k for k, v in self.doc_types.items() if _kw_score(query, v) > 0]
        ti, ii = _kw_score(query, self.intent["table"]), _kw_score(query, self.intent["image"])
        intent = "image" if ii > 0 and ii >= ti else ("table" if ti > 0 else None)
        insts = sorted({inst for alias, inst in self.inst_alias.items()
                        if re.search(r"(?<![a-z])" + re.escape(alias) + r"(?![a-z])", q)})
        fys = sorted({norm_fy(m.group(0)) for pat in self.spec["fiscal_year_patterns"][:2]
                      for m in re.finditer(pat, query)} - {""})
        return Route(topics, dts, intent, insts, fys)
