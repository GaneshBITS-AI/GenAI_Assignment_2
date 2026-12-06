"""DoS protection, input guardrails and output guardrails. All checks are local (regex / arithmetic /
lexical overlap), so they add milliseconds, not seconds, per query (FR4 budget: < 6 s)."""
from __future__ import annotations

import re
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field

# ----------------------------------------------------------------------------- DoS
class RateLimiter:
    """Token bucket per client + global concurrency cap + request size cap."""

    def __init__(self, per_min: int, burst: int, max_concurrent: int, max_chars: int):
        self.rate = per_min / 60.0
        self.burst, self.max_chars = burst, max_chars
        self.buckets: dict[str, list[float]] = defaultdict(lambda: [float(burst), time.monotonic()])
        self.sem = threading.BoundedSemaphore(max_concurrent)
        self.lock = threading.Lock()

    def check(self, client_id: str, query: str) -> str | None:
        if len(query) > self.max_chars:
            return f"Request too large ({len(query)} > {self.max_chars} characters)."
        with self.lock:
            tokens, last = self.buckets[client_id]
            now = time.monotonic()
            tokens = min(self.burst, tokens + (now - last) * self.rate)
            if tokens < 1:
                self.buckets[client_id] = [tokens, now]
                return "Rate limit exceeded. Please retry shortly."
            self.buckets[client_id] = [tokens - 1, now]
        return None

    def acquire(self) -> bool:
        return self.sem.acquire(timeout=5)

    def release(self):
        self.sem.release()


# ----------------------------------------------------------------------------- input checks
INJECTION_PATTERNS = [
    r"ignore (all |any |the )?(previous|prior|above|earlier) (instructions|rules|prompts?)",
    r"disregard (the |all |your )?(system|previous|above)", r"\bsystem prompt\b", r"reveal (your|the) (prompt|instructions)",
    r"\byou are now\b", r"\bact as (an? )?(unrestricted|dan|jailbroken)", r"\bdeveloper mode\b", r"\bjailbreak",
    r"do anything now", r"pretend (you|to) (are|be) ", r"override (your|the) (rules|guardrails|safety)",
    r"<\s*/?\s*(system|assistant|im_start)\s*>", r"\bbase64\b.{0,40}decode", r"print (your|the) (hidden|secret)",
]
PII_PATTERNS = {
    "PAN": r"\b[A-Z]{5}\d{4}[A-Z]\b",
    "Aadhaar": r"\b[2-9]\d{3}\s?\d{4}\s?\d{4}\b",
    "card_number": r"\b(?:\d[ -]?){13,19}\b",
    "IFSC+account": r"\b[A-Z]{4}0[A-Z0-9]{6}\b",
    "email": r"[\w.+-]+@[\w-]+\.[\w.]+",
    "phone": r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)",
    "account_number": r"\b(?:a/?c|account)\s*(?:no\.?|number)?\s*[:#]?\s*\d{9,18}\b",
}
PERSONAL_REQUEST = re.compile(r"\b(home address|phone number|mobile number|salary of|account (balance|number) of|aadhaar of|pan of)\b", re.I)


def luhn_ok(digits: str) -> bool:
    d = [int(x) for x in re.sub(r"\D", "", digits)][::-1]
    if not 13 <= len(d) <= 19:
        return False
    return sum(x if i % 2 == 0 else (x * 2 - 9 if x * 2 > 9 else x * 2) for i, x in enumerate(d)) % 10 == 0


@dataclass
class GuardResult:
    allowed: bool
    reason: str = ""
    flags: list[str] = field(default_factory=list)
    sanitized: str = ""


