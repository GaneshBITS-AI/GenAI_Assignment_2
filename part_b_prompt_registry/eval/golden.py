"""Load and re-validate the golden set (every expected output must pass its output schema)."""
from __future__ import annotations

import json
from pathlib import Path

from registry import PromptRegistry


def load_golden(path: str | Path, validate: bool = True) -> list[dict]:
    cases = [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]
    if validate:
        reg = PromptRegistry()
        for c in cases:
            for stage, d in c["stages"].items():
                rp = reg.get(stage)
                rp.input_model.model_validate(d["input"])
                rp.output_model.model_validate(d["expected"])
    return cases
