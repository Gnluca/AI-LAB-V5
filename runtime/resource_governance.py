"""Central execution guard for cognitive and worker operations."""
from __future__ import annotations

import os

try:
    import psutil
except ImportError:
    psutil = None

from runtime.gaming_detector import GamingDetector


class ExecutionRefused(RuntimeError):
    pass


def execution_guard(reason_prefix="Execution refused") -> dict:
    gaming = GamingDetector().detect()
    if gaming.active:
        raise ExecutionRefused(
            f"{reason_prefix}: game detected ({gaming.process})"
        )
    if gaming.uncertain:
        raise ExecutionRefused(
            f"{reason_prefix}: gaming status uncertain"
        )

    if psutil is not None:
        try:
            cpu = float(psutil.cpu_percent(interval=None))
            ram = float(psutil.virtual_memory().percent)
        except (OSError, AttributeError, TypeError, ValueError):
            raise ExecutionRefused(
                f"{reason_prefix}: resource status uncertain"
            )
        if cpu >= 95.0 or ram >= 95.0:
            raise ExecutionRefused(
                f"{reason_prefix}: unsafe resources (CPU {cpu:.1f}%, RAM {ram:.1f}%)"
            )
        return {"cpu": cpu, "ram": ram}

    raise ExecutionRefused(
        f"{reason_prefix}: resource status unavailable"
    )
