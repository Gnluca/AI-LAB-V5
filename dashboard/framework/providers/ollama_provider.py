import os
import subprocess
import requests

from ai_lab_config import settings


class OllamaProvider:

    def collect(self):

        try:
            response = requests.get(f"{os.getenv('OLLAMA_URL', settings.ollama_url)}/api/tags", timeout=settings.ollama_timeout)
            response.raise_for_status()
            payload = response.json()
            models = [item.get("name") for item in payload.get("models", []) if item.get("name")]

            return {
                "resource": "ollama",
                "models": models,
                "status": "online"
            }

        except (OSError, ValueError, requests.RequestException) as e:

            return {
                "resource": "ollama",
                "models": [],
                "status": "offline",
                "error": str(e)
            }


ollama_provider = OllamaProvider()