from PyQt6.QtCore import QObject, pyqtSignal


class EventBus(QObject):
    message_created = pyqtSignal(object)
    ollama_status_changed = pyqtSignal(bool, str)
    artifact_created = pyqtSignal(object)
    health_status_changed = pyqtSignal(object)