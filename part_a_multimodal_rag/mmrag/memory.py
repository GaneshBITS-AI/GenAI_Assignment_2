"""Short-term conversational memory + long-term semantic answer cache.

ConversationMemory  - last N turns per session. Follow-up queries ("what about FY23?", "and its NPA?")
                      are detected and rewritten. Default rewrite is heuristic and costs 0 tokens:
                      it carries the previous route's hard filters/topics and appends the previous
                      question's subject. Optional LLM rewrite for hard cases.
SemanticCache       - normalised-exact and cosine>=threshold hits (same route filters) return the stored
                      answer: saves all LLM tokens for repeated questions and guarantees identical answers.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .ontology import Route

FOLLOWUP_RE = re.compile(r"^(and|also|what about|how about|same for|then|so|but)\b|\b(it|its|they|their|them|this|that|these|those|same|above|previous)\b", re.I)
STOP = set("what is the was were are of in for to a an and on by how much many did does do its it their with as at from".split())


@dataclass
class Turn:
    query: str
    rewritten: str
    answer: str
    route: dict
    sources: list[str] = field(default_factory=list)


class ConversationMemory:
    def __init__(self, max_turns: int = 3):
        self.sessions: dict[str, deque] = defaultdict(lambda: deque(maxlen=max_turns))

    def history(self, sid: str) -> list[Turn]:
        return list(self.sessions[sid])

    def add(self, sid: str, turn: Turn):
        self.sessions[sid].append(turn)

    def clear(self, sid: str):
        self.sessions.pop(sid, None)

    @staticmethod
    def is_followup(q: str) -> bool:
        return bool(FOLLOWUP_RE.search(q)) or len(q.split()) <= 4

    def rewrite(self, sid: str, q: str, route: Route, llm=None) -> tuple[str, Route, bool]:
        hist = self.history(sid)
        if not hist or not self.is_followup(q):
            return q, route, False
        last = hist[-1]
        if llm is not None:
            msgs = [{"role": "system", "content": "Rewrite the follow-up question into a standalone question. "
                     "Output only the rewritten question."},
                    {"role": "user", "content": f"Previous question: {last.rewritten}\nFollow-up: {q}"}]
            new_q = llm.chat(msgs, task="rewrite", max_tokens=60).text.strip().strip('"')
            return new_q or q, route, True
        prev = last.route
        new_fy, new_inst = list(route.fiscal_years), list(route.institutions)
        for key in ("institutions", "fiscal_years", "topics"):
            if not getattr(route, key):
                setattr(route, key, list(prev.get(key, [])))
        if not route.modality_intent:
            route.modality_intent = prev.get("modality_intent")
        prev_q = re.sub(r"\?$", "", last.rewritten.strip())
        cleaned = re.sub(r"^(and|also|what about|how about|same for|then|so|but)\s+", "", q.strip(), flags=re.I).rstrip("?")
        slot_only = len(re.sub(r"(?i)\b(FY\s?\d{2,4}|20\d{2}(-\d{2})?|the|for|in|year|bank|of)\b", "", cleaned).split()) <= 1
        if slot_only and (new_fy or new_inst):
            out = prev_q
            if new_fy:
                out = re.sub(r"(?i)\bFY\s?\d{2,4}\b|\b20\d{2}\s?[-/]\s?\d{2,4}\b", new_fy[0], out)
                if new_fy[0] not in out:
                    out += f" in {new_fy[0]}"
            for old_i in prev.get("institutions", []):
                if new_inst:
                    out = out.replace(old_i, new_inst[0])
            return out + "?", route, True
        inst = (prev.get("institutions") or [""])[0]
        subject = inst or " ".join(w for w in re.findall(r"[A-Za-z0-9%\-]+", prev_q) if w.lower() not in STOP)[:60]
        out = re.sub(r"(?i)\b(its|their)\b", f"{subject}'s", cleaned)
        out = re.sub(r"(?i)\b(it|they|this|that|these|those)\b", subject, out)
        if subject.lower() not in out.lower():
            out = f"{out} for {subject}"
        if not new_fy and prev.get("fiscal_years"):
            out += f" in {prev['fiscal_years'][0]}"
        return out + "?", route, True


class SemanticCache:
    def __init__(self, path: Path, threshold: float = 0.97, enabled: bool = True):
        self.path, self.th, self.enabled = Path(path), threshold, enabled
        self.items: list[dict] = json.loads(self.path.read_text()) if self.path.exists() else []
        self._vecs = np.array([it["vec"] for it in self.items], dtype="float32") if self.items else None

    @staticmethod
    def norm(q: str) -> str:
        return re.sub(r"\s+", " ", re.sub(r"[^\w%\s]", " ", q.lower())).strip()

    def _key(self, q: str, route: Route) -> str:
        f = json.dumps({k: sorted(v) for k, v in route.hard_filters().items()}, sort_keys=True)
        return hashlib.sha1((self.norm(q) + f).encode()).hexdigest()

    def get(self, q: str, qvec: np.ndarray, route: Route) -> dict | None:
        if not self.enabled or not self.items:
            return None
        key = self._key(q, route)
        for it in self.items:
            if it["key"] == key:
                return {**it["value"], "cache": "exact"}
        sims = self._vecs @ qvec.reshape(-1)
        j = int(np.argmax(sims))
        f = json.dumps({k: sorted(v) for k, v in route.hard_filters().items()}, sort_keys=True)
        if sims[j] >= self.th and self.items[j]["filters"] == f:
            return {**self.items[j]["value"], "cache": f"semantic({sims[j]:.3f})"}
        return None

    def put(self, q: str, qvec: np.ndarray, route: Route, value: dict):
        if not self.enabled:
            return
        f = json.dumps({k: sorted(v) for k, v in route.hard_filters().items()}, sort_keys=True)
        self.items.append({"key": self._key(q, route), "filters": f, "vec": qvec.reshape(-1).tolist(), "value": value})
        self._vecs = np.array([it["vec"] for it in self.items], dtype="float32")

    def save(self):
        if self.enabled:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.items))
