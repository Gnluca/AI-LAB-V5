"""Finestra principale di AI-LAB Studio.

Gestisce il layout complessivo dell'applicazione basato su PyQt6, con una barra
laterale (Sidebar) per la navigazione tra le viste (Dashboard, AI Console, Artifacts),
una barra di stato (StatusBar) e lo stack delle viste collegate all'AppContext.
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QMainWindow, QStackedWidget, QWidget

from ui.ai_console_view import AIConsoleView
from ui.artifacts_view import ArtifactsView
from ui.dashboard_view import DashboardView
from widgets.sidebar import Sidebar
from widgets.status_bar import StatusBar

# Foglio di stile principale (stile scuro coerente, dimensioni in "pt" per evitare warning sui font)
STYLESHEET = """
    QMainWindow, QWidget {
        background: #111827;
        color: #e5e7eb;
        font-size: 10pt;
    }
    QFrame#metricCard {
        background: #1f2937;
        border: 1px solid #374151;
        border-radius: 10px;
    }
    QPushButton {
        background: #2563eb;
        color: white;
        border: 0;
        border-radius: 6px;
        padding: 9px 14px;
    }
    QPushButton:hover {
        background: #1d4ed8;
    }
    QPushButton:disabled {
        background: #4b5563;
    }
    QLineEdit, QTextEdit, QComboBox, QListWidget {
        background: #0b1220;
        border: 1px solid #374151;
        border-radius: 6px;
        padding: 8px;
        color: #e5e7eb;
    }
"""


class MainWindow(QMainWindow):
    """Finestra principale che coordina la navigazione e il ciclo di vita dell'applicazione."""

    def __init__(self, context: Any) -> None:
        super().__init__()
        self.context = context
        self.setWindowTitle("AI-LAB Studio")
        self.resize(1320, 850)
        self.setMinimumSize(950, 620)

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.sidebar = Sidebar()
        self.stack = QStackedWidget()

        # Inizializzazione delle viste principali collegate all'AppContext
        self.views = {
            "Dashboard": DashboardView(context),
            "AI Console": AIConsoleView(context),
            "Artifacts": ArtifactsView(context),
        }

        for view in self.views.values():
            self.stack.addWidget(view)

        layout.addWidget(self.sidebar)
        layout.addWidget(self.stack, 1)

        self.setCentralWidget(central)
        self.setStatusBar(StatusBar(context))

        self.sidebar.navigation_requested.connect(self.navigate)
        self.navigate("Dashboard")
        self.setStyleSheet(STYLESHEET)

    def navigate(self, name: str) -> None:
        """Cambia la vista attiva nello stack e aggiorna il titolo della finestra."""
        if name in self.views:
            self.stack.setCurrentWidget(self.views[name])
            self.setWindowTitle(f"AI-LAB Studio · {name}")

    def closeEvent(self, event: Any) -> None:
        """Garantisce la chiusura pulita di AppContext, database e worker in background."""
        if hasattr(self.context, "close"):
            self.context.close()
        super().closeEvent(event)
