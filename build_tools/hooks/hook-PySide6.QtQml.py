"""WebEngine links QtQml but the application loads no QML import trees."""
from PyInstaller.utils.hooks.qt import add_qt6_dependencies

hiddenimports, binaries, datas = add_qt6_dependencies(__file__)

# QML profilers can pull in Quick 3D even when no QML is loaded.
binaries = [(src, dst) for src, dst in binaries if "qmltooling" not in dst]
