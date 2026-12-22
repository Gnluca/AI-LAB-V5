"""Live node status: a node is ONLINE only if its root endpoint returns a valid AI-LAB identity."""
import os

import requests

NODES = {
    "NODE41": os.getenv("AI_LAB_PRIMARY_URL", "http://192.168.1.41:8000"),
    "NODE56": os.getenv("AI_LAB_NODE56_URL", "http://192.168.1.56:8000"),
}
TIMEOUT = float(os.getenv("AI_LAB_NODE_TIMEOUT", "3"))


def check_node(name: str, url: str) -> dict:
    try:
        response = requests.get(url.rstrip("/") + "/", headers={"Accept": "application/json"},
                                timeout=TIMEOUT, allow_redirects=False)
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        return {"node": name, "status": "OFFLINE", "error": type(exc).__name__}
    ok = (response.status_code == 200 and isinstance(data, dict) and data.get("service") == "AI-LAB"
          and data.get("status") == "online" and str(data.get("node_id", "")).upper() == name)
    return {"node": name, "status": "ONLINE" if ok else "UNVERIFIED", "info": data if ok else None}


def network_status() -> dict:
    return {name: check_node(name, url)["status"] for name, url in NODES.items()}


if __name__ == "__main__":
    print("\nNETWORK STATUS\n" + "-" * 30)
    for node, status in network_status().items():
        print(f"{node:<10} {status}")
