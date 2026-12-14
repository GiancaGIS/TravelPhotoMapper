"""Desktop entry point and offline smoke check for the packaged app."""
from pathlib import Path
import sys
import shutil

from travel_photo_mapper.app_info import APP_AUTHOR, APP_NAME, APP_VERSION


def smoke_test():
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    from travel_photo_mapper.models.photo import PhotoInfo
    from travel_photo_mapper.ui.album_view import AlbumView
    from travel_photo_mapper.services.map_credentials import native_keyring

    # Load the platform backend without touching any user credentials.
    native_keyring()
    if sys.platform == "linux":
        import secretstorage
        import jeepney
    elif sys.platform == "win32":
        from win32ctypes.pywin32 import win32cred

    from PySide6.QtWebEngineCore import qWebEngineChromiumSecurityPatchVersion
    import pillow_heif

    info = pillow_heif.libheif_info()
    if info["HEIF"] or "libde265" not in info["decoders"]:
        raise RuntimeError("Unexpected HEIF codec")
    if int(qWebEngineChromiumSecurityPatchVersion().split(".")[0]) < 156:
        raise RuntimeError("Outdated WebEngine security patch level")
    app = QApplication([APP_NAME])
    icon = Path(sys._MEIPASS) / "assets" / "travel_photo_mapper.png"
    if QIcon(str(icon)).pixmap(32, 32).isNull():
        raise RuntimeError("Missing application icon")
    view = AlbumView(None)
    view.resize(960, 600)
    view.show()
    view.display("Test", [PhotoInfo(icon, icon.name)], [0], False)

    def visit():
        view.page().runJavaScript(
            "Boolean(document.querySelector('.pic img')?.naturalWidth)", 0,
            lambda ready: app.exit(0) if ready else None,
        )

    timer = QTimer()
    timer.timeout.connect(visit)
    timer.start(200)
    QTimer.singleShot(30000, lambda: app.exit(1))
    result = app.exec()
    view.close()
    if not result:
        print(f"{APP_NAME} {APP_VERSION} | {APP_AUTHOR}")
    sys.exit(result)


if __name__ == "__main__":
    boot_splash = None
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        import pyi_splash

        if pyi_splash.is_alive():
            boot_splash = pyi_splash
            if sys.argv[1:] in (["--version"], ["--smoke-test"]) or (len(sys.argv) == 3 and sys.argv[1] == "--licenses"):
                boot_splash.close()
    if sys.argv[1:] == ["--smoke-test"]:
        smoke_test()
    elif len(sys.argv) == 3 and sys.argv[1] == "--licenses":
        # Extract the embedded notices without opening the GUI or overwriting files.
        shutil.copytree(Path(sys._MEIPASS) / "notices", Path(sys.argv[2]))
    elif sys.argv[1:] == ["--version"]:
        print(f"{APP_NAME} {APP_VERSION} | {APP_AUTHOR}")
    else:
        from travel_photo_mapper.main import main

        main(boot_splash=boot_splash)
