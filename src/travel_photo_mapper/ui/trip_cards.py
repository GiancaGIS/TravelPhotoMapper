"""Shared thumbnail loading and painting for saved trips."""
from pathlib import Path

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QThreadPool, Signal, Slot
from PySide6.QtGui import (
    QColor, QFont, QPainter, QPainterPath, QPalette, QPen, QPixmap, QPolygonF,
)
from PySide6.QtWidgets import QAbstractButton, QSizePolicy

from travel_photo_mapper.i18n import trn
from travel_photo_mapper.services.thumbnail_worker import ThumbnailWorker


def cover_path(trip):
    for key in ("cover", "selected_path", "fallback_cover"):
        name = trip.state.get(key)
        if isinstance(name, str) and name:
            path = Path(name)
            if path.name and not path.anchor and ".." not in path.parts:
                return trip.folder / path
    return None


class TripCovers(QObject):
    ready = Signal(int, QPixmap)

    def __init__(self, parent):
        super().__init__(parent)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)
        self.generation = 0

    def load(self, trips, size):
        self.pool.clear()
        self.generation += 1
        for row, trip in enumerate(trips):
            path = cover_path(trip)
            if path:
                worker = ThumbnailWorker(self.generation, row, path, size)
                worker.signals.finished.connect(self._loaded)
                self.pool.start(worker)

    @Slot(int, int, object)
    def _loaded(self, generation, row, image):
        if generation == self.generation and not image.isNull():
            self.ready.emit(row, QPixmap.fromImage(image))


def paint_cover(painter, rect, pixmap, radius):
    painter.save()
    painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    painter.setClipPath(path)
    if pixmap.isNull():
        painter.fillRect(rect, QColor("#236167"))
        painter.translate(rect.topLeft())
        w, h = rect.width(), rect.height()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ffcf59"))
        painter.drawEllipse(QPointF(.74*w, .36*h), .16*h, .16*h)
        for color, peaks in (("#388780", [(0, .8), (.34, .27), (.6, .7), (.82, .46), (1, .7)]),
                             ("#143f45", [(0, .56), (.32, .85), (.64, .5), (1, .92)])):
            painter.setBrush(QColor(color))
            painter.drawPolygon(QPolygonF([QPointF(x*w, y*h) for x, y in peaks + [(1, 1), (0, 1)]]))
    else:
        scale = max(rect.width()/pixmap.width(), rect.height()/pixmap.height())
        source = QRectF(0, 0, rect.width()/scale, rect.height()/scale)
        source.moveCenter(QRectF(pixmap.rect()).center())
        painter.drawPixmap(rect, pixmap, source)
    painter.restore()


class TripCard(QAbstractButton):
    def __init__(self, trip):
        super().__init__()
        self.trip = trip
        self.cover = QPixmap()
        self.setAccessibleName(trip.name)
        self.setToolTip(f"{trip.name}\n{trip.folder}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(252)

    def set_cover(self, cover):
        self.cover = cover
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        dark = self.palette().color(QPalette.ColorRole.WindowText).lightness() > 150
        active = self.underMouse() or self.hasFocus()
        accent = QColor("#80e0d0" if dark else "#106e70")
        border = QColor("#425962" if dark else "#d7e2e1")
        p.setBrush(QColor("#1b2b35" if dark else "#ffffff"))
        p.setPen(QPen(accent if active else border, 2 if active else 1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 18, 18)
        cover = QRectF(10, 10, self.width()-20, self.height()-86)
        paint_cover(p, cover, self.cover, 12)
        count = self.trip.state.get("count")
        if isinstance(count, int):
            text = trn("count.photos", count)
            font = QFont(self.font())
            font.setWeight(QFont.Weight.DemiBold)
            p.setFont(font)
            pill = QRectF(21, 21, p.fontMetrics().horizontalAdvance(text)+22, 26)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(9, 29, 34, 208))
            p.drawRoundedRect(pill, 13, 13)
            p.setPen(Qt.GlobalColor.white)
            p.drawText(pill, Qt.AlignmentFlag.AlignCenter, text)
        width = self.width()-80
        y = int(cover.bottom())
        font = QFont(self.font())
        font.setPixelSize(18)
        font.setBold(True)
        p.setFont(font)
        p.setPen(self.palette().color(QPalette.ColorRole.WindowText))
        p.drawText(18, y+30, p.fontMetrics().elidedText(self.trip.name, Qt.TextElideMode.ElideRight, width))
        p.setFont(self.font())
        p.setPen(QColor("#bdcfd5" if dark else "#516669"))
        date = self.trip.state.get("dates") or self.trip.updated_at[:10]
        p.drawText(18, y+54, p.fontMetrics().elidedText(date, Qt.TextElideMode.ElideRight, width))
        p.translate(self.width()-36, y+37)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(accent if active else QColor("#28494a" if dark else "#ddefea"))
        p.drawEllipse(QPointF(), 17, 17)
        p.setPen(QPen(QColor("#14383f" if dark else "#ffffff") if active else accent, 2))
        p.drawLine(-7, 0, 7, 0)
        p.drawLine(1, -6, 7, 0)
        p.drawLine(1, 6, 7, 0)
        p.end()
