"""Deterministic reference implementation of the CLT-BNK SLA policy (schedule 4).

Used for three things:
  1. producing the ground-truth SLAAssessment in the golden set,
  2. counting rule violations in LLM output during evaluation,
  3. as a production fallback / cross-check for the sla_policy_validator prompt.
"""
from __future__ import annotations

import math

from schemas.classifier import RootCauseClassification
from schemas.common import (P1_BRIDGE_TARGET_MIN, REPEAT_THRESHOLD_30D, SLA_TARGETS, Priority,
                            RootCauseCategory)
from schemas.extractor import IncidentRecord
from schemas.validator import SLAAssessment, Violation


def _minutes(a, b) -> int | None:
    if a is None or b is None:
        return None
    return int(round((b - a).total_seconds() / 60))


def assess(inc: IncidentRecord, cls: RootCauseClassification) -> SLAAssessment:
    pr = cls.computed_priority
    resp_target, res_target = SLA_TARGETS[pr]
    resp = _minutes(inc.detected_at, inc.responded_at)
    res = _minutes(inc.detected_at, inc.resolved_at)
    violations: list[Violation] = []

    resp_met = None if resp is None else resp <= resp_target
    res_met = None if res is None else res <= res_target
    if resp_met is False:
        violations.append(Violation(rule_id="SLA-R1", severity="major",
                                    detail=f"Response took {resp} min against {resp_target} min target for {pr.value}"))
    if res_met is False:
        violations.append(Violation(rule_id="SLA-R2", severity="major",
                                    detail=f"Resolution took {res} min against {res_target} min target for {pr.value}"))

    bridge_met = None
    if pr == Priority.P1:
        b = _minutes(inc.detected_at, inc.bridge_opened_at)
        if b is None:
            bridge_met = False
            violations.append(Violation(rule_id="SLA-R3", severity="major",
                                        detail="No major-incident bridge recorded for a P1 incident"))
        else:
            bridge_met = b <= P1_BRIDGE_TARGET_MIN
            if not bridge_met:
                violations.append(Violation(rule_id="SLA-R3", severity="major",
                                            detail=f"Bridge opened after {b} min against {P1_BRIDGE_TARGET_MIN} min target"))
        if res is not None:
            needed = max(1, math.ceil(res / 60))
            if inc.customer_updates_count < needed:
                violations.append(Violation(rule_id="SLA-R4", severity="minor",
                                            detail=f"{inc.customer_updates_count} customer updates sent, {needed} required (hourly)"))

    if inc.environment == "prod" and not inc.affected_ci:
        violations.append(Violation(rule_id="SLA-R5", severity="minor",
                                    detail="Production incident has no CMDB configuration item recorded"))

    problem = (
        (pr in (Priority.P1, Priority.P2) and res_met is False)
        or inc.repeat_count_30d >= REPEAT_THRESHOLD_30D
        or (pr in (Priority.P1, Priority.P2) and cls.category == RootCauseCategory.unknown)
    )
    rca = pr in (Priority.P1, Priority.P2) or problem

    if inc.detected_at is None or inc.responded_at is None or inc.resolved_at is None:
        status = "insufficient_data"
    elif any(v.severity == "major" for v in violations):
        status = "breached"
    elif violations:
        status = "compliant_with_observations"
    else:
        status = "compliant"

    # keep BR-V1 consistent for insufficient_data cases
    return SLAAssessment(priority=pr, response_minutes=resp, resolution_minutes=res,
                         response_sla_met=resp_met, resolution_sla_met=res_met,
                         bridge_sla_met=bridge_met, violations=violations,
                         problem_record_required=problem, rca_required=rca,
                         compliance_status=status, notes="Computed by deterministic SLA engine")
