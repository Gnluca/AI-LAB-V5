from PyQt6.QtWidgets import QLabel, QStatusBar

from core.control_cycle_manager import CheckResult, HealthStatus


class StatusBar(QStatusBar):
    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.context = context
        self.label = QLabel("●  Sistema in verifica...")
        self.label.setStyleSheet("color:#34d399;padding:2px 8px;")
        self.addPermanentWidget(self.label)

        ccm = getattr(context, "control_cycle", None)
        if ccm is not None:
            ccm.cycle_completed.connect(self._on_cycle_completed)
            if ccm.last_results:
                self._on_cycle_completed(ccm.last_results)

    def _on_cycle_completed(self, results: dict[str, CheckResult]) -> None:
        if not results:
            return

        errors = [r.component for r in results.values() if r.status == HealthStatus.ERROR]
        degraded = [r.component for r in results.values() if r.status == HealthStatus.DEGRADED]

        if errors:
            self.label.setText(f"●  Anomalie rilevate: {', '.join(errors)}")
            self.label.setStyleSheet("color:#f87171;padding:2px 8px;")
        elif degraded:
            self.label.setText(f"●  Sistema degradato: {', '.join(degraded)}")
            self.label.setStyleSheet("color:#fbbf24;padding:2px 8px;")
        else:
            db_res = results.get("database")
            ollama_res = results.get("ollama")
            models_count = ollama_res.details.get("models", 0) if ollama_res else 0
            db_ms = f"{db_res.latency_ms:.0f}ms" if db_res else "-"
            self.label.setText(f"●  Sistema OK · DB ({db_ms}) · Ollama ({models_count} modelli)")
            self.label.setStyleSheet("color:#34d399;padding:2px 8px;")