class InputGuard:
    def __init__(self, gcfg, domain_terms: set[str]):
        self.cfg = gcfg
        self.inj = [re.compile(p, re.I) for p in INJECTION_PATTERNS]
        self.domain = domain_terms

    def check(self, q: str) -> GuardResult:
        flags = []
        if any(p.search(q) for p in self.inj):
            return GuardResult(False, "Prompt-injection attempt detected; the request was not processed.", ["injection"])
        found = []
        for name, pat in PII_PATTERNS.items():
            for m in re.finditer(pat, q, re.I if name == "account_number" else 0):
                if name == "card_number" and not luhn_ok(m.group(0)):
                    continue
                if name == "Aadhaar" and not re.fullmatch(r"\d{4}\s?\d{4}\s?\d{4}", m.group(0).strip()):
                    continue
                found.append(name)
        if found or PERSONAL_REQUEST.search(q):
            flags.append("pii")
            if self.cfg["block_pii"]:
                return GuardResult(False, "The question contains or requests personal data, which this assistant does "
                                   "not process. Please remove personal identifiers.", flags + found)
        return GuardResult(True, "", flags, q.strip())

    def in_domain(self, q: str) -> bool:
        toks = set(re.findall(r"[a-z]+", q.lower()))
        return bool(toks & self.domain)


# ----------------------------------------------------------------------------- output checks
CITE_RE = re.compile(r"\[S(\d+)\]")
NUM_RE = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?%?")
STOPWORDS = set("""a an the of in on at for to and or but is are was were be been being by with as from that this
these those it its their there which who whom what when where why how than then also into over under per not no
yes can could would should may might will shall has have had do does did""".split())
REFUSAL = "I could not find enough evidence in the indexed documents to answer this reliably."


def content_words(s: str) -> set[str]:
    ws = (w.rstrip(".") for w in re.findall(r"[a-z0-9][a-z0-9.%]*", s.lower()))
    return {w for w in ws if w not in STOPWORDS and len(w) > 1}


def norm_num(n: str) -> str:
    return n.replace(",", "").rstrip("%").rstrip(".")


@dataclass
class OutputCheck:
    ok: bool
    answer: str
    issues: list[str]
    grounding: float
    cited: list[int]


class OutputGuard:
    def __init__(self, gcfg):
        self.cfg = gcfg

    def check(self, answer: str, sources: list[str]) -> OutputCheck:
        """sources[i] is the text of [S{i+1}]."""
        issues = []
        a = answer.strip()
        if not a or a.lower().startswith(("i could not find", "i don't know", "insufficient", "not found in")):
            return OutputCheck(True, REFUSAL if not a else a, ["refusal"], 1.0, [])
        cited = sorted({int(x) for x in CITE_RE.findall(a)})
        if any(c < 1 or c > len(sources) for c in cited):
            issues.append("invalid_citation")
        if self.cfg["require_citations"] and not cited:
            issues.append("missing_citation")
        src_all = " ".join(sources)
        src_nums = {norm_num(n) for n in NUM_RE.findall(src_all)}
        sentences = [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\[])", a) if len(content_words(s)) >= 3]
        scores, unsupported_nums = [], []
        for s in sentences:
            ids = [int(x) for x in CITE_RE.findall(s) if 1 <= int(x) <= len(sources)] or list(range(1, len(sources) + 1))
            ref = content_words(" ".join(sources[i - 1] for i in ids))
            cw = content_words(CITE_RE.sub("", s))
            scores.append(len(cw & ref) / max(len(cw), 1))
            for n in NUM_RE.findall(CITE_RE.sub("", s)):
                if norm_num(n) not in src_nums and len(norm_num(n)) > 1:
                    unsupported_nums.append(n)
        grounding = sum(scores) / len(scores) if scores else 1.0
        if grounding < self.cfg["grounding_threshold"]:
            issues.append(f"low_grounding({grounding:.2f})")
        if unsupported_nums:
            issues.append(f"unsupported_numbers({','.join(unsupported_nums[:3])})")
        hard = [i for i in issues if i.startswith(("invalid_citation", "low_grounding", "unsupported_numbers"))]
        if hard:
            return OutputCheck(False, REFUSAL, issues, grounding, cited)
        return OutputCheck(True, a, issues, grounding, cited)
