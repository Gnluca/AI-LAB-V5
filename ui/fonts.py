"""Gestione centralizzata dei font (fix del warning ``QFont::setPointSize: Point size <= 0 (-1)``).

Qt segnala ``QFont::setPointSize: Point size <= 0 (-1)`` quando un font definito in pixel
(``pointSize() == -1``) viene riassegnato tramite ``setPointSize(font.pointSize())``. I font in pixel
nascono dagli stylesheet con ``font-size:NNpx``. La correzione adottata è doppia:

1. un font applicativo con dimensione in punti valida, impostato prima di creare i widget;
2. stylesheet con unità ``pt`` al posto di ``px`` per ogni ``font-size``.
"""

from __future__ import annotations

from PyQt6.QtGui import QFont, QFontDatabase
from PyQt6.QtWidgets import QApplication, QWidget

DEFAULT_FAMILY = "Segoe UI"
FALLBACK_FAMILIES = ("Segoe UI", "Helvetica Neue", "Ubuntu", "DejaVu Sans", "Arial")
DEFAULT_POINT_SIZE = 10.0


def ensure_valid_point_size(font: QFont, fallback: float = DEFAULT_POINT_SIZE) -> QFont:
    """Restituisce una copia del font con dimensione in punti > 0."""
    fixed = QFont(font)
    if fixed.pointSizeF() <= 0:
        fixed.setPointSizeF(float(fallback))
    return fixed


def apply_application_font(app: QApplication, point_size: float = DEFAULT_POINT_SIZE) -> QFont:
    """Imposta il font globale con famiglia disponibile e dimensione in punti valida."""
    available = set(QFontDatabase.families())
    font = QFont(app.font())
    for family in FALLBACK_FAMILIES:
        if family in available:
            font.setFamily(family)
            break
    font.setPointSizeF(float(point_size) if point_size and point_size > 0 else DEFAULT_POINT_SIZE)
    app.setFont(font)
    return font


def sanitize_widget_font(widget: QWidget, fallback: float = DEFAULT_POINT_SIZE) -> None:
    """Applica al widget un font con dimensione in punti valida, se quello corrente non lo è."""
    if widget.font().pointSizeF() <= 0:
        widget.setFont(ensure_valid_point_size(widget.font(), fallback))
