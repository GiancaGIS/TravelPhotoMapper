"""Desktop basemap selection and OS-backed API credentials."""
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QLineEdit, QMenu, QToolButton, QVBoxLayout,
)

from travel_photo_mapper.i18n import tr
from travel_photo_mapper.services.basemap_service import STYLES
from travel_photo_mapper.services.map_credentials import MapCredentials


def provider(style):
    return "esri" if style not in ("osm", "google") else style


class KeyDialog(QDialog):
    def __init__(self, keys, parent, focus=None, unavailable=False):
        super().__init__(parent)
        self.setWindowTitle(tr("map.keys"))
        self.setMinimumWidth(425)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        self.fields = {}
        for name in ("google", "esri"):
            label = QLabel("Google Maps · Map Tiles API" if name == "google" else "Esri · ArcGIS")
            label.setObjectName("sectionTitle")
            layout.addWidget(label)
            field = QLineEdit()
            field.setEchoMode(QLineEdit.EchoMode.Password)
            field.setClearButtonEnabled(True)
            field.setText(keys.get(name, ""))
            field.setPlaceholderText(tr("map.paste"))
            field.setAccessibleName(label.text())
            label.setBuddy(field)
            self.fields[name] = field
            layout.addWidget(field)
        note = QLabel(tr("map.unavailable" if unavailable else "map.keyring"))
        note.setWordWrap(True)
        note.setObjectName("subtle")
        layout.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("toolbar.cancel"))
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("map.apply"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        if focus:
            self.fields[focus].setFocus()
            apply = buttons.button(QDialogButtonBox.StandardButton.Ok)
            apply.setEnabled(False)
            self.fields[focus].textChanged.connect(lambda text: apply.setEnabled(bool(text.strip())))


class BasemapButton(QToolButton):
    def __init__(self, service, parent):
        super().__init__(parent)
        self.service = service
        self.keys = {}
        self.credentials = MapCredentials()
        self._unsaved = set()
        self.style_id = "osm"
        self.loading = False
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self)
        self.setMenu(menu)
        self.actions_by_style = {}
        for style in STYLES:
            if style in ("google", "streets"):
                menu.addSeparator()
            action = menu.addAction("")
            action.setCheckable(True)
            action.triggered.connect(lambda checked, name=style: self.choose(name))
            self.actions_by_style[style] = action
        menu.addSeparator()
        self.edit_action = menu.addAction("", self.edit_keys)
        if service is not None:
            service.ready.connect(self._ready)
            service.failed.connect(self._failed)
        else:
            self.setEnabled(False)
        self.retranslate()

    def retranslate(self):
        for style, action in self.actions_by_style.items():
            action.setText(tr("map." + style))
            action.setChecked(style == self.style_id)
        self.edit_action.setText(tr("map.keys") + "…")
        self.setToolTip(tr("map.basemap"))
        self.setAccessibleName(tr("map.basemap"))
        self.setText(tr("map." + self.style_id) + (" …" if self.loading else " ▾"))

    def _ready(self, generation, style, text):
        self.style_id = style
        self.loading = False
        self.retranslate()

    def _failed(self, reason):
        self.window().statusBar().showMessage(tr("map.error." + reason), 12000)

    def _load(self, name):
        if name not in self.keys:
            value = self.credentials.read(name)
            if value is not None:
                self.keys[name] = value

    def choose(self, style):
        self.retranslate()
        name = provider(style)
        if name != "osm":
            self._load(name)
            if not self.keys.get(name) and not self.edit_keys(focus=name):
                return
        self.style_id = style
        self.loading = style != "osm"
        self.retranslate()
        self.service.select(style, self.keys.get(provider(style), ""))

    def reset(self):
        self.keys.clear()
        self._unsaved.clear()
        if self.service is not None and self.style_id != "osm":
            self.service.stop()

    def edit_keys(self, *, focus=None):
        for name in ("google", "esri"):
            if name != focus:
                self._load(name)
        unavailable = len(self.keys) < 2 or bool(self._unsaved)
        dialog = KeyDialog(self.keys, self, focus, unavailable)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return False
            updated = {name: field.text().strip() for name, field in dialog.fields.items()}
            current = provider(self.style_id)
            changed = self.keys.get(current) != updated.get(current)
            for name, value in updated.items():
                if value == self.keys.get(name, "") and name not in self._unsaved:
                    continue
                self.keys[name] = value
                if self.credentials.save(name, value):
                    self._unsaved.discard(name)
                else:
                    self._unsaved.add(name)
            if self._unsaved:
                self.window().statusBar().showMessage(tr("map.save_failed"), 15000)
            if not focus and self.style_id != "osm" and changed:
                self.choose(self.style_id if updated[current] else "osm")
            return True
        finally:
            for field in dialog.fields.values():
                field.clear()
            dialog.deleteLater()
