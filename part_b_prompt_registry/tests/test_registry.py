"""Sanity tests: registry metadata, rendering, few-shot outputs valid against schemas, golden set validity.
Run: python -m pytest -q   (or python tests/test_registry.py)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from registry import PromptRegistry  # noqa: E402
from schemas.classifier import ClassifierInput  # noqa: E402
from schemas.extractor import ExtractorInput, IncidentRecord  # noqa: E402


def test_registry_loads_and_has_versions():
    reg = PromptRegistry()
    ids = dict(reg.list())
    assert len(ids) >= 4
    assert any(len(v) >= 2 for v in ids.values()), "need one prompt with >=2 versions"


def test_few_shot_outputs_validate():
    reg = PromptRegistry()
    for pid, versions in reg.list():
        for v in versions:
            rp = reg.get(pid, v)
            for ex in rp.entry["partials"].get("few_shots", []):
                rp.output_model.model_validate_json(ex["output"])


def test_render_all_variants():
    reg = PromptRegistry()
    inp = ExtractorInput(ticket_text="INC0000001 core banking down for all branches since 10:00, P1 raised")
    for model in reg.get("incident_extractor").entry["model_variants"]:
        msgs, rp = reg.render("incident_extractor", inp, model=model)
        assert msgs[-1]["role"] == "user"
        if rp.params.get("system_prompt_mode") == "merge_into_user":
            assert len(msgs) == 1


def test_golden_set_valid():
    from eval.golden import load_golden
    cases = load_golden(ROOT / "data" / "golden_set.jsonl")
    assert len(cases) >= 20
    assert sum(1 for c in cases if c["edge_case"]) >= 4


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("PASS", name)
