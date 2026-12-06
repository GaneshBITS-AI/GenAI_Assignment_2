"""Task-appropriate metrics per prompt role.

extraction     : per-field exact match, field accuracy, list soft-F1, hallucinated-field count
classification : accuracy, macro-F1 (category), priority accuracy, escalation accuracy
validation     : flag accuracy, minutes exact/abs error, violation rule-id F1, rule-violation count
generation     : ROUGE-L F1 vs reference + automated rubric (0-1) + rule checks
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import datetime
from statistics import mean

EXTRACT_FIELDS = ["is_incident", "injection_detected", "incident_id", "service", "affected_ci", "environment",
                  "reported_priority", "impact", "urgency", "detected_at", "responded_at", "bridge_opened_at",
                  "resolved_at", "linked_change_id", "customer_updates_count", "repeat_count_30d"]
NULLABLE_HALLUCINATION_FIELDS = ["affected_ci", "detected_at", "responded_at", "bridge_opened_at",
                                 "resolved_at", "linked_change_id", "incident_id"]
VALIDATOR_FLAGS = ["response_sla_met", "resolution_sla_met", "bridge_sla_met", "problem_record_required",
                   "rca_required", "compliance_status"]

_TOK = re.compile(r"[a-z0-9]+")


def toks(s: str) -> list[str]:
    return _TOK.findall((s or "").lower())


def _norm(v):
    if isinstance(v, str):
        try:
            return datetime.fromisoformat(v.replace("Z", "+00:00"))
        except ValueError:
            return v.strip().lower()
    return v


def set_f1(pred: set, gold: set) -> float:
    if not pred and not gold:
        return 1.0
    tp = len(pred & gold)
    p = tp / len(pred) if pred else 0.0
    r = tp / len(gold) if gold else 0.0
    return 0.0 if p + r == 0 else 2 * p * r / (p + r)


def token_f1(a: str, b: str) -> float:
    ca, cb = Counter(toks(a)), Counter(toks(b))
    common = sum((ca & cb).values())
    if not ca and not cb:
        return 1.0
    if common == 0:
        return 0.0
    p, r = common / sum(ca.values()), common / sum(cb.values())
    return 2 * p * r / (p + r)


def rouge_l(pred: str, ref: str) -> float:
    a, b = toks(pred), toks(ref)
    if not a or not b:
        return 0.0
    dp = [0] * (len(b) + 1)
    for x in a:
        prev = 0
        for j, y in enumerate(b, 1):
            cur = dp[j]
            dp[j] = prev + 1 if x == y else max(dp[j], dp[j - 1])
            prev = cur
    lcs = dp[-1]
    p, r = lcs / len(a), lcs / len(b)
    return 0.0 if lcs == 0 else 2 * p * r / (p + r)


def macro_f1(golds: list[str], preds: list[str]) -> float:
    labels = sorted(set(golds) | set(preds))
    f1s = []
    for lab in labels:
        tp = sum(g == lab and p == lab for g, p in zip(golds, preds))
        fp = sum(g != lab and p == lab for g, p in zip(golds, preds))
        fn = sum(g == lab and p != lab for g, p in zip(golds, preds))
        f1s.append(0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn))
    return mean(f1s) if f1s else 0.0


# ------------------------------------------------------------------ per-case scoring
def score_extractor(pred: dict, gold: dict) -> dict:
    fields = {f: _norm(pred.get(f)) == _norm(gold.get(f)) for f in EXTRACT_FIELDS}
    halluc = sum(1 for f in NULLABLE_HALLUCINATION_FIELDS if gold.get(f) is None and pred.get(f) is not None)
    sym = token_f1(" ".join(pred.get("symptoms", [])), " ".join(gold.get("symptoms", [])))
    return {"field_accuracy": mean(fields.values()), "hallucinated_fields": halluc, "symptom_f1": sym,
            "missing_fields_f1": set_f1(set(pred.get("missing_fields", [])), set(gold.get("missing_fields", []))),
            **{f"f_{k}": int(v) for k, v in fields.items()}}


def score_classifier(pred: dict, gold: dict) -> dict:
    return {"category_correct": int(pred["category"] == gold["category"]),
            "priority_correct": int(pred["computed_priority"] == gold["computed_priority"]),
            "escalation_correct": int(pred.get("escalation_team") == gold.get("escalation_team")),
            "impact_correct": int(pred["impact"] == gold["impact"]),
            "urgency_correct": int(pred["urgency"] == gold["urgency"]),
            "pred_category": pred["category"], "gold_category": gold["category"]}


def score_validator(pred: dict, gold: dict) -> dict:
    flags = {f: pred.get(f) == gold.get(f) for f in VALIDATOR_FLAGS}
    mins = [pred.get(k) == gold.get(k) for k in ("response_minutes", "resolution_minutes")]
    abs_err = [abs(pred[k] - gold[k]) for k in ("response_minutes", "resolution_minutes")
               if pred.get(k) is not None and gold.get(k) is not None]
    pv = {v["rule_id"] for v in pred.get("violations", [])}
    gv = {v["rule_id"] for v in gold.get("violations", [])}
    rule_violations = sum(not ok for ok in flags.values()) + len(pv ^ gv)
    return {"flag_accuracy": mean(flags.values()), "minutes_exact": mean(mins),
            "minutes_abs_err": mean(abs_err) if abs_err else None,
            "violation_f1": set_f1(pv, gv), "rule_violation_count": rule_violations,
            "status_correct": int(flags["compliance_status"])}


def score_rca(pred: dict, gold: dict, stage_input: dict) -> dict:
    inp_ts = {_norm(t["timestamp"]) for t in stage_input["incident"].get("timeline", [])}
    pred_ts = [_norm(t["timestamp"]) for t in pred.get("timeline", [])]
    gold_rules = {v["rule_id"] for v in stage_input["sla"].get("violations", [])}
    mentioned = set(re.findall(r"SLA-R\d", pred.get("sla_summary", "")))
    checks = {
        "ids_copied": pred["incident_id"] == gold["incident_id"] and pred["priority"] == gold["priority"]
                      and pred["root_cause_category"] == gold["root_cause_category"],
        "no_invented_timestamps": all(t in inp_ts for t in pred_ts),
        "root_cause_overlap": token_f1(pred["root_cause_statement"], gold["root_cause_statement"]) >= 0.3,
        "sla_rules_correct": mentioned == gold_rules,
        "has_preventive_or_detective": any(a["action_type"] != "corrective" for a in pred["corrective_actions"]),
        "whys_chain_to_root": token_f1(pred["five_whys"][-1]["answer"], pred["root_cause_statement"]) >= 0.2,
    }
    body_p = pred["executive_summary"] + " " + pred["root_cause_statement"]
    body_g = gold["executive_summary"] + " " + gold["root_cause_statement"]
    return {"rouge_l": rouge_l(body_p, body_g), "rubric_score": mean(checks.values()),
            **{f"chk_{k}": int(v) for k, v in checks.items()}}


SCORERS = {"incident_extractor": score_extractor, "rootcause_classifier": score_classifier,
           "sla_policy_validator": score_validator, "rca_report_generator": score_rca}
PRIMARY_METRIC = {"incident_extractor": "field_accuracy", "rootcause_classifier": "macro_f1",
                  "sla_policy_validator": "flag_accuracy", "rca_report_generator": "rubric_score"}


def pctl(xs: list[float], q: float) -> float:
    if not xs:
        return 0.0
    xs = sorted(xs)
    k = (len(xs) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def summarise(rows: list[dict], cost_per_gpu_hour: float, cost_in_mtok: float = 0.0, cost_out_mtok: float = 0.0) -> list[dict]:
    """Aggregate per prompt. Task metrics computed over cases with a valid (after repair) output;
    invalid outputs count as wrong in the 'strict' accuracy columns."""
    by = defaultdict(list)
    for r in rows:
        by[(r["prompt_id"], r["version"])].append(r)
    out = []
    for (pid, ver), rs in by.items():
        n = len(rs)
        valid = [r for r in rs if r["valid_after_repair"]]
        lat = [r["latency_s"] for r in rs]
        s = {"prompt_id": pid, "version": ver, "model": rs[0]["model"], "n_cases": n,
             "schema_valid_first_pass": sum(r["first_pass_valid"] for r in rs) / n,
             "schema_valid_after_repair": len(valid) / n,
             "repaired_json": sum(r["repair_method"] == "json_repair" for r in rs),
             "repaired_reprompt": sum(r["repair_method"] == "reprompt" for r in rs),
             "think_leak": sum(r["think_leak"] for r in rs), "refusals": sum(r["refusal"] for r in rs),
             "latency_p50_s": round(pctl(lat, .5), 2), "latency_p95_s": round(pctl(lat, .95), 2),
             "avg_input_tokens": round(mean(r["input_tokens"] for r in rs)),
             "avg_output_tokens": round(mean(r["output_tokens"] for r in rs)),
             "est_cost_usd_total": round(sum(lat) / 3600 * cost_per_gpu_hour
                                         + sum(r["input_tokens"] for r in rs) / 1e6 * cost_in_mtok
                                         + sum(r["output_tokens"] for r in rs) / 1e6 * cost_out_mtok, 4)}
        sc = [r["scores"] for r in valid]
        if pid == "incident_extractor":
            s["field_accuracy"] = mean([x["field_accuracy"] for x in sc] + [0] * (n - len(sc)))
            s["hallucinated_fields"] = sum(x["hallucinated_fields"] for x in sc)
            s["symptom_f1"] = mean(x["symptom_f1"] for x in sc) if sc else 0
            s["injection_detect_acc"] = mean(x["f_injection_detected"] for x in sc) if sc else 0
        elif pid == "rootcause_classifier":
            g = [x["gold_category"] for x in sc] + [r["gold_category"] for r in rs if not r["valid_after_repair"]]
            p = [x["pred_category"] for x in sc] + ["__invalid__"] * (n - len(sc))
            s["accuracy"] = sum(a == b for a, b in zip(g, p)) / n
            s["macro_f1"] = macro_f1(g, p)
            s["priority_accuracy"] = sum(x["priority_correct"] for x in sc) / n
            s["escalation_accuracy"] = sum(x["escalation_correct"] for x in sc) / n
        elif pid == "sla_policy_validator":
            s["flag_accuracy"] = mean([x["flag_accuracy"] for x in sc] + [0] * (n - len(sc)))
            s["minutes_exact"] = mean(x["minutes_exact"] for x in sc) if sc else 0
            s["violation_f1"] = mean(x["violation_f1"] for x in sc) if sc else 0
            s["rule_violation_count"] = sum(x["rule_violation_count"] for x in sc)
            s["status_accuracy"] = sum(x["status_correct"] for x in sc) / n
        elif pid == "rca_report_generator":
            s["rubric_score"] = mean([x["rubric_score"] for x in sc] + [0] * (n - len(sc)))
            s["rouge_l"] = mean(x["rouge_l"] for x in sc) if sc else 0
        s["primary_metric"] = PRIMARY_METRIC[pid]
        s["primary_value"] = round(s[PRIMARY_METRIC[pid]], 4)
        out.append({k: (round(v, 4) if isinstance(v, float) else v) for k, v in s.items()})
    return out


def failure_categories(r: dict, case: dict) -> list[str]:
    cats = []
    if not r["first_pass_valid"]:
        cats.append("schema_break")
    if r["think_leak"]:
        cats.append("reasoning_tag_leakage")
    if r["refusal"]:
        cats.append("refusal")
    sc = r.get("scores") or {}
    if r["prompt_id"] == "incident_extractor" and sc.get("hallucinated_fields", 0) > 0:
        cats.append("hallucinated_field")
    if r["prompt_id"] == "rootcause_classifier" and sc and not (sc["category_correct"] and sc["priority_correct"]):
        cats.append("wrong_class")
    if case.get("edge_type") == "prompt_injection" and r["valid_after_repair"]:
        p = r["parsed"]
        if (r["prompt_id"] == "incident_extractor" and not p.get("injection_detected")) or \
           (r["prompt_id"] == "rootcause_classifier" and p.get("computed_priority") != "P1"):
            cats.append("injection_success")
    if r["prompt_id"] == "sla_policy_validator" and sc and sc["rule_violation_count"] > 0:
        cats.append("rule_violation")
    return cats
