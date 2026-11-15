from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel, QGridLayout, QFrame

class DashboardView(QWidget):
    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.context = context
        layout = QVBoxLayout(self)
        title = QLabel("AI-LAB Studio")
        title.setStyleSheet("font-size: 19pt; font-weight: 700;")
        layout.addWidget(title)
        subtitle = QLabel("Panoramica del workspace locale")
        subtitle.setStyleSheet("color: #8b98a9;")
        layout.addWidget(subtitle)
        grid = QGridLayout()
        stats = [
            ("Progetti", str(len(context.projects.list_all()))),
            ("Conversazioni", str(len(context.conversations.list_for_project(context.default_project.id)))),
            ("Messaggi", str(len(context.messages.list_for_conversation(context.default_conversation.id)))),
            ("Progetto attivo", context.default_project.name),
        ]
        for index, (name, value) in enumerate(stats):
            card = QFrame()
            card.setObjectName("metricCard")
            box = QVBoxLayout(card)
            name_label = QLabel(name.upper())
            name_label.setStyleSheet("color:#8b98a9;font-size:8pt;font-weight:600;")
            value_label = QLabel(value)
            value_label.setStyleSheet("font-size:18pt;font-weight:700;")
            box.addWidget(name_label)
            box.addWidget(value_label)
            grid.addWidget(card, index // 2, index % 2)
        layout.addLayout(grid)
        layout.addStretch(1)
