from __future__ import annotations

from pathlib import Path


class ConfigValidator:
    """Verifica la presenza delle cartelle/moduli richiesti dal Control Center."""

    # Elenco allineato alla struttura reale del repository (le vecchie voci
    # "src/rag" e "config" non esistono: il RAG vive in core/rag_service.py).
    REQUIRED = [
        "src",
        "src/control_center",
        "src/memory",
        "core",
        "providers",
        "storage",
    ]
    OPTIONAL = ["logs", "data"]

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def validate(self) -> dict[str, bool]:
        return {item: (self.root / item).exists() for item in self.REQUIRED + self.OPTIONAL}

    def missing_required(self) -> list[str]:
        results = self.validate()
        return [item for item in self.REQUIRED if not results[item]]

    def is_valid(self) -> bool:
        return not self.missing_required()
