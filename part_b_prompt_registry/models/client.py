"""Thin OpenAI-compatible chat client with per-model variant handling (Ollama / vLLM / hosted)."""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

CONFIG = Path(__file__).parent / "config.yaml"


@dataclass
class ChatResult:
    text: str
    reasoning: str
    input_tokens: int
    output_tokens: int
    latency_s: float


def load_model_cfg(name: str) -> dict[str, Any]:
    cfg = yaml.safe_load(CONFIG.read_text())
    if name not in cfg["models"]:
        raise KeyError(f"model '{name}' not in models/config.yaml: {sorted(cfg['models'])}")
    return {**cfg["defaults"], **cfg["models"][name], "alias": name}


class DailyLimitReached(RuntimeError):
    """Hosted endpoint's daily quota (requests/tokens per day) is used up - stop and resume later."""


_WAIT_RE = re.compile(r"try again in\s*(?:(\d+)h)?\s*(?:(\d+)m)?\s*(?:([\d.]+)s)?", re.I)


def _rate_limit_wait(err) -> tuple[float, bool]:
    """(seconds to wait, is_daily_limit) from a 429. Groq says e.g. 'tokens per minute (TPM) ... try again in 7.5s'."""
    msg = str(getattr(err, "message", "") or err)
    daily = bool(re.search(r"per day|\(TPD\)|\(RPD\)", msg, re.I))
    wait = None
    m = _WAIT_RE.search(msg)
    if m and any(m.groups()):
        h, mi, se = m.groups()
        wait = int(h or 0) * 3600 + int(mi or 0) * 60 + float(se or 0)
    if wait is None:
        try:
            wait = float(err.response.headers.get("retry-after"))
        except Exception:
            wait = 20.0
    return wait + 1.0, daily


class OpenAICompatClient:
    def __init__(self, cfg: dict[str, Any]):
        from openai import OpenAI
        self.cfg = cfg
        key = str(cfg["api_key"])
        if key.startswith("env:"):   # e.g. "env:GROQ_API_KEY" - keeps secrets out of the repo
            key = os.environ.get(key[4:], "")
            if not key:
                raise SystemExit(f"Set the {cfg['api_key'][4:]} environment variable for model '{cfg['alias']}'")
        # max_retries: hosted endpoints rate-limit (HTTP 429); the client backs off and retries automatically
        # Connection errors / 5xx are retried by the SDK; HTTP 429 is handled in chat() using the wait time the
        # provider states, because the SDK's short back-off gives up long before a per-minute token window resets.
        self.client = OpenAI(base_url=cfg["base_url"], api_key=key, timeout=cfg["timeout_s"], max_retries=2)
        self.max_429_waits = int(cfg.get("max_retries", 8)) * 5
        self.max_wait_s = float(cfg.get("max_rate_limit_wait_s", 600))   # longer => treat as daily quota
        self._pause_until = 0.0      # shared by all worker threads, so they back off together
        self._lock = threading.Lock()

    def chat(self, messages, params: dict[str, Any], json_schema: dict | None = None) -> ChatResult:
        kw: dict[str, Any] = dict(model=self.cfg["model_name"], messages=messages,
                                  temperature=params.get("temperature", 0.0),
                                  max_tokens=params.get("max_tokens", 1024),
                                  top_p=params.get("top_p", 1.0), seed=params.get("seed", 42))
        extra: dict[str, Any] = {}
        rf = params.get("response_format", "none")
        if rf == "json_object":
            kw["response_format"] = {"type": "json_object"}
        elif rf == "json_schema" and json_schema:
            kw["response_format"] = {"type": "json_schema",
                                     "json_schema": {"name": "output", "schema": json_schema, "strict": True}}
        if params.get("reasoning_effort"):
            extra["reasoning_effort"] = params["reasoning_effort"]
        if extra:
            kw["extra_body"] = extra
        from openai import RateLimitError
        for attempt in range(self.max_429_waits + 1):
            pause = self._pause_until - time.time()
            if pause > 0:
                time.sleep(pause)
            t0 = time.perf_counter()   # latency excludes rate-limit waiting
            try:
                r = self.client.chat.completions.create(**kw)
                break
            except RateLimitError as e:
                wait, daily = _rate_limit_wait(e)
                if daily or wait > self.max_wait_s:
                    raise DailyLimitReached(f"{self.cfg['alias']}: daily quota reached ({str(e)[:240]})") from None
                if attempt == self.max_429_waits:
                    raise
                with self._lock:
                    self._pause_until = max(self._pause_until, time.time() + wait)
                print(f"    rate limited by {self.cfg.get('provider', 'endpoint')} - waiting {wait:.0f}s", flush=True)
        dt = time.perf_counter() - t0
        msg = r.choices[0].message
        reasoning = getattr(msg, "reasoning", None) or getattr(msg, "reasoning_content", None) or ""
        u = r.usage
        return ChatResult(msg.content or "", reasoning, getattr(u, "prompt_tokens", 0) or 0,
                          getattr(u, "completion_tokens", 0) or 0, dt)


class MockOracleClient:
    """Harness self-test: returns the golden expected output, with deterministic injected faults
    (markdown fences, think tags, trailing commas, invalid enum) so every repair path is exercised."""

    def __init__(self, cfg, seed: int = 42):
        self.cfg, self.rng, self.expected = cfg, random.Random(seed), {}

    def prime(self, expected: dict) -> None:
        """Evaluator tells the oracle which golden answer to replay for the next call."""
        self.expected = expected

    def chat(self, messages, params, json_schema=None) -> ChatResult:
        if "invalid" in messages[-1]["content"] and messages[-1]["role"] == "user" and len(messages) > 2 \
                and messages[-2]["role"] == "assistant":
            return ChatResult(json.dumps(self.expected), "", 100, 100, 0.05)  # reprompt path
        text = json.dumps(self.expected)
        roll = self.rng.random()
        if roll < 0.10:
            text = "```json\n" + text + "\n```"
        elif roll < 0.15:
            text = "<think>checking rules...</think>" + text
        elif roll < 0.20:
            text = text[:-1] + ",}"
        elif roll < 0.23 and '"computed_priority": "P' in text:
            text = text.replace('"computed_priority": "P', '"computed_priority": "Q', 1)
        n_in = sum(len(m["content"]) for m in messages) // 4
        return ChatResult(text, "", n_in, len(text) // 4, 0.05 + self.rng.random() * 0.05)


def case_fingerprint(stage_input: dict) -> str:
    return hashlib.sha1(json.dumps(stage_input, sort_keys=True).encode()).hexdigest()[:12]
