"""Robust Ollama setup for Google Colab (or any Linux box): install -> start -> pull -> smoke test.

    python scripts/setup_ollama.py                                  # Part A model (qwen2.5:7b-instruct)
    python scripts/setup_ollama.py --models qwen2.5:7b-instruct deepseek-r1:7b gpt-oss:20b   # Part B
    python scripts/setup_ollama.py --update-config config.yaml      # write the model name that actually worked
    python scripts/setup_ollama.py --models-dir DIR --skip-smoke    # model already on Drive: install + start only
    python scripts/setup_ollama.py --models-dir "/content/drive/MyDrive/GenAI_Assignment2/ollama_models"   # cache weights on Drive

What it fixes compared with `curl ... | sh` + `ollama pull`:
  * installs pciutils/lshw first - the official install.sh exits early when neither lspci nor lshw exists (Colab)
  * shows installer output; falls back to the release tarball if install.sh fails
  * starts `ollama serve` detached (keeps running after this script ends) and WAITS until the API answers
  * pulls through the HTTP API with a compact progress line, retries (downloads resume), and a stall timeout
  * if the Ollama registry download keeps failing, pulls the same Q4_K_M weights from Hugging Face
    (hf.co/<repo>:Q4_K_M) and tells you the model name to use (or writes it with --update-config)
  * runs a 1-line generation and reports whether the model is on the GPU
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

API = os.environ.get("OLLAMA_HOST_URL", "http://127.0.0.1:11434")
LOG = Path("/tmp/ollama.log")
HF_FALLBACK = {   # same Q4_K_M quantisation, hosted on Hugging Face
    "qwen2.5:7b-instruct": "hf.co/bartowski/Qwen2.5-7B-Instruct-GGUF:Q4_K_M",
    "qwen2.5:7b": "hf.co/bartowski/Qwen2.5-7B-Instruct-GGUF:Q4_K_M",
    "qwen3:8b": "hf.co/Qwen/Qwen3-8B-GGUF:Q4_K_M",
    "deepseek-r1:7b": "hf.co/bartowski/DeepSeek-R1-Distill-Qwen-7B-GGUF:Q4_K_M",
    "gpt-oss:20b": "hf.co/ggml-org/gpt-oss-20b-GGUF",
}


def sh(cmd: str, check: bool = False, quiet: bool = False) -> int:
    print(f"$ {cmd}")
    p = subprocess.run(cmd, shell=True, text=True, capture_output=quiet)
    if check and p.returncode != 0:
        if quiet:
            print(p.stdout[-2000:], p.stderr[-2000:])
        raise SystemExit(f"command failed ({p.returncode}): {cmd}")
    return p.returncode


def api(path: str, payload: dict | None = None, timeout: float = 10):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(API + path, data=data, headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout)


def server_up() -> str | None:
    try:
        with api("/api/version", timeout=3) as r:
            return json.loads(r.read())["version"]
    except Exception:  # noqa: BLE001
        return None


# ----------------------------------------------------------------------------- 1. install
def install():
    if shutil.which("ollama"):
        print("ollama already installed:", subprocess.run("ollama --version", shell=True, capture_output=True, text=True).stdout.strip())
        return
    sh("apt-get -qq update > /dev/null 2>&1; apt-get -qq install -y pciutils lshw zstd curl > /dev/null 2>&1")
    rc = sh("curl -fsSL https://ollama.com/install.sh | sh")
    if not shutil.which("ollama"):
        print(f"install.sh did not produce an ollama binary (exit {rc}); trying the release tarball directly")
        sh("curl -fL --retry 5 --retry-delay 3 -o /tmp/ollama.tgz https://ollama.com/download/ollama-linux-amd64.tgz", check=True)
        sh("tar -xzf /tmp/ollama.tgz -C /usr", check=True)
    if not shutil.which("ollama"):
        raise SystemExit("Ollama could not be installed - see the output above (network/proxy?).")
    sh("ollama --version")


# ----------------------------------------------------------------------------- 2. start
def start(wait_s: int = 90, models_dir: str | None = None, context: int = 8192, restart: bool = False, parallel: int = 4):
    v = server_up()
    if v and restart:
        print("restarting ollama server to apply settings")
        subprocess.run("pkill -f 'ollama serve'", shell=True)
        time.sleep(3)
        v = server_up()
    if v:
        print(f"ollama server already running (v{v}) - settings unchanged; use --restart to apply a new --context")
        return
    # OLLAMA_CONTEXT_LENGTH: default context for every model (Ollama's own default, 4096, silently truncates long prompts)
    # OLLAMA_NUM_PARALLEL: requests served at once on the GPU (evaluate.py --workers uses this). KV-cache memory
    # grows with context x parallel; a 7B Q4 model at 16k x 4 needs ~9 GB, which fits a 16 GB T4.
    env = {**os.environ, "OLLAMA_HOST": "0.0.0.0:11434", "OLLAMA_KEEP_ALIVE": "30m", "OLLAMA_CONTEXT_LENGTH": str(context),
           "OLLAMA_NUM_PARALLEL": str(parallel), "OLLAMA_MAX_LOADED_MODELS": "1"}
    print(f"context length: {context} tokens | parallel requests: {parallel}")
    if models_dir:   # e.g. a Google Drive folder: weights downloaded once, reused by every later Colab session
        Path(models_dir).mkdir(parents=True, exist_ok=True)
        env["OLLAMA_MODELS"] = models_dir
        print(f"model store: {models_dir}")
    # fully detached: no stdin/stdout tie to this process, so the notebook cell finishes when this script does
    subprocess.Popen(["ollama", "serve"], stdin=subprocess.DEVNULL, stdout=LOG.open("w"), stderr=subprocess.STDOUT,
                     env=env, start_new_session=True, close_fds=True)
    t0 = time.time()
    while time.time() - t0 < wait_s:
        v = server_up()
        if v:
            print(f"ollama server up (v{v}) after {time.time() - t0:.0f}s; log: {LOG}")
            gpu = re.findall(r"(inference compute.*|no compatible GPUs.*|library=\w+.*)", LOG.read_text(errors="ignore"))
            print("GPU detection:", gpu[-1] if gpu else "see log")
            return
        time.sleep(2)
    print(LOG.read_text(errors="ignore")[-3000:])
    raise SystemExit("ollama serve did not start - log tail above.")


def local_models() -> set[str]:
    try:
        with api("/api/tags", timeout=10) as r:
            names = {m["name"] for m in json.loads(r.read()).get("models", [])}
    except Exception:  # noqa: BLE001
        return set()
    return names | {n.removesuffix(":latest") for n in names}


# ----------------------------------------------------------------------------- 3. pull
def pull(model: str, retries: int = 4, stall_s: int = 180) -> bool:
    for attempt in range(1, retries + 1):
        print(f"pull {model} (attempt {attempt}/{retries})")
        try:
            last_print, last_progress, last_done = 0.0, time.time(), -1
            with api("/api/pull", {"model": model, "stream": True}, timeout=stall_s) as r:
                for line in r:
                    ev = json.loads(line)
                    if "error" in ev:
                        raise RuntimeError(ev["error"])
                    done, total = ev.get("completed", 0), ev.get("total", 0)
                    if done != last_done:
                        last_progress, last_done = time.time(), done
                    if time.time() - last_progress > stall_s:
                        raise TimeoutError(f"no progress for {stall_s}s")
                    if time.time() - last_print > 5 or ev.get("status") == "success":
                        pct = f"{100 * done / total:5.1f}% of {total / 1e9:.2f} GB" if total else ""
                        print(f"  {ev.get('status', '')[:40]:40s} {pct}", flush=True)
                        last_print = time.time()
                    if ev.get("status") == "success":
                        return True
        except Exception as e:  # noqa: BLE001  (socket timeouts, registry errors, resets)
            print(f"  failed: {type(e).__name__}: {e}")
            time.sleep(5 * attempt)   # partial layers are kept, so the next attempt resumes
    return False


def smoke_test(model: str):
    t0 = time.time()
    with api("/api/generate", {"model": model, "prompt": "Reply with the single word: ready",
                               "stream": False, "options": {"temperature": 0, "num_predict": 8}}, timeout=600) as r:
        out = json.loads(r.read())
    print(f"smoke test {model}: {out.get('response', '').strip()!r} in {time.time() - t0:.1f}s")
    ps = subprocess.run("ollama ps", shell=True, capture_output=True, text=True).stdout
    print(ps)
    if "GPU" not in ps:
        print("WARNING: model is not on the GPU. Runtime -> Change runtime type -> T4 GPU, then restart and re-run.")


def update_config(path: str, old: str, new: str):
    p = Path(path)
    s = p.read_text()
    s2 = re.sub(rf"(model:\s*){re.escape(old)}\b", rf"\g<1>{new}", s)       # Part A config.yaml
    s2 = re.sub(rf'(model_name:\s*"?){re.escape(old)}("?)', rf"\g<1>{new}\g<2>", s2)   # Part B models/config.yaml
    if s2 != s:
        p.write_text(s2)
        print(f"updated {path}: {old} -> {new}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["qwen2.5:7b-instruct"])
    ap.add_argument("--update-config", nargs="*", default=[], help="config files to rewrite if a fallback name is used")
    ap.add_argument("--no-fallback", action="store_true")
    ap.add_argument("--skip-smoke", action="store_true", help="don't run the test generation for models already present (faster start; the first real query then loads the model)")
    ap.add_argument("--context", type=int, default=8192, help="context window (prompt + answer) for every model; Part B needs 16384")
    ap.add_argument("--parallel", type=int, default=4, help="requests the server handles at once (match evaluate.py --workers)")
    ap.add_argument("--restart", action="store_true", help="restart a running server so --context / --models-dir take effect")
    ap.add_argument("--models-dir", default=None, help="where Ollama keeps model weights (put it on Google Drive to download only once)")
    args = ap.parse_args()
    sh("nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv || echo 'NO GPU - switch runtime to T4'")
    sh("df -h / | tail -1")
    install()
    start(models_dir=args.models_dir, context=args.context, restart=args.restart, parallel=args.parallel)
    final = {}
    have = local_models()
    for m in args.models:
        name = m
        fallback = HF_FALLBACK.get(m)
        if m in have or (fallback and fallback in have):
            name = m if m in have else fallback
            print(f"{name}: already in the model store - no download")
            if not args.skip_smoke:
                smoke_test(name)
            final[m] = name
            if name != m:
                for cfg in args.update_config:
                    update_config(cfg, m, name)
            continue
        ok = pull(m)
        if not ok and not args.no_fallback and m in HF_FALLBACK:
            print(f"registry pull failed for {m}; trying Hugging Face copy {HF_FALLBACK[m]}")
            name = HF_FALLBACK[m]
            ok = pull(name)
        if not ok:
            print(LOG.read_text(errors="ignore")[-2000:])
            raise SystemExit(f"could not download {m}. Check disk space (df -h) and network, then re-run (download resumes).")
        smoke_test(name)
        final[m] = name
        if name != m:
            for cfg in args.update_config:
                update_config(cfg, m, name)
    print("\nREADY:", ", ".join(f"{k} -> {v}" if k != v else k for k, v in final.items()))
    sys.stdout.flush()


if __name__ == "__main__":
    main()
