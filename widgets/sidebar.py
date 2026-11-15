from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QPushButton, QLabel, QFrame

class Sidebar(QWidget):
    navigation_requested = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(220)
        self.setStyleSheet("background:#0b1220;border-right:1px solid #273244;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 22, 14, 14)
        brand = QLabel("AI-LAB")
        brand.setStyleSheet("font-size:16pt;font-weight:800;color:#60a5fa;padding:8px;")
        layout.addWidget(brand)
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setStyleSheet("color:#273244;")
        layout.addWidget(divider)
        for name in ("Dashboard", "AI Console", "Artifacts"):
            button = QPushButton(name)
            button.setStyleSheet("text-align:left;background:transparent;padding:12px;color:#d1d5db;")
            button.clicked.connect(lambda checked=False, page=name: self.navigation_requested.emit(page))
            layout.addWidget(button)
        layout.addStretch(1)
        footer = QLabel("LOCAL WORKSPACE")
        footer.setStyleSheet("font-size:8pt;color:#64748b;padding:8px;")
        layout.addWidget(footer)
