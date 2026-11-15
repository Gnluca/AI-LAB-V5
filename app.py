import sys
from PySide6.QtWidgets import QApplication

from core.app_context import AppContext
from ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    context = AppContext()
    window = MainWindow(context=context)
    window.show()
    exit_code = app.exec()
    context.close()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
