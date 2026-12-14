"""Keep Qt's native desktop input methods without the QML virtual keyboard."""
from PyInstaller.utils.hooks.qt import add_qt6_dependencies

hiddenimports, binaries, datas = add_qt6_dependencies(__file__)
binaries = [(src, dst) for src, dst in binaries if "virtualkeyboard" not in src.lower()]
