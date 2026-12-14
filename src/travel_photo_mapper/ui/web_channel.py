"""Load Qt's own JavaScript client from its bundled resource before page scripts."""
from PySide6.QtCore import QFile, QIODevice
from PySide6.QtWebChannel import QWebChannel


def attach_channel(page, bridge, name, document):
    channel = QWebChannel(page)
    channel.registerObject(name, bridge)
    page.setWebChannel(channel)
    client = QFile(":/qtwebchannel/qwebchannel.js")
    if not client.open(QIODevice.OpenModeFlag.ReadOnly):
        raise RuntimeError(client.errorString())
    script = bytes(client.readAll()).decode("utf-8")
    client.close()
    # Local qrc URLs are not always accessible to WebEngine data documents.
    page.setHtml(document.replace("/* QT_WEB_CHANNEL */", script, 1))
    return channel
