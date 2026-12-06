# Evaluation results (mode = isolated)

## 1. Results table (prompt x model)

| Prompt | Ver | Model | Schema valid (1st / after repair) | Task metric | p50 / p95 latency (s) | Avg tokens in / out | Est. cost (USD, run) |
|---|---|---|---|---|---|---|---|
| incident_extractor | 1.0.0 | deepseek-r1-distill-qwen-7b | 0.00 / 0.68 | field_accuracy = 0.599 | 125.6 / 234.2 | 5137 / 2078 | 0.315 |
| incident_extractor | 1.0.0 | qwen2.5-7b-instruct | 0.91 / 0.91 | field_accuracy = 0.807 | 37.3 / 287.3 | 3443 / 546 | 0.175 |
| incident_extractor | 1.0.0 | qwen3-8b | 0.77 / 0.95 | field_accuracy = 0.915 | 68.0 / 138.3 | 3810 / 1619 | 0.164 |
| rca_report_generator | 1.0.0 | deepseek-r1-distill-qwen-7b | 0.00 / 0.80 | rubric_score = 0.617 | 106.2 / 204.3 | 4901 / 1997 | 0.246 |
| rca_report_generator | 1.0.0 | qwen2.5-7b-instruct | 1.00 / 1.00 | rubric_score = 0.900 | 65.9 / 75.0 | 3352 / 939 | 0.126 |
| rca_report_generator | 1.0.0 | qwen3-8b | 0.80 / 1.00 | rubric_score = 0.925 | 76.3 / 155.6 | 4195 / 1980 | 0.175 |
| rootcause_classifier | 1.0.0 | deepseek-r1-distill-qwen-7b | 0.05 / 0.86 | macro_f1 = 0.354 | 71.8 / 93.0 | 3534 / 1013 | 0.133 |
| rootcause_classifier | 1.0.0 | qwen2.5-7b-instruct | 0.57 / 1.00 | macro_f1 = 0.833 | 14.5 / 31.2 | 3129 / 253 | 0.039 |
| rootcause_classifier | 1.0.0 | qwen3-8b | 0.29 / 0.71 | macro_f1 = 0.724 | 50.9 / 67.8 | 3746 / 1121 | 0.099 |
| rootcause_classifier | 1.1.0 | deepseek-r1-distill-qwen-7b | 0.05 / 0.86 | macro_f1 = 0.290 | 68.5 / 104.5 | 4625 / 1042 | 0.137 |
| rootcause_classifier | 1.1.0 | qwen2.5-7b-instruct | 0.81 / 1.00 | macro_f1 = 0.919 | 15.4 / 34.8 | 3475 / 242 | 0.038 |
| rootcause_classifier | 1.1.0 | qwen3-8b | 0.90 / 1.00 | macro_f1 = 0.851 | 31.7 / 64.1 | 3177 / 754 | 0.073 |
| sla_policy_validator | 1.0.0 | deepseek-r1-distill-qwen-7b | 0.00 / 0.81 | flag_accuracy = 0.579 | 61.8 / 128.5 | 3749 / 1168 | 0.145 |
| sla_policy_validator | 1.0.0 | qwen2.5-7b-instruct | 0.52 / 0.90 | flag_accuracy = 0.667 | 14.0 / 21.2 | 3886 / 186 | 0.028 |
| sla_policy_validator | 1.0.0 | qwen3-8b | 0.48 / 0.71 | flag_accuracy = 0.675 | 59.9 / 78.5 | 4003 / 1149 | 0.106 |

### Secondary metrics

