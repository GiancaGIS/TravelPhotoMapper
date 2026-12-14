from __future__ import annotations

from collections import Counter
from datetime import timedelta

from PySide6.QtCore import Qt, QSize, Signal
from PySide6.QtGui import QColor, QPainter, QPolygonF, QPen, QPainterPath, QPixmapCache
from PySide6.QtCore import QPointF, QRect
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QFrame,
    QGridLayout, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton,
    QScrollArea, QVBoxLayout, QWidget, QStyledItemDelegate, QStyle,
)

from travel_photo_mapper.i18n import tr
from travel_photo_mapper.ui.trip_cards import TripCard, TripCovers
from travel_photo_mapper.services.trip_service import haversine_km


def label(text, style="subtle"):
    widget = QLabel()
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(style)
    widget.setText(str(text))
    return widget


class Landscape(QFrame):
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#134547"))
        painter.drawRoundedRect(self.rect().toRectF(), 16, 16)
        clip = QPainterPath()
        clip.addRoundedRect(self.rect().toRectF(), 16, 16)
        painter.setClipPath(clip)
        painter.translate(self.width(), self.height())
        painter.scale(self.height()/200, self.height()/200)
        painter.setBrush(QColor("#ffd35a"))
        painter.drawEllipse(-184, -170, 88, 88)
        for color, peaks in [
            ("#31837d", [(-550,0),(-349,-111),(-278,-72),(-225,-127),(-103,-60),(0,-130)]),
            ("#226663", [(-615,0),(-407,-78),(-300,-34),(-195,-95),(-84,-44),(0,-72)]),
            ("#103d40", [(-520,0),(-372,-32),(-231,-16),(-120,-60),(0,-24)])
        ]:
            painter.setBrush(QColor(color))
            painter.drawPolygon(QPolygonF([QPointF(*p) for p in peaks + [(0,0)]]))
        painter.setPen(QPen(QColor("#f8ce59"), 2, Qt.PenStyle.DashLine))
        route = [QPointF(-396,-42), QPointF(-296,-60), QPointF(-208,-39), QPointF(-86,-93)]
        painter.drawPolyline(QPolygonF(route))
        painter.setBrush(QColor("#ffce48"))
        for pt in route:
            painter.drawEllipse(pt, 5, 5)


class ScrollPage(QScrollArea):
    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)

    def fresh(self):
        canvas = QWidget()
        layout = QVBoxLayout(canvas)
        layout.setContentsMargins(24, 16, 24, 24)
        layout.setSpacing(18)
        self.setWidget(canvas)
        return layout


