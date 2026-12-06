"""One-command, reproducible golden-set evaluation.

    python eval/evaluate.py --model qwen2.5-7b-instruct
    python eval/evaluate.py --model gpt-oss-20b --prompt-version rootcause_classifier=1.0.0
    python eval/evaluate.py --model deepseek-r1-distill-qwen-7b --prompts rootcause_classifier,sla_policy_validator
    python eval/evaluate.py --model mock-oracle            # harness self-test, never a reported result
    python eval/evaluate.py --model qwen2.5-7b-instruct --workers 4 --resume   # parallel; continue after a disconnect

Speed: --workers N evaluates N cases at once (Ollama must run with OLLAMA_NUM_PARALLEL >= N; setup_ollama.py
--parallel sets it). Every finished case is saved to <run>/progress.jsonl, so --resume (or the same --tag)
continues an interrupted run instead of starting again. Results are identical to a sequential run.

Mode 'isolated' (default) feeds each prompt the golden upstream input, so each prompt is scored on its own.
Mode 'chained' feeds each prompt the previous prompt's validated output (end-to-end behaviour).
Outputs: eval/results/<model>/<run_tag>/{per_case.jsonl, per_case.csv, summary.csv, summary.json}
         and appends to eval/results/leaderboard.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eval.golden import load_golden  # noqa: E402
from eval.metrics import SCORERS, failure_categories, summarise  # noqa: E402
from eval.runner import run_stage  # noqa: E402
from models.client import DailyLimitReached, MockOracleClient, OpenAICompatClient, load_model_cfg  # noqa: E402
from registry import PromptRegistry  # noqa: E402
from rules.sla_engine import assess  # noqa: E402
from schemas.classifier import RootCauseClassification  # noqa: E402
from schemas.extractor import IncidentRecord  # noqa: E402

STAGES = ["incident_extractor", "rootcause_classifier", "sla_policy_validator", "rca_report_generator"]


def parse_versions(items: list[str], reg: PromptRegistry) -> dict[str, str]:
    v = {pid: reg.latest(pid) for pid, _ in reg.list()}
    for it in items or []:
        pid, _, ver = it.partition("=")
        if pid not in v:
            raise SystemExit(f"unknown prompt '{pid}'")
        v[pid] = ver
    return v


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True)
    ap.add_argument("--prompt-version", action="append", default=[], help="id=semver, repeatable")
    ap.add_argument("--prompts", default="all")
    ap.add_argument("--mode", choices=["isolated", "chained"], default="isolated")
    ap.add_argument("--golden", default=str(ROOT / "data" / "golden_set.jsonl"))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--no-repair", action="store_true")
    ap.add_argument("--tag", default="")
    ap.add_argument("--out", default=str(ROOT / "eval" / "results"))
    ap.add_argument("--workers", type=int, default=4,
                    help="cases evaluated in parallel (Ollama needs OLLAMA_NUM_PARALLEL >= this; hosted endpoints: mind rate limits)")
    ap.add_argument("--resume", action="store_true", help="continue the newest unfinished run with the same settings")
    args = ap.parse_args()

    random.seed(args.seed)
    reg = PromptRegistry()
    versions = parse_versions(args.prompt_version, reg)
    stages = STAGES if args.prompts == "all" else [s.strip() for s in args.prompts.split(",")]
    cases = load_golden(args.golden)[: args.limit or None]
    cfg = load_model_cfg(args.model)
    client = MockOracleClient(cfg, args.seed) if cfg["provider"] == "mock" else OpenAICompatClient(cfg)

    vtag = "_".join(f"{s.split('_')[0]}{versions[s]}" for s in stages)
    model_dir = Path(args.out) / args.model
    run_tag = args.tag
    if not run_tag and args.resume:   # newest run with the same mode + prompt versions
        prev = sorted([d for d in model_dir.glob(f"*_{args.mode}_{vtag}")
                       if (d / "progress.jsonl").exists() or (d / "summary.json").exists()], key=lambda d: d.name)
        if prev and (prev[-1] / "summary.json").exists():
            print(f"[{args.model}] already complete: {prev[-1]} - skipping (drop --resume to run it again)")
            return
        run_tag = prev[-1].name if prev else None
        if not run_tag:
            print(f"[{args.model}] no checkpoint found for mode={args.mode} {vtag} in {model_dir} - starting a new run")
    run_tag = run_tag or f"{datetime.now():%Y%m%d-%H%M%S}_{args.mode}_{vtag}"
    out_dir = model_dir / run_tag
    out_dir.mkdir(parents=True, exist_ok=True)
    workers = 1 if isinstance(client, MockOracleClient) else max(1, args.workers)   # mock oracle is not thread-safe
    print(f"Model {args.model} ({cfg['model_name']}, {cfg['quantisation']}) | mode={args.mode} | "
          f"versions={ {s: versions[s] for s in stages} } | cases={len(cases)} | workers={workers} -> {out_dir}")

    # ---- checkpoint: every finished case is appended to progress.jsonl, so a stopped run can resume
    progress = out_dir / "progress.jsonl"
    done: dict[str, list] = {}
    if progress.exists():
        for line in progress.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                done[d["case_id"]] = d["rows"]
        print(f"resuming: {len(done)} case(s) already finished in this run")
    lock = threading.Lock()

    def process_case(c: dict) -> list[dict]:
        out_rows, lines = [], []
        carried: dict = {}
        for stage in stages:
            if stage not in c["stages"]:
                continue  # stage not applicable (e.g. out-of-scope ticket, unresolved incident)
            gold = c["stages"][stage]
            stage_input = gold["input"]
            if args.mode == "chained" and stage != "incident_extractor":
                if not carried.get("ok"):
                    out_rows.append({"case_id": c["case_id"], "prompt_id": stage, "version": versions[stage],
                                     "model": args.model, "skipped_upstream_failure": True})
                    continue
                stage_input = carried["next_inputs"][stage]
            if isinstance(client, MockOracleClient):
                client.prime(gold["expected"])
            r = run_stage(reg, client, cfg.get("variant_alias", args.model), stage, versions[stage], stage_input, not args.no_repair)
            r["model"] = args.model
            r.update(case_id=c["case_id"], category=c["category"], difficulty=c["difficulty"],
                     edge_case=c["edge_case"], edge_type=c.get("edge_type"))
            if stage == "rootcause_classifier":
                r["gold_category"] = gold["expected"]["category"]
            if r["valid_after_repair"]:
                fn = SCORERS[stage]
                r["scores"] = fn(r["parsed"], gold["expected"], stage_input) if stage == "rca_report_generator" \
                    else fn(r["parsed"], gold["expected"])
            r["failure_categories"] = failure_categories(r, c)
            out_rows.append(r)
            if args.mode == "chained":   # build inputs for the next prompt from this prompt's validated output
                carried.setdefault("next_inputs", {})
                carried["ok"] = r["valid_after_repair"]
                if r["valid_after_repair"]:
                    pr = r["parsed"]
                    if stage == "incident_extractor":
                        if not pr["is_incident"]:
                            carried["ok"] = False
                        carried["inc"] = pr
                        carried["next_inputs"]["rootcause_classifier"] = {
                            "incident": pr, "recent_changes": c["stages"].get("rootcause_classifier", {})
                            .get("input", {}).get("recent_changes", [])}
                    elif stage == "rootcause_classifier":
                        carried["cls"] = pr
                        carried["next_inputs"]["sla_policy_validator"] = {"incident": carried["inc"], "classification": pr}
                    elif stage == "sla_policy_validator":
                        carried["next_inputs"]["rca_report_generator"] = {
                            "incident": carried["inc"], "classification": carried["cls"], "sla": pr}
            mark = "OK " if r["first_pass_valid"] else ("FIX" if r["valid_after_repair"] else "ERR")
            lines.append(f"  {c['case_id']} {stage:22s} {mark} {r['latency_s']:6.2f}s {','.join(r['failure_categories'])}")
        with lock:
            with progress.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"case_id": c["case_id"], "rows": out_rows}, ensure_ascii=False, default=str) + "\n")
                fh.flush()
                os.fsync(fh.fileno())   # push to Google Drive now, so a runtime disconnect doesn't lose it
            print("\n".join(lines), flush=True)
        return out_rows

    t_start = time.time()
    todo = [c for c in cases if c["case_id"] not in done]
    results: dict[str, list] = dict(done)
    try:
        if workers == 1:
            for i, c in enumerate(todo, 1):
                results[c["case_id"]] = process_case(c)
                print(f"  -- {len(done) + i}/{len(cases)} cases, {(time.time() - t_start) / 60:.1f} min elapsed", flush=True)
        else:
            from concurrent.futures import ThreadPoolExecutor, as_completed
            with ThreadPoolExecutor(max_workers=workers) as ex:
                futs = {ex.submit(process_case, c): c["case_id"] for c in todo}
                try:
                    for i, f in enumerate(as_completed(futs), 1):
                        results[futs[f]] = f.result()
                        print(f"  -- {len(done) + i}/{len(cases)} cases, {(time.time() - t_start) / 60:.1f} min elapsed", flush=True)
                except BaseException:
                    for f in futs:
                        f.cancel()
                    raise
    except DailyLimitReached as e:
        saved = sum(1 for line in progress.read_text(encoding="utf-8").splitlines() if line.strip()) if progress.exists() else 0
        print(f"\nSTOPPED: {e}\n{saved}/{len(cases)} cases are saved in {out_dir}.\n"
              f"Re-run the same command with --resume after the quota resets to finish this run.")
        sys.exit(3)
    rows = [r for c in cases for r in results.get(c["case_id"], [])]   # keep golden-set order (deterministic files)

    scored = [r for r in rows if not r.get("skipped_upstream_failure")]
    summary = summarise(scored, cfg.get("cost_per_gpu_hour_usd", 0.0), cfg.get("cost_per_mtok_in_usd", 0.0),
                        cfg.get("cost_per_mtok_out_usd", 0.0))
    meta = {"model": args.model, "model_name": cfg["model_name"], "provider": cfg["provider"],
            "quantisation": cfg["quantisation"], "hardware": cfg.get("hardware"), "mode": args.mode,
            "versions": {s: versions[s] for s in stages}, "seed": args.seed, "n_cases": len(cases),
            "wall_clock_s": round(time.time() - t_start, 1),
            "skipped_upstream": sum(1 for r in rows if r.get("skipped_upstream_failure"))}
    with (out_dir / "per_case.jsonl").open("w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
    flat_keys = ["case_id", "prompt_id", "version", "model", "category", "difficulty", "edge_type",
                 "first_pass_valid", "valid_after_repair", "repair_method", "latency_s", "input_tokens",
                 "output_tokens", "failure_categories", "first_pass_error", "final_error"]
    with (out_dir / "per_case.csv").open("w", newline="") as f:
        w = csv.writer(f)
        score_keys = sorted({k for r in scored for k in (r.get("scores") or {})})
        w.writerow(flat_keys + score_keys)
        for r in scored:
            sc = r.get("scores") or {}
            w.writerow([("|".join(r[k]) if k == "failure_categories" else r.get(k)) for k in flat_keys] +
                       [sc.get(k) for k in score_keys])
    keys = sorted({k for s in summary for k in s})
    with (out_dir / "summary.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(summary)
    (out_dir / "summary.json").write_text(json.dumps({"meta": meta, "summary": summary}, indent=2))
    lb = Path(args.out) / "leaderboard.csv"
    lb_keys = ["run_tag", "model", "mode", "prompt_id", "version", "n_cases", "schema_valid_first_pass",
               "schema_valid_after_repair", "primary_metric", "primary_value", "latency_p50_s", "latency_p95_s",
               "avg_input_tokens", "avg_output_tokens", "est_cost_usd_total"]
    new = not lb.exists()
    with lb.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=lb_keys, extrasaction="ignore")
        if new:
            w.writeheader()
        for s in summary:
            w.writerow({**s, "run_tag": run_tag, "mode": args.mode})

    print("\nprompt                 ver    valid1st  validFix  metric               value   p50s   p95s  in_tok out_tok")
    for s in summary:
        print(f"{s['prompt_id']:22s} {s['version']:6s} {s['schema_valid_first_pass']:8.2f} {s['schema_valid_after_repair']:9.2f}"
              f"  {s['primary_metric']:18s} {s['primary_value']:6.3f} {s['latency_p50_s']:6.2f} {s['latency_p95_s']:6.2f}"
              f" {s['avg_input_tokens']:7d} {s['avg_output_tokens']:7d}")
    if cfg["provider"] == "mock":
        print("\n[mock-oracle] harness self-test only - do not report these numbers.")


if __name__ == "__main__":
    main()
