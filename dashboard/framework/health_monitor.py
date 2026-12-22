import json
import psutil
import requests
from pathlib import Path
from datetime import datetime

from ai_lab_config import settings

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_FILE = BASE_DIR / "data" / "health_status.json"


def check_ollama():
    try:
        r = requests.get(
            f"{settings.ollama_url}/api/tags",
            timeout=3
        )

        if r.status_code == 200:
            return "online"

    except Exception:
        pass

    return "offline"


def check_node56():
    try:
        r = requests.get(
            settings.node56_url + "/",
            headers={"Accept": "application/json"},
            timeout=3
        )

        if r.status_code == 200 and r.json().get("status") == "online":
            return "online"

    except Exception:
        pass

    return "offline"


def build_health_report():

    report = {
        "timestamp": datetime.now().isoformat(),
        "fastapi": "online",
        "ollama": check_ollama(),
        "node41": "online",
        "node56": check_node56(),
        "cpu": round(psutil.cpu_percent(), 1),
        "ram": round(psutil.virtual_memory().percent, 1),
        "disk": round(psutil.disk_usage(BASE_DIR.anchor or str(BASE_DIR)).percent, 1)
    }

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8"
    ) as f:
        json.dump(
            report,
            f,
            indent=2
        )

    return report


if __name__ == "__main__":

    result = build_health_report()

    print(
        json.dumps(
            result,
            indent=2
        )
    )