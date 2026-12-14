"""Test di base (Python 3.12+) per verificare i package inizialmente vuoti e l'ambiente."""

from __future__ import annotations

import importlib
import logging
import sys
from pathlib import Path

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(name)s | %(message)s")

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_python_version_312_plus() -> None:
    """Verifica che l'interprete Python sia almeno 3.12."""
    assert sys.version_info >= (3, 12), f"Richiesto Python 3.12+, rilevato {sys.version}"
    logger.info("Versione Python verificata: %s", sys.version.split()[0])


def test_package_imports() -> None:
    """Verifica che i package con __init__.py a 0 byte siano importabili senza errori."""
    packages = ["core", "services", "ui", "widgets"]
    for pkg in packages:
        try:
            module = importlib.import_module(pkg)
            assert module is not None
            logger.info("Package importato correttamente: %s", pkg)
        except Exception as exc:
            logger.error("Errore importando il package '%s': %s", pkg, exc)
            raise


if __name__ == "__main__":
    test_python_version_312_plus()
    test_package_imports()
    print("Smoke test completati con successo.")