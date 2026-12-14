from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QVBoxLayout,
)

from travel_photo_mapper.i18n import tr
from travel_photo_mapper.ui.trip_cards import TripCovers, paint_cover
from travel_photo_mapper.services.saved_trip_service import SavedTrip, SavedTripService


class SavedTripsDialog(QDialog):
    def __init__(self, service: SavedTripService, parent=None):
        super().__init__(parent)
        self.service = service
        self.selected_trip: SavedTrip | None = None
        self.setWindowTitle(tr("trips.title"))
        self.resize(680, 490)
        self.covers = TripCovers(self)
        self.covers.ready.connect(self._set_cover)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)
        title = QLabel(tr("trips.title"))
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        layout.addWidget(QLabel(tr("trips.description")))
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("trips.search"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        layout.addWidget(self.search)
        self.trip_list = QListWidget()
        self.trip_list.setIconSize(QSize(94, 60))
        self.trip_list.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.trip_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.trip_list.setSpacing(3)
        self.trip_list.itemDoubleClicked.connect(lambda _item: self._open())
        layout.addWidget(self.trip_list)
        self.empty_label = QLabel(tr("trips.empty"))
        self.empty_label.setWordWrap(True)
        layout.addWidget(self.empty_label)
        buttons = QHBoxLayout()
        self.open_button = QPushButton(tr("trips.open"))
        self.open_button.setObjectName("openButton")
        self.open_button.setDefault(True)
        self.open_button.clicked.connect(self._open)
        self.rename_button = QPushButton(tr("trips.rename"))
        self.rename_button.clicked.connect(self._rename)
        self.delete_button = QPushButton(tr("trips.remove"))
        self.delete_button.clicked.connect(self._remove)
        close_button = QPushButton(tr("common.close"))
        close_button.clicked.connect(self.reject)
        for button in (self.open_button, self.rename_button, self.delete_button):
            buttons.addWidget(button)
        buttons.addStretch()
        buttons.addWidget(close_button)
        layout.addLayout(buttons)
        self.refresh()

    def refresh(self):
        previous = self._current()
        self.trip_list.clear()
        trips = self.service.list_trips()
        for row, trip in enumerate(trips):
            item = QListWidgetItem(f"{trip.name}\n{trip.folder}")
            item.setSizeHint(QSize(0, 74))
            item.setData(Qt.ItemDataRole.UserRole, trip)
            item.setToolTip(str(trip.folder))
            self.trip_list.addItem(item)
            self._set_cover(row, QPixmap())
            if previous and trip.id == previous.id:
                self.trip_list.setCurrentRow(row)
        self.covers.load(trips, (240, 180))
        self._filter(self.search.text())

    def _set_cover(self, row, image):
        pixmap = QPixmap(188, 120)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        paint_cover(painter, QRectF(pixmap.rect()), image, 18)
        painter.end()
        pixmap.setDevicePixelRatio(2)
        self.trip_list.item(row).setIcon(QIcon(pixmap))

    def _filter(self, value):
        query = value.strip().casefold()
        first = -1
        for row in range(self.trip_list.count()):
            item = self.trip_list.item(row)
            match = query in item.text().casefold()
            item.setHidden(not match)
            if match and first == -1:
                first = row
        current = self.trip_list.currentItem()
        if not current or current.isHidden():
            self.trip_list.setCurrentRow(first)
        self.empty_label.setText(tr("trips.no_results" if self.trip_list.count() else "trips.empty"))
        self.empty_label.setVisible(first == -1)
        for button in (self.open_button, self.rename_button, self.delete_button):
            button.setEnabled(first != -1)

    def _current(self):
        item = self.trip_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _open(self):
        self.selected_trip = self._current()
        if self.selected_trip:
            self.accept()

    def _rename(self):
        trip = self._current()
        if not trip:
            return
        name, accepted = QInputDialog.getText(self, tr("trips.rename"), tr("trips.name"), text=trip.name)
        if accepted and name.strip():
            try:
                self.service.save(name, trip.folder, trip.state, trip.id)
                self.refresh()
            except Exception as exc:
                QMessageBox.critical(self, tr("dialog.error"), str(exc))

    def _remove(self):
        trip = self._current()
        if not trip:
            return
        if QMessageBox.question(self, tr("trips.remove"), tr("trips.remove_confirm", name=trip.name)) != QMessageBox.StandardButton.Yes:
            return
        try:
            self.service.delete(trip.id)
            self.refresh()
        except Exception as exc:
            QMessageBox.critical(self, tr("dialog.error"), str(exc))
