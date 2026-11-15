"""Servizio client HTTP per l'interazione con Ollama.

Gestisce la comunicazione con le API di Ollama (``GET /api/tags`` per l'elenco
dei modelli e ``POST /api/chat`` per la generazione in streaming delle risposte),
gestendo timeout, errori di connessione e sollevando eccezioni tipizzate.
"""

from __future__ import annotations

import json
from typing import Any, Dict, Generator, List, Optional
import requests


class OllamaError(RuntimeError):
    """Eccezione personalizzata per errori legati alle chiamate API di Ollama."""
    pass


class OllamaService:
    """Client per la comunicazione con il server locale o remoto di Ollama."""

    def __init__(self, base_url: str = "http://localhost:11434", timeout: int = 180) -> None:
        self.base_url = (base_url or "http://localhost:11434").rstrip("/")
        self.timeout = timeout

    def list_models(self) -> List[str]:
        """Interroga l'endpoint /api/tags di Ollama e restituisce l'elenco dei modelli disponibili."""
        endpoint = f"{self.base_url}/api/tags"
        try:
            response = requests.get(endpoint, timeout=min(self.timeout, 10))
            response.raise_for_status()
            payload = response.json()
            models = payload.get("models", [])
            return [str(item.get("name", "")) for item in models if item.get("name")]
        except requests.Timeout as exc:
            raise OllamaError(f"Timeout durante il recupero dei modelli da Ollama ({self.base_url}): {exc}") from exc
        except requests.ConnectionError as exc:
            raise OllamaError(f"Connessione a Ollama fallita su {self.base_url}: {exc}") from exc
        except requests.HTTPError as exc:
            detail = exc.response.text[:300] if exc.response is not None else str(exc)
            raise OllamaError(f"Errore HTTP da Ollama ({exc.response.status_code if exc.response else 'N/D'}): {detail}") from exc
        except requests.RequestException as exc:
            raise OllamaError(f"Errore di rete durante la comunicazione con Ollama: {exc}") from exc
        except (ValueError, AttributeError) as exc:
            raise OllamaError(f"Formato di risposta non valido da Ollama: {exc}") from exc

    def chat_stream(
        self,
        model: str,
        messages: List[Dict[str, str]],
        options: Optional[Dict[str, Any]] = None,
    ) -> Generator[str, None, None]:
        """
        Invia una richiesta di chat in streaming all'endpoint /api/chat di Ollama
        e genera i singoli frammenti di testo man mano che vengono ricevuti.
        """
        if not model or not model.strip():
            raise OllamaError("Seleziona un modello Ollama valido prima di avviare la generazione.")
        if not messages:
            raise OllamaError("La lista dei messaggi per la chat non può essere vuota.")

        endpoint = f"{self.base_url}/api/chat"
        payload: Dict[str, Any] = {
            "model": model.strip(),
            "messages": messages,
            "stream": True,
        }
        if options:
            payload["options"] = options

        try:
            with requests.post(
                endpoint,
                json=payload,
                stream=True,
                timeout=(10, self.timeout),
            ) as response:
                response.raise_for_status()
                for line in response.iter_lines(decode_unicode=True):
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                    except json.JSONDecodeError as exc:
                        raise OllamaError(f"Ricevuto chunk JSON non valido da Ollama: {exc}") from exc

                    if item.get("error"):
                        raise OllamaError(str(item["error"]))

                    message = item.get("message") or {}
                    content = message.get("content", "")
                    if content:
                        yield content

                    if item.get("done", False):
                        break

        except requests.Timeout as exc:
            raise OllamaError(f"Timeout durante la generazione con Ollama ({self.timeout}s): {exc}") from exc
        except requests.ConnectionError as exc:
            raise OllamaError(f"Impossibile connettersi al server Ollama ({self.base_url}): {exc}") from exc
        except requests.HTTPError as exc:
            detail = exc.response.text[:500] if exc.response is not None else str(exc)
            raise OllamaError(f"Errore HTTP Ollama ({exc.response.status_code if exc.response else 'N/D'}): {detail}") from exc
        except requests.RequestException as exc:
            raise OllamaError(f"Errore di rete durante la chat con Ollama: {exc}") from exc
