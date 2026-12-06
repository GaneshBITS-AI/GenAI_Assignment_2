# Part B – Versioned Prompt Registry: IT Incident → RCA (Org-X Managed Services)

PCAM* ZG516 Applied Generative AI – Assignment 2, Part B (individual).

A production-shaped prompt registry that turns raw ITSM incident tickets from a banking client
(masked as **CLT-BNK**) into a validated, client-ready Root Cause Analysis. It runs as four
versioned prompts with Pydantic v2 contracts, a 22-case golden set, and an evaluation across three
open-weight model families.

```
ticket text ──► incident_extractor ──► rootcause_classifier ──► sla_policy_validator ──► rca_report_generator ──► RCA
               (extraction)            (classification)          (validation)              (generation)
               IncidentRecord          RootCauseClassification   SLAAssessment             RCAReport
```

## Repository layout

```
README.md                     setup + ONE command to reproduce evaluation
registry/
  prompts/*.yaml              5 prompt versions (4 prompts; rootcause_classifier has 1.0.0 and 1.1.0)
  registry.py                 load / list / get / render / diff API
schemas/*.py                  Pydantic v2 input/output models + business-rule validators
rules/sla_engine.py           deterministic contract SLA engine (ground truth + production cross-check)
data/
  golden_source.yaml          human-authored golden cases (source of truth)
  build_golden.py             builds + schema-checks golden_set.jsonl
  golden_set.jsonl            22 cases, 9 edge/adversarial
  DATA_STATEMENT.md
eval/
  evaluate.py                 one-command evaluation
  runner.py                   render → call → parse → repair ladder
  metrics.py                  task-appropriate metrics per prompt role
  compare.py                  cross-model tables, version diff, error analysis, model selection, gates
  results/                    per-case logs + summary CSV per model run
models/config.yaml            endpoints, quantisation, hardware, cost per model
models/client.py              OpenAI-compatible client (Ollama / vLLM / hosted)
token_count.py                proves ≥ 4,000 tokens, ≥ 500 per prompt
notebooks/PartB_Colab.ipynb   end-to-end run on Google Colab GPU
tests/test_registry.py        registry, few-shot and golden-set validity tests
report.pdf                    (add after export) Part B report, ≤ 8 pages
```

## Setup

```bash
pip install -r requirements.txt
# Serve models (Colab or local GPU) with Ollama:
curl -fsSL https://ollama.com/install.sh | sh
ollama serve &                       # OpenAI-compatible API on http://localhost:11434/v1
ollama pull qwen2.5:7b-instruct
ollama pull deepseek-r1:7b
ollama pull gpt-oss:20b
```

To use vLLM or a hosted open-weight endpoint (Groq, Together, OpenRouter) instead, edit `base_url`,
`api_key` and `model_name` in `models/config.yaml`. Only Qwen, DeepSeek and gpt-oss models are allowed.

## Reproduce the evaluation (one command per model)

```bash
python eval/evaluate.py --model qwen2.5-7b-instruct
```

Fixed settings: seed 42, temperature 0.0 for every prompt except where a model variant overrides it
(DeepSeek-R1 runs at 0.6 as its model card recommends, with the seed still fixed).

Full study (3 models, both classifier versions, chained end-to-end run, tables):

```bash
for m in qwen2.5-7b-instruct deepseek-r1-distill-qwen-7b gpt-oss-20b; do
  python eval/evaluate.py --model $m                                                   # latest versions
  python eval/evaluate.py --model $m --prompts rootcause_classifier --prompt-version rootcause_classifier=1.0.0
done
python eval/evaluate.py --model qwen2.5-7b-instruct --mode chained
python eval/compare.py --baseline qwen2.5-7b-instruct --candidate gpt-oss-20b         # -> docs/results_tables.md
python token_count.py --all-versions                                                  # -> docs/token_counts.csv
```

Harness self-test with no GPU: `python eval/evaluate.py --model mock-oracle`. It replays golden answers
with deliberately injected faults (code fences, think tags, trailing commas, bad enums), so every
repair path runs. **Never report mock-oracle numbers.**

## Registry API

```python
from registry import PromptRegistry
reg = PromptRegistry()
reg.list()                                    # [('incident_extractor', ['1.0.0']), ('rootcause_classifier', ['1.0.0','1.1.0']), ...]
p = reg.get("rootcause_classifier", version="1.1.0", model="gpt-oss-20b")   # merged params + schemas
messages, p = reg.render("rootcause_classifier", inputs, version="1.1.0", model="deepseek-r1-distill-qwen-7b")
print(reg.diff("rootcause_classifier", "1.0.0", "1.1.0"))
```

Every entry carries: `id, version (semver), owner, description, task_type, input_schema, output_schema,
template, model_variants, default_params, changelog, created_at` (plus `tags`, `partials`).
The template has four parts: system policy, business rules, few-shot examples, and an output contract
(the JSON Schema generated from the Pydantic output model at render time). Model variants hold the
per-model differences:

| Model | Variant settings |
|---|---|
| qwen2.5-7b-instruct | `response_format: json_object` |
| qwen3-8b | `json_object`, `enable_thinking: false` (`/no_think`) |
| deepseek-r1-distill-qwen-7b | no system prompt (merged into user turn), `strip_think_tags`, larger `max_tokens`, temp 0.6 |
| gpt-oss-20b | `json_object`, `reasoning_effort: low/medium` |

## Validation and repair (reported separately)

`first_pass` (only variant post-processing such as think-tag stripping) → `json_repair` (deterministic:
fences, outer braces, trailing commas) → `reprompt` (one retry with the validation error) → `failed`.
Each case's outcome is logged in `per_case.csv`. The summary reports first-pass validity and
after-repair validity as separate columns.

## Declarations

* **AI-assistant use:** an AI coding assistant (Claude) was used to scaffold boilerplate code
  (registry loader, evaluation harness, metrics, notebook). The use case, business rules, SLA policy,
  prompts, golden set and analysis must be reviewed, adapted and owned by the student. *Student: edit
  this paragraph to describe your actual use honestly.*
* **Data handling:** see `data/DATA_STATEMENT.md`.
* **LLM-as-judge:** not used. Generation quality is scored with ROUGE-L against a reference plus an
  automated rubric of six rule checks. No judge calibration is needed.