class Home(ScrollPage):
    requested = Signal(object)
    browse = Signal()
    manage = Signal()
    resume = Signal()

    def __init__(self):
        super().__init__()
        self.cards = []
        self.columns = 0
        self.covers = TripCovers(self)
        self.covers.ready.connect(self._cover_ready)

    def _cover_ready(self, row, pixmap):
        self.cards[row].set_cover(pixmap)

    def refresh(self, trips, current):
        self.cards = []
        layout = self.fresh()
        hero = Landscape()
        hero.setFixedHeight(182)
        column = QVBoxLayout(hero)
        column.setContentsMargins(30, 18, 30, 22)
        column.addWidget(label(tr("v2.welcome"), "heroTitle"))
        column.addWidget(label(tr("v2.start"), "heroText"))
        row = QHBoxLayout()
        new = QPushButton("+   " + tr("v2.new"))
        new.setObjectName("openButton")
        new.clicked.connect(self.browse)
        row.addWidget(new)
        if current:
            resume = QPushButton(tr("v2.resume"))
            resume.clicked.connect(self.resume)
            row.addWidget(resume)
        row.addStretch()
        column.addLayout(row)
        layout.addWidget(hero)
        heading = QHBoxLayout()
        heading.addWidget(label(tr("trips.title"), "pageTitle"))
        heading.addWidget(label(len(trips), "tripCount"))
        heading.addStretch()
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(tr("trips.search"))
        self.search.setAccessibleName(tr("trips.search"))
        self.search.setFixedWidth(230)
        if not trips:
            self.search.hide()
        heading.addWidget(self.search)
        manage = QPushButton(tr("v2.manage"))
        manage.clicked.connect(self.manage)
        manage.setEnabled(bool(trips))
        heading.addWidget(manage)
        layout.addLayout(heading)
        self.trips = trips
        self.grid = QGridLayout()
        self.grid.setSpacing(18)
        layout.addLayout(self.grid)
        self.empty = label(tr("trips.no_results") if trips else tr("trips.empty"), "emptyTrips")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        layout.addWidget(self.empty)
        layout.addStretch()
        self.cards = []
        self.columns = 0
        self.search.textChanged.connect(self._filter)
        self._filter("")

    def _filter(self, value):
        query = value.strip().casefold()
        matches = [t for t in self.trips if query in t.name.casefold() or query in str(t.folder).casefold()]
        for card in self.cards:
            self.grid.removeWidget(card)
            card.hide()
            card.deleteLater()
        self.cards = []
        for trip in matches[:12]:
            card = TripCard(trip)
            card.clicked.connect(lambda checked=False, t=trip: self.requested.emit(t))
            self.cards.append(card)
        self.empty.setVisible(not matches)
        self._arrange()
        self.covers.load(matches[:12], (800, 640))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.cards and self.columns != self._column_count():
            self._arrange()

    def _column_count(self):
        return max(1, min(5, (self.viewport().width() - 30) // 325))

    def _arrange(self):
        for card in self.cards:
            self.grid.removeWidget(card)
        for col in range(self.columns):
            self.grid.setColumnStretch(col, 0)
        self.columns = self._column_count()
        for col in range(self.columns):
            self.grid.setColumnStretch(col, 1)
        for i, card in enumerate(self.cards):
            self.grid.addWidget(card, i // self.columns, i % self.columns)


class Statistics(ScrollPage):
    def refresh(self, photos, track, favorites, size):
        layout = self.fresh()
        located = [p for p in photos if p.has_gps]
        dated = [p.taken_at for p in photos if p.taken_at]
        layout.addWidget(label(tr("v2.filtered"), "pageTitle"))
        values = [(tr("v2.photos"), len(photos)), ("GPS", f"{len(located)} / {len(photos)}"),
                  (tr("v2.favorites"), favorites), (tr("v2.size"), size)]
        self._metrics(layout, values)
        if len(located) > 1:
            km = sum(haversine_km(a.latitude, a.longitude, b.latitude, b.longitude)
                     for a,b in zip(located, located[1:]))
            layout.addWidget(label(f"{tr('v2.estimated')}   ·   {km:.2f} km"))
        if track:
            layout.addWidget(label(tr("v2.full") + "   ·   " + track.name, "sectionTitle"))
            km, seconds, up, down = track.metrics()
            self._metrics(layout, [
                (tr("v2.distance"), f"{km:.2f} km"),
                (tr("v2.duration"), str(timedelta(seconds=int(seconds))) if seconds is not None else "—"),
                (tr("v2.climb"), f"+{up:.0f} / −{down:.0f} m" if up is not None else "—")
            ])
        charts = QGridLayout()
        for i, (key, counts) in enumerate([
            ("byday", sorted(Counter(d.strftime("%Y-%m-%d") for d in dated).items())),
            ("byhour", sorted(Counter(d.strftime("%H:00") for d in dated).items())),
            ("bycamera", Counter(p.camera_model for p in photos if p.camera_model).most_common()),
            ("bylens", Counter(p.lens_model for p in photos if p.lens_model).most_common())
        ]):
            panel = QFrame()
            panel.setObjectName("panel")
            grid = QGridLayout(panel)
            grid.setContentsMargins(20, 18, 20, 18)
            grid.setColumnStretch(1, 1)
            grid.addWidget(label(tr("v2."+key), "sectionTitle"), 0, 0, 1, 3)
            maximum = max((value for _, value in counts), default=0)
            if not counts:
                grid.addWidget(label("—"), 1, 0)
            for row, (name, value) in enumerate(counts, 1):
                bar = QProgressBar()
                bar.setRange(0, maximum)
                bar.setValue(value)
                bar.setTextVisible(False)
                caption = label(name)
                caption.setMaximumWidth(195)
                caption.setToolTip(name)
                grid.addWidget(caption, row, 0)
                grid.addWidget(bar, row, 1)
                grid.addWidget(label(value), row, 2)
            grid.setRowStretch(len(counts)+1, 1)
            charts.addWidget(panel, i//2, i%2)
        layout.addLayout(charts)
        layout.addStretch()

    @staticmethod
    def _metrics(layout, values):
        row = QHBoxLayout()
        for key, value in values:
            panel = QFrame()
            panel.setObjectName("panel")
            box = QVBoxLayout(panel)
            box.setContentsMargins(18, 14, 18, 14)
            box.addWidget(label(key))
            box.addWidget(label(value, "metric"))
            row.addWidget(panel, 1)
        layout.addLayout(row)


class EditPhoto(QDialog):
    def __init__(self, photo, entry, parent, position=None):
        super().__init__(parent)
        self.setWindowTitle(tr("v2.edit"))
        self.setMinimumWidth(440)
        form = QFormLayout(self)
        form.addRow(label(photo.filename, "sectionTitle"))
        self.tags = QLineEdit(", ".join(entry.get("tags", [])))
        self.note = QLineEdit(entry.get("note", ""))
        form.addRow(tr("v2.tags"), self.tags)
        form.addRow(tr("v2.note"), self.note)
        self.mode = QComboBox()
        self.mode.addItem(tr("v2.original"), None)
        self.mode.addItem(tr("v2.manual"), "manual")
        if entry.get("source") == "GPX":
            self.mode.addItem("GPX", "GPX")
        self.mode.setCurrentIndex(1 if position else max(0, self.mode.findData(entry.get("source"))))
        form.addRow(tr("v2.gps"), self.mode)
        self.coords = []
        values = position or (photo.latitude, photo.longitude)
        for key, limit, value in zip(("lat", "lon"), (90, 180), values):
            spin = QDoubleSpinBox()
            spin.setDecimals(7)
            spin.setRange(-limit, limit)
            spin.setValue(value or 0)
            form.addRow(tr("details."+key), spin)
            self.coords.append(spin)
        self.mode.currentIndexChanged.connect(self._sync)
        self._sync()
        hint = label(tr("v2.autosave"))
        hint.setWordWrap(True)
        form.addRow(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _sync(self):
        for spin in self.coords:
            spin.setEnabled(self.mode.currentData() == "manual")

    def changes(self):
        tags = list(dict.fromkeys(t.strip() for t in self.tags.text().split(",") if t.strip()))
        changes = dict(tags=tags, note=self.note.text().strip())
        source = self.mode.currentData()
        if source != "GPX":
            changes.update(source=source, gps=[s.value() for s in self.coords] if source else None)
        return changes


class PhotoDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        view = self.parent()
        return QSize(view.viewport().width() - 8, 92)

    def paint(self, painter, option, index):
        view = self.parent()
        selected = option.state & QStyle.StateFlag.State_Selected
        dark = view.property("dark")
        box = option.rect.adjusted(4, 4, -4, -4)
        painter.save()
        painter.setClipRect(option.rect)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#f3af18"), 2) if selected else Qt.PenStyle.NoPen)
        bg = "#264549" if dark else "#f2f6f5"
        painter.setBrush(QColor(("#554627" if dark else "#fff6d5") if selected else bg))
        painter.drawRoundedRect(box, 8, 8)
        size = view.iconSize()
        image = QRect(box.left()+6, box.top()+6, size.width(), size.height())
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if icon and not icon.isNull():
            key = f"gallery-{icon.cacheKey()}-{size.width()}x{size.height()}"
            tile = QPixmapCache.find(key)
            if tile is None:
                pix = icon.pixmap(QSize(360, 240))
                scaled = pix.scaled(size, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                    Qt.TransformationMode.SmoothTransformation)
                tile = scaled.copy((scaled.width()-size.width())//2,
                                   (scaled.height()-size.height())//2, size.width(), size.height())
                QPixmapCache.insert(key, tile)
            painter.drawPixmap(image, tile)
        lines = index.data().splitlines()
        area = box.adjusted(size.width()+12, 8, -6, -4)
        painter.setPen(QColor("#edf7f6" if dark else "#18383a"))
        for line in lines:
            text = option.fontMetrics.elidedText(line, Qt.TextElideMode.ElideMiddle, max(1, area.width()))
            painter.drawText(area, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft, text)
            area.adjust(0, 20, 0, 0)
        painter.restore()
