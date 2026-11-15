from PyQt6.QtWidgets import QStatusBar, QLabel

class StatusBar(QStatusBar):
    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.context = context
        self.label = QLabel("●  Database SQLite pronto")
        self.label.setStyleSheet("color:#34d399;padding:2px 8px;")
        self.addPermanentWidget(self.label)
