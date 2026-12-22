"""Test indipendente di connettivita' e generazione Ollama.

Uso:
    python tools/test_ollama_generate.py
    python tools/test_ollama_generate.py --model llama3.1 --prompt "Rispondi solo con OK."
"""
from __future__ import annotations

import argparse
import os
import sys
import time
import requests

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def check_tags(base_url: str, timeout: float) -> list[str]:
    url = f"{base_url}/api/tags"
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()
    return [m["name"] for m in data.get("models", []) if m.get("name")]


def test_generate(base_url: str, model: str, prompt: str, timeout: float) -> tuple[str, float]:
    url = f"{base_url}/api/generate"
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.0, "num_predict": 64},
    }
    t0 = time.perf_counter()
    resp = requests.post(url, json=payload, timeout=timeout)
    resp.raise_for_status()
    elapsed = time.perf_counter() - t0
    data = resp.json()
    return (data.get("response") or "").strip(), elapsed


def main() -> int:
    ap = argparse.ArgumentParser(description="Verifica indipendente di generazione Ollama")
    ap.add_argument("--url", default=os.getenv("OLLAMA_URL", "http://127.0.0.1:11434"))
    ap.add_argument("--model", default=os.getenv("OLLAMA_MODEL", "llama3.1"))
    ap.add_argument("--prompt", default="Rispondi esclusivamente con: OK")
    ap.add_argument("--tags-timeout", type=float, default=float(os.getenv("OLLAMA_TIMEOUT", "5")))
    ap.add_argument(
        "--gen-timeout",
        type=float,
        default=float(os.getenv("OLLAMA_GENERATE_TIMEOUT", "60")),
    )
    args = ap.parse_args()

    base_url = args.url.rstrip("/")
    print(f"== Ollama URL: {base_url}")
    print(f"== Modello richiesto: {args.model}")

    try:
        models = check_tags(base_url, args.tags_timeout)
        print(f"  [OK] /api/tags raggiungibile. Modelli presenti: {models or '(nessuno)'}")
    except Exception as exc:
        print(f"  [KO] Impossibile contattare {base_url}/api/tags: {exc}")
        return 1

    if args.model not in models and not any(m.startswith(f"{args.model}:") for m in models):
        print(f"  [ATTENZIONE] Il modello '{args.model}' non risulta tra quelli scaricati.")
        print(f"  Suggerimento: ollama pull {args.model}")

    try:
        text, elapsed = test_generate(base_url, args.model, args.prompt, args.gen_timeout)
        print(f"  [OK] /api/generate risposto in {elapsed:.2f}s")
        print(f"  [RISPOSTA] {text!r}")
        return 0 if text else 1
    except Exception as exc:
        print(f"  [KO] Errore durante /api/generate: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
