"""Motore di ragionamento con Ollama e fallback deterministico."""
from __future__ import annotations

import json
import os
import requests

from ai_lab_config import settings
from framework.resource_manager import resource_manager
from framework.model_selector import model_selector

ALLOWED_GOALS_STR = (
    "Audit Laboratorio, Analizza Memoria, Analizza Rete, Controllo Hardware, "
    "Monitor Node56, Verifica Servizi, Aggiorna Registry, Sincronizza Node56, "
    "Aggiorna Knowledge Base, Health Check Completo"
)


def _fallback(context):
    ctx = context or {}
    problems = ctx.get("problems", [])
    text = " ".join(problems).lower()
    goals = []
    if "node56" in text:
        goals.append({"goal": "Monitor Node56", "priority": 9})
    if "ram" in text or "memoria" in text:
        goals.append({"goal": "Analizza Memoria", "priority": 8})
    if "rete" in text or "network" in text:
        goals.append({"goal": "Analizza Rete", "priority": 7})
    if "ollama" in text or "servizi" in text:
        goals.append({"goal": "Verifica Servizi", "priority": 8})
    if not goals:
        goals.append({"goal": "Health Check Completo", "priority": 6})
        goals.append({"goal": "Audit Laboratorio", "priority": 5})
    return json.dumps({"goals": goals}, ensure_ascii=False)


def reason(context, resources=None, session=None):
    resources = resources if resources is not None else resource_manager.collect()
    model = model_selector.select(resources)
    if not model:
        return _fallback(context)

    base_ollama = os.getenv("OLLAMA_URL", settings.ollama_url).rstrip("/")
    endpoint = os.getenv(
        "AI_LAB_OLLAMA_GENERATE_URL", f"{base_ollama}/api/generate"
    )
    timeout = float(
        os.getenv("AI_LAB_OLLAMA_TIMEOUT", str(settings.ollama_generate_timeout))
    )

    ctx = context or {}
    node56_disabled = not settings.node56_enabled
    extra_rule = (
        " Node56 e' disabilitato per configurazione: NON proporre 'Monitor Node56' "
        "o 'Sincronizza Node56' a meno che non ci siano problemi attivi."
        if node56_disabled and not ctx.get("problems")
        else ""
    )

    prompt = (
        "Sei il Cognitive Core AI-LAB. Analizza il contesto e rispondi SOLO JSON nel formato "
        '{"goals":[{"goal":"Audit Laboratorio","priority":5}]}. '
        f"Goal consentiti: {ALLOWED_GOALS_STR}. Priorita intera 1-10.{extra_rule}\n"
        "CONTESTO:\n"
        + json.dumps(ctx, ensure_ascii=False, indent=2)
    )

    http = session or requests
    try:
        response = http.post(
            endpoint,
            json={"model": model, "prompt": prompt, "stream": False},
            timeout=timeout,
        )
        response.raise_for_status()
        data = response.json()
        answer = data.get("response") if isinstance(data, dict) else None
        return answer if isinstance(answer, str) and answer.strip() else _fallback(ctx)
    except (requests.RequestException, ValueError, TypeError):
        return _fallback(ctx)