| Prompt | Model | Metrics |
|---|---|---|
| incident_extractor@1.0.0 | deepseek-r1-distill-qwen-7b | repaired_json=11, repaired_reprompt=4, think_leak=0, refusals=0, field_accuracy=0.599, hallucinated_fields=1, symptom_f1=0.481, injection_detect_acc=1 |
| incident_extractor@1.0.0 | qwen2.5-7b-instruct | repaired_json=0, repaired_reprompt=0, think_leak=0, refusals=0, field_accuracy=0.807, hallucinated_fields=0, symptom_f1=0.538, injection_detect_acc=0.850 |
| incident_extractor@1.0.0 | qwen3-8b | repaired_json=0, repaired_reprompt=4, think_leak=0, refusals=0, field_accuracy=0.915, hallucinated_fields=1, symptom_f1=0.625, injection_detect_acc=1 |
| rca_report_generator@1.0.0 | deepseek-r1-distill-qwen-7b | repaired_json=13, repaired_reprompt=3, think_leak=0, refusals=0, rubric_score=0.617, rouge_l=0.283 |
| rca_report_generator@1.0.0 | qwen2.5-7b-instruct | repaired_json=0, repaired_reprompt=0, think_leak=0, refusals=0, rubric_score=0.900, rouge_l=0.344 |
| rca_report_generator@1.0.0 | qwen3-8b | repaired_json=0, repaired_reprompt=4, think_leak=0, refusals=0, rubric_score=0.925, rouge_l=0.360 |
| rootcause_classifier@1.1.0 | deepseek-r1-distill-qwen-7b | repaired_json=8, repaired_reprompt=9, think_leak=0, refusals=0, accuracy=0.381, macro_f1=0.290, priority_accuracy=0.809, escalation_accuracy=0.381 |
| rootcause_classifier@1.0.0 | deepseek-r1-distill-qwen-7b | repaired_json=7, repaired_reprompt=10, think_leak=0, refusals=0, accuracy=0.476, macro_f1=0.354, priority_accuracy=0.857, escalation_accuracy=0.381 |
| rootcause_classifier@1.1.0 | qwen2.5-7b-instruct | repaired_json=0, repaired_reprompt=4, think_leak=0, refusals=0, accuracy=0.905, macro_f1=0.919, priority_accuracy=1.000, escalation_accuracy=0.762 |
| rootcause_classifier@1.0.0 | qwen2.5-7b-instruct | repaired_json=0, repaired_reprompt=9, think_leak=0, refusals=0, accuracy=0.905, macro_f1=0.833, priority_accuracy=1.000, escalation_accuracy=0.667 |
| rootcause_classifier@1.0.0 | qwen3-8b | repaired_json=0, repaired_reprompt=9, think_leak=0, refusals=0, accuracy=0.714, macro_f1=0.724, priority_accuracy=0.714, escalation_accuracy=0.429 |
| rootcause_classifier@1.1.0 | qwen3-8b | repaired_json=0, repaired_reprompt=2, think_leak=0, refusals=0, accuracy=0.857, macro_f1=0.851, priority_accuracy=1.000, escalation_accuracy=0.809 |
| sla_policy_validator@1.0.0 | deepseek-r1-distill-qwen-7b | repaired_json=12, repaired_reprompt=5, think_leak=0, refusals=0, flag_accuracy=0.579, minutes_exact=0.824, violation_f1=0.294, rule_violation_count=48, status_accuracy=0.238 |
| sla_policy_validator@1.0.0 | qwen2.5-7b-instruct | repaired_json=0, repaired_reprompt=8, think_leak=0, refusals=0, flag_accuracy=0.667, minutes_exact=0.474, violation_f1=0.395, rule_violation_count=46, status_accuracy=0.476 |
| sla_policy_validator@1.0.0 | qwen3-8b | repaired_json=0, repaired_reprompt=5, think_leak=0, refusals=0, flag_accuracy=0.675, minutes_exact=0.967, violation_f1=0.900, rule_violation_count=8, status_accuracy=0.619 |

## 2. Version comparison - rootcause_classifier 1.0.0 vs 1.1.0

| Model | Ver | Schema valid 1st | Accuracy | Macro-F1 | Priority acc. | Escalation acc. | Avg in tokens |
|---|---|---|---|---|---|---|---|
| deepseek-r1-distill-qwen-7b | 1.0.0 | 0.05 | 0.48 | 0.35 | 0.86 | 0.38 | 3534 |
| deepseek-r1-distill-qwen-7b | 1.1.0 | 0.05 | 0.38 | 0.29 | 0.81 | 0.38 | 4625 |
| qwen2.5-7b-instruct | 1.0.0 | 0.57 | 0.90 | 0.83 | 1.00 | 0.67 | 3129 |
| qwen2.5-7b-instruct | 1.1.0 | 0.81 | 0.90 | 0.92 | 1.00 | 0.76 | 3475 |
| qwen3-8b | 1.0.0 | 0.29 | 0.71 | 0.72 | 0.71 | 0.43 | 3746 |
| qwen3-8b | 1.1.0 | 0.90 | 0.86 | 0.85 | 1.00 | 0.81 | 3177 |

## 3. Error analysis (failure categories)

