"""Verifica lo staging (8001) senza toccare la produzione (8000).

Uso: python tools/verify_staging.py [--prod 8000] [--staging 8001]
Esce con codice 0 solo se staging risponde e la produzione e' rimasta intatta.
"""
import argparse, hashlib, json, os, sys
from urllib.request import urlopen

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ENDPOINTS = ["/health", "/status", "/runtime/health", "/runtime/master-loop",
             "/runtime/cognitive-report", "/memory/list", "/knowledge/stats", "/api/status"]


def get(port, path):
    try:
        with urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as r:
            return r.status, r.read()
    except Exception as exc:
        return None, str(exc).encode()


def prod_fingerprint():
    h = hashlib.sha256()
    for base in (os.path.join(ROOT, "data"), os.path.join(ROOT, "server", "data")):
        for d, _, files in sorted(os.walk(base)):
            for f in sorted(files):
                if f == "gaming_status.json":  # scritto dal launcher, non dal runtime
                    continue
                with open(os.path.join(d, f), "rb") as fh:
                    h.update(f.encode() + fh.read())
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prod", type=int, default=8000)
    ap.add_argument("--staging", type=int, default=8001)
    a = ap.parse_args()
    before = prod_fingerprint()
    ok = True
    print(f"== staging :{a.staging}")
    for path in ENDPOINTS:
        code, body = get(a.staging, path)
        good = code == 200
        ok &= good
        print(f"  {'OK ' if good else 'KO '} {path} -> {code}")
    pcode, _ = get(a.prod, "/health")
    print(f"== produzione :{a.prod} /health -> {pcode}")
    ok &= pcode == 200
    same = prod_fingerprint() == before
    print(f"== dati produzione {'invariati' if same else 'MODIFICATI'}")
    ok &= same
    print("RISULTATO:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
