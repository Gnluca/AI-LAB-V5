"""Costruzione del contesto cognitivo a partire dall'osservazione del sistema."""
from __future__ import annotations


def build_context(observation):
    observation = observation or {}
    context = {"status": "healthy", "problems": [], "recommendations": []}

    def number(section, key):
        try:
            return float((observation.get(section) or {}).get(key, 0))
        except (TypeError, ValueError):
            return 0.0

    cpu, ram = number("cpu", "usage"), number("memory", "usage")
    if cpu > 85:
        context["status"] = "warning"
        context["problems"].append(f"CPU elevata ({cpu:g}%)")
    if ram > 85:
        context["status"] = "warning"
        context["problems"].append(f"RAM elevata ({ram:g}%)")

    if (observation.get("ollama") or {}).get("status") != "online":
        context["status"] = "critical"
        context["problems"].append("Ollama offline")

    node56_status = observation.get("node56")
    if node56_status not in ("online", "disabled"):
        if context["status"] == "healthy":
            context["status"] = "warning"
        context["problems"].append("Node56 offline")

    if not context["problems"]:
        if node56_status == "disabled":
            context["recommendations"].append("Sistema stabile (Node56 disabilitato)")
        else:
            context["recommendations"].append("Sistema stabile")

    return context