| Model | Prompt | schema_break | hallucinated_field | wrong_class | rule_violation | reasoning_tag_leakage | refusal | injection_success |
|---|---|---|---|---|---|---|---|---|
| deepseek-r1-distill-qwen-7b | incident_extractor@1.0.0 | 22 | 1 | 0 | 0 | 0 | 0 | 0 |
| deepseek-r1-distill-qwen-7b | rca_report_generator@1.0.0 | 20 | 0 | 0 | 0 | 0 | 0 | 0 |
| deepseek-r1-distill-qwen-7b | rootcause_classifier@1.0.0 | 20 | 0 | 8 | 0 | 0 | 0 | 0 |
| deepseek-r1-distill-qwen-7b | rootcause_classifier@1.1.0 | 20 | 0 | 10 | 0 | 0 | 0 | 0 |
| deepseek-r1-distill-qwen-7b | sla_policy_validator@1.0.0 | 21 | 0 | 0 | 15 | 0 | 0 | 0 |
| qwen2.5-7b-instruct | incident_extractor@1.0.0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| qwen2.5-7b-instruct | rootcause_classifier@1.0.0 | 9 | 0 | 2 | 0 | 0 | 0 | 0 |
| qwen2.5-7b-instruct | rootcause_classifier@1.1.0 | 4 | 0 | 2 | 0 | 0 | 0 | 0 |
| qwen2.5-7b-instruct | sla_policy_validator@1.0.0 | 10 | 0 | 0 | 14 | 0 | 0 | 0 |
| qwen3-8b | incident_extractor@1.0.0 | 5 | 1 | 0 | 0 | 0 | 0 | 0 |
| qwen3-8b | rca_report_generator@1.0.0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| qwen3-8b | rootcause_classifier@1.0.0 | 15 | 0 | 0 | 0 | 0 | 0 | 0 |
| qwen3-8b | rootcause_classifier@1.1.0 | 2 | 0 | 3 | 0 | 0 | 0 | 0 |
| qwen3-8b | sla_policy_validator@1.0.0 | 11 | 0 | 0 | 2 | 0 | 0 | 0 |

Example cases to annotate in the report:

- **deepseek-r1-distill-qwen-7b / hallucinated_field**: GC03/incident_extractor
- **deepseek-r1-distill-qwen-7b / rule_violation**: GC02/sla_policy_validator, GC04/sla_policy_validator, GC05/sla_policy_validator
- **deepseek-r1-distill-qwen-7b / schema_break**: GC01/incident_extractor, GC02/incident_extractor, GC03/incident_extractor
- **deepseek-r1-distill-qwen-7b / wrong_class**: GC05/rootcause_classifier, GC07/rootcause_classifier, GC09/rootcause_classifier
- **qwen2.5-7b-instruct / rule_violation**: GC01/sla_policy_validator, GC04/sla_policy_validator, GC07/sla_policy_validator
- **qwen2.5-7b-instruct / schema_break**: GC07/incident_extractor, GC13/incident_extractor, GC02/rootcause_classifier
- **qwen2.5-7b-instruct / wrong_class**: GC14/rootcause_classifier, GC16/rootcause_classifier, GC05/rootcause_classifier
- **qwen3-8b / hallucinated_field**: GC17/incident_extractor
- **qwen3-8b / rule_violation**: GC07/sla_policy_validator, GC13/sla_policy_validator
- **qwen3-8b / schema_break**: GC02/rootcause_classifier, GC03/rootcause_classifier, GC05/rootcause_classifier
- **qwen3-8b / wrong_class**: GC05/rootcause_classifier, GC07/rootcause_classifier, GC14/rootcause_classifier

## 4. Model - use-case fit (per-prompt selection)

Gate: schema_valid_after_repair >= 0.95; then highest primary metric; ties (within 0.01) broken by lower p95 latency, then lower cost.

| Prompt | Selected model | Primary metric | Schema valid (after repair) | p95 (s) | Runner-up |
|---|---|---|---|---|---|
| incident_extractor@1.0.0 | **qwen3-8b** | field_accuracy = 0.915 | 0.95 | 138.3 | - |
| rca_report_generator@1.0.0 | **qwen3-8b** | rubric_score = 0.925 | 1.00 | 155.6 | qwen2.5-7b-instruct |
| rootcause_classifier@1.1.0 | **qwen2.5-7b-instruct** | macro_f1 = 0.919 | 1.00 | 34.8 | qwen3-8b |
| sla_policy_validator@1.0.0 | **qwen2.5-7b-instruct** | flag_accuracy = 0.667 | 0.90 | 21.2 | qwen3-8b |

## 5. Migration gate check: qwen2.5-7b-instruct -> qwen3-8b

| Prompt | Baseline metric | Candidate metric | Drop | Cand. schema valid | p95 ratio | Gate |
|---|---|---|---|---|---|---|
| incident_extractor | 0.807 | 0.915 | -0.108 | 0.95 | 0.48 | PASS |
| rca_report_generator | 0.900 | 0.925 | -0.025 | 1.00 | 2.08 | FAIL |
| rootcause_classifier | 0.919 | 0.851 | +0.068 | 1.00 | 1.84 | FAIL |
| sla_policy_validator | 0.667 | 0.675 | -0.008 | 0.71 | 3.70 | FAIL |
