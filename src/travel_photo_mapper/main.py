import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from travel_photo_mapper.app_info import APP_AUTHOR, APP_NAME, APP_VERSION, ORGANIZATION_NAME
from travel_photo_mapper.ui.splash import show_splash


def main(*, boot_splash=None):
    # WebEngine is imported after QApplication so the first frame can be shown earlier.
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setProperty("author", APP_AUTHOR)
    app.setOrganizationName(ORGANIZATION_NAME)
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    icon_path = bundle_root / "assets" / "travel_photo_mapper.png"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    splash = boot_splash if boot_splash is not None else show_splash(app, bundle_root / "assets" / "splash.svg")
    try:
        from travel_photo_mapper.ui.main_window import MainWindow

        window = MainWindow()
        window.show()
        # Flush the first frame before removing either type of splash.
        app.processEvents()
    finally:
        splash.close()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
