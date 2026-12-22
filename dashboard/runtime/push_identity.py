"""Push Node41's identity to Node56 (POST /sync/identity). Run on Node41."""
import os

import requests

TARGET = os.getenv("AI_LAB_NODE56_URL", "http://192.168.1.56:8000").rstrip("/")
TOKEN = os.getenv("AI_LAB_NODE_TOKEN", "")

identity = {
    "node": "NODE41",
    "role": "PRIMARY",
    "framework": "AI-LAB " + os.getenv("AI_LAB_VERSION", "7.2.0"),
    "runtime": "ONLINE",
    "ip": os.getenv("AI_LAB_PRIMARY_IP", "192.168.1.41"),
}

if __name__ == "__main__":
    headers = {"X-AI-LAB-Token": TOKEN} if TOKEN else {}
    try:
        response = requests.post(f"{TARGET}/sync/identity", json=identity, headers=headers, timeout=10)
        response.raise_for_status()
        print(response.json())
    except (requests.RequestException, ValueError) as exc:
        print(f"Node56 non raggiungibile o risposta non valida ({TARGET}): {exc}")
        raise SystemExit(1)
