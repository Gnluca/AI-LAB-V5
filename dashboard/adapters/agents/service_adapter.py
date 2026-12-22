from datetime import datetime
import requests

from ai_lab_config import settings


class ServiceAdapter:

    def run(self, task):

        services = {
            "api": False,
            "ollama": False
        }

        try:

            r = requests.get(
                f"http://127.0.0.1:{settings.port}/health",
                timeout=3
            )

            services["api"] = (
                r.status_code == 200
            )

        except Exception:
            pass

        try:

            r = requests.get(
                f"{settings.ollama_url}/api/tags",
                timeout=3
            )

            services["ollama"] = (
                r.status_code == 200
            )

        except Exception:
            pass

        return {
            "task": task,
            "status": "completed",
            "timestamp": datetime.utcnow().isoformat(),
            "services": services
        }


service_adapter = ServiceAdapter()