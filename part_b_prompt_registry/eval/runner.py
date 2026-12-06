"""Render -> call model -> parse -> validate, with first-pass and repair outcomes recorded separately.

Outcome ladder (reported separately, never merged):
  first_pass   : variant post-processing only (e.g. strip <think> for R1 variant), then json.loads + Pydantic
  json_repair  : deterministic repair - extract fenced / outermost {...}, drop trailing commas, strip stray tags
  reprompt     : one retry that shows the model its validation error
  failed       : still invalid
"""
from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, ValidationError

THINK_RE = re.compile(r"<think>.*?</think>", re.S)
FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


def strip_think(text: str) -> str:
    text = THINK_RE.sub("", text)
    if "</think>" in text:  # opening tag dropped by chat template
        text = text.split("</think>", 1)[1]
    return text.strip()


def json_repair(text: str) -> str:
    text = strip_think(text)
    m = FENCE_RE.search(text)
    if m:
        text = m.group(1)
    s, e = text.find("{"), text.rfind("}")
    if s != -1 and e > s:
        text = text[s:e + 1]
    text = re.sub(r",\s*([}\]])", r"\1", text)
    return text.strip()


def _validate(model: type[BaseModel], text: str) -> tuple[BaseModel | None, str | None]:
    try:
        return model.model_validate(json.loads(text)), None
    except json.JSONDecodeError as e:
        return None, f"JSONDecodeError: {e}"
    except ValidationError as e:
        return None, "ValidationError: " + "; ".join(
            f"{'.'.join(map(str, er['loc']))}: {er['msg']}" for er in e.errors()[:6])


def run_stage(reg, client, model_alias: str, prompt_id: str, version: str, stage_input: dict,
              allow_repair: bool = True) -> dict[str, Any]:
    msgs, rp = reg.render(prompt_id, stage_input, version=version, model=model_alias)
    schema = rp.output_model.model_json_schema()
    r = client.chat(msgs, rp.params, schema)
    raw = r.text
    lat, tin, tout = r.latency_s, r.input_tokens, r.output_tokens
    leak = "<think>" in raw or "</think>" in raw
    text = strip_think(raw) if rp.params.get("strip_think_tags") else raw.strip()
    parsed, err = _validate(rp.output_model, text)
    first_pass_err = err
    method = "first_pass" if parsed else None
    if parsed is None and allow_repair:
        parsed, err = _validate(rp.output_model, json_repair(raw))
        if parsed:
            method = "json_repair"
        else:
            retry = msgs + [{"role": "assistant", "content": raw[:4000]},
                            {"role": "user", "content": f"Your output was invalid: {err}\n"
                             "Return ONLY the corrected JSON object, no prose."}]
            r2 = client.chat(retry, rp.params, schema)
            lat += r2.latency_s; tin += r2.input_tokens; tout += r2.output_tokens
            parsed, err = _validate(rp.output_model, json_repair(r2.text))
            method = "reprompt" if parsed else "failed"
            raw = raw + "\n----RETRY----\n" + r2.text
    elif parsed is None:
        method = "failed"
    refusal = parsed is None and bool(re.search(r"\b(I can(no|')t|I'm sorry|I am unable)\b", raw))
    return {"prompt_id": prompt_id, "version": version, "model": model_alias,
            "first_pass_valid": method == "first_pass", "valid_after_repair": parsed is not None,
            "repair_method": method, "first_pass_error": first_pass_err, "final_error": err if parsed is None else None,
            "parsed": parsed.model_dump(mode="json") if parsed else None,
            "raw": raw[:6000], "reasoning_chars": len(r.reasoning or ""), "think_leak": leak and not rp.params.get("strip_think_tags"),
            "refusal": refusal, "latency_s": round(lat, 3), "input_tokens": tin, "output_tokens": tout}
