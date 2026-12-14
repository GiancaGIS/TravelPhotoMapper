from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener
from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QCloseEvent, QDesktopServices, QImage, QImageReader, QKeyEvent, QPainter, QPixmap, QColor
from PySide6.QtWidgets import (
    QDialog,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QSizePolicy,
    QStyle,
    QToolButton,
    QVBoxLayout,
)

from travel_photo_mapper.i18n import tr
from travel_photo_mapper.ui.theme import control_icon
from travel_photo_mapper.models.photo import PhotoInfo

register_heif_opener()


def load_original_image(path: Path) -> QImage:
    if path.suffix.casefold() in (".jpg", ".jpeg", ".png"):
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        decoded = reader.read()
        if not decoded.isNull():
            return decoded
    with Image.open(path) as image:
        image = ImageOps.exif_transpose(image).convert("RGBA")
        raw = image.tobytes("raw", "RGBA")
        return QImage(
            raw,
            image.width,
            image.height,
            image.width * 4,
            QImage.Format.Format_RGBA8888,
        ).copy()


class PhotoLoadSignals(QObject):
    finished = Signal(int, object, str)


class PhotoLoadWorker(QRunnable):
    def __init__(self, generation: int, path: Path):
        super().__init__()
        self.generation = generation
        self.path = path
        self.signals = PhotoLoadSignals()

    @Slot()
    def run(self):
        try:
            image = load_original_image(self.path)
            self.signals.finished.emit(self.generation, image, "")
        except Exception as exc:
            self.signals.finished.emit(self.generation, QImage(), str(exc))


class PhotoCanvas(QGraphicsView):
    zoom_changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self._item = QGraphicsPixmapItem()
        self.scene().addItem(self._item)
        self._source = QPixmap()
        self._fit_mode = True
        self._refine = QTimer(self)
        self._refine.setSingleShot(True)
        self._refine.timeout.connect(self._resample)
        self._item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setBackgroundBrush(QColor("#0d1115"))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)

    def set_pixmap(self, pixmap: QPixmap):
        self._refine.stop()
        self._source = QPixmap(pixmap)
        self._source.setDevicePixelRatio(1)
        self._item.setPixmap(self._source)
        self._item.setScale(1)
        self.scene().setSceneRect(self._item.boundingRect())
        self._fit_mode = True
        if pixmap.isNull():
            self.zoom_changed.emit(0)
        else:
            self.fit_image()

    def fit_image(self):
        if self._source.isNull():
            return
        self._fit_mode = True
        zoom = min(self.viewport().width() / self._source.width(),
                   self.viewport().height() / self._source.height())
        zoom = min(zoom, 1 / self.devicePixelRatioF())
        self.resetTransform()
        self.scale(zoom, zoom)
        self.centerOn(self.sceneRect().center())
        self._emit_zoom()

    def actual_size(self):
        if self._source.isNull():
            return
        self._fit_mode = False
        self.resetTransform()
        scale = 1 / self.devicePixelRatioF()
        self.scale(scale, scale)
        self.centerOn(self.sceneRect().center())
        self._emit_zoom()

    def zoom_by(self, factor: float):
        if self._source.isNull():
            return
        current = self.transform().m11() * self.devicePixelRatioF()
        target = max(min(current, 0.01), min(16.0, current * factor))
        self._fit_mode = False
        self.scale(target / current, target / current)
        self._emit_zoom()

    def _emit_zoom(self):
        zoom = self.transform().m11() * self.devicePixelRatioF()
        self.zoom_changed.emit(max(1, round(zoom * 100)))
        if zoom < 1:
            self._refine.start(80)
        else:
            self._refine.stop()
            self._item.setPixmap(self._source)
            self._item.setScale(1)

    def _resample(self):
        # Downsample once after a resize or wheel gesture, always from the original.
        zoom = self.transform().m11() * self.devicePixelRatioF()
        width = max(1, round(self._source.width() * zoom))
        reduced = self._source.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)
        if not reduced.isNull():
            self._item.setPixmap(reduced)
            self._item.setScale(self._source.width() / reduced.width())

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta:
            self.zoom_by(1.2 ** (delta / 120))
        event.accept()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._fit_mode:
            self.fit_image()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Plus, Qt.Key.Key_Minus):
            event.ignore()
        else:
            super().keyPressEvent(event)

    def mouseDoubleClickEvent(self, event):
        dialog = self.window()
        if isinstance(dialog, PhotoViewer):
            dialog.toggle_fullscreen()
        event.accept()


class PhotoViewer(QDialog):
    photo_changed = Signal(int)

    def __init__(
        self,
        photos: list[PhotoInfo],
        visible_indices: list[int],
        initial_index: int,
        parent=None,
    ):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(tr("viewer.title"))
        self.resize(1280, 820)
        self.photos = photos
        self.indices = list(visible_indices)
        self.position = self.indices.index(initial_index)
        self._generation = 0
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.setStyleSheet("""
            QDialog { background:#182127; }
            QLabel { color:#d5e0e5; background:transparent; }
            QLabel#filename { color:#ffffff; font-size:16px; font-weight:600; }
            QLabel#index { color:#91e2d6; font-size:14px; font-weight:600; }
            QToolButton { color:#f2f7fa; background:#283740; border:1px solid #465761;
                          border-radius:9px; padding:2px 10px; min-height:30px; min-width:16px;
                          font-size:14px; font-weight:600; }
            QToolButton:hover, QToolButton:focus { background:#38555e; border-color:#81e0d1; }
            QToolButton:pressed { background:#126c68; }
            QToolButton:disabled { background:#202c33; color:#87969e; border-color:#31414a; }
            QToolButton#arrow { font-size:20px; padding:2px 12px; }
        """)
        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(18, 10, 18, 10)
        toolbar.setSpacing(8)
        self.prev_btn = self._text_button("←", tr("viewer.previous"), self.previous)
        self.next_btn = self._text_button("→", tr("viewer.next"), self.next)
        self.prev_btn.setObjectName("arrow")
        self.next_btn.setObjectName("arrow")
        self.position_label = QLabel()
        self.position_label.setObjectName("index")
        self.position_label.setMinimumWidth(66)
        self.position_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.filename_label = QLabel()
        self.filename_label.setObjectName("filename")
        self.filename_label.setTextFormat(Qt.TextFormat.PlainText)
        self.filename_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.fullscreen_btn = self._tool_button(
            QStyle.StandardPixmap.SP_TitleBarMaxButton, tr("viewer.fullscreen"), self.toggle_fullscreen
        )
        self.open_btn = self._text_button(tr("trips.open"), tr("viewer.open_external"), self.open_external)
        self.folder_btn = self._text_button(tr("viewer.folder"), tr("viewer.open_folder"), self.open_folder)
        toolbar.addWidget(self.prev_btn)
        toolbar.addWidget(self.position_label)
        toolbar.addWidget(self.next_btn)
        toolbar.addSpacing(10)
        toolbar.addWidget(self.filename_label, 1)
        toolbar.addWidget(self.open_btn)
        toolbar.addWidget(self.folder_btn)
        toolbar.addWidget(self.fullscreen_btn)
        toolbar.addWidget(self._text_button("×", tr("common.close"), self.close))
        layout.addLayout(toolbar)

        self.canvas = PhotoCanvas()
        layout.addWidget(self.canvas, 1)
        bottom = QHBoxLayout()
        bottom.setContentsMargins(18, 10, 18, 10)
        bottom.setSpacing(8)
        self.info_label = QLabel()
        self.info_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        bottom.addWidget(self.info_label, 1)
        self.zoom_out_btn = self._text_button("−", tr("viewer.zoom_out"), lambda: self.canvas.zoom_by(0.8))
        self.zoom_label = QLabel()
        self.zoom_label.setObjectName("index")
        self.zoom_label.setMinimumWidth(58)
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.canvas.zoom_changed.connect(lambda value: self.zoom_label.setText(f"{value}%" if value else "…"))
        self.zoom_in_btn = self._text_button("+", tr("viewer.zoom_in"), lambda: self.canvas.zoom_by(1.25))
        self.fit_btn = self._text_button(tr("viewer.fit_short"), tr("viewer.fit"), self.canvas.fit_image)
        self.actual_btn = self._text_button("1:1", tr("viewer.actual"), self.canvas.actual_size)
        for widget in (self.zoom_out_btn, self.zoom_label, self.zoom_in_btn, self.fit_btn, self.actual_btn):
            bottom.addWidget(widget)
        layout.addLayout(bottom)
        self._show_current()

    def _tool_button(self, icon, tooltip: str, callback) -> QToolButton:
        button = QToolButton()
        button.setIcon(control_icon(self, icon, True))
        button.setAccessibleName(tooltip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setToolTip(tooltip)
        button.clicked.connect(callback)
        return button

    @staticmethod
    def _text_button(text: str, tooltip: str, callback) -> QToolButton:
        button = QToolButton()
        button.setText(text)
        button.setAccessibleName(tooltip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setToolTip(tooltip)
        button.clicked.connect(callback)
        return button

    def _show_current(self):
        index = self.indices[self.position]
        photo = self.photos[index]
        self._generation += 1
        generation = self._generation

        self.canvas.set_pixmap(QPixmap())
        self.actual_btn.setEnabled(False)
        self.filename_label.setText(photo.filename)
        self.filename_label.setToolTip(photo.filename)
        self.position_label.setText(f"{self.position + 1} / {len(self.indices)}")
        self._taken_at = photo.taken_at.strftime("%d/%m/%Y   %H:%M") if photo.taken_at else ""
        self.info_label.setText(self._taken_at)
        self.setWindowTitle(tr("viewer.window_title", filename=photo.filename))
        self.prev_btn.setEnabled(self.position > 0)
        self.next_btn.setEnabled(self.position < len(self.indices) - 1)
        self.photo_changed.emit(index)

        worker = PhotoLoadWorker(generation, photo.path)
        worker.signals.finished.connect(self._original_loaded)
        self._pool.clear()
        self._pool.start(worker)

    @Slot(int, object, str)
    def _original_loaded(self, generation: int, image: QImage, error: str):
        if generation != self._generation:
            return
        if error or image.isNull():
            QMessageBox.warning(
                self,
                tr("viewer.image_error_title"),
                tr("viewer.image_error", error=error),
            )
            return
        self.canvas.set_pixmap(QPixmap.fromImage(image))
        self.actual_btn.setEnabled(True)
        dimensions = f"{image.width()} × {image.height()} px"
        self.info_label.setText("     ·     ".join(filter(None, (self._taken_at, dimensions))))

    def previous(self):
        if self.position > 0:
            self.position -= 1
            self._show_current()

    def next(self):
        if self.position < len(self.indices) - 1:
            self.position += 1
            self._show_current()

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def open_external(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.photos[self.indices[self.position]].path)))

    def open_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.photos[self.indices[self.position]].path.parent)))

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        if key == Qt.Key.Key_Left:
            self.previous()
        elif key == Qt.Key.Key_Right:
            self.next()
        elif key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.canvas.zoom_by(1.25)
        elif key == Qt.Key.Key_Minus:
            self.canvas.zoom_by(1 / 1.25)
        elif key == Qt.Key.Key_0:
            self.canvas.fit_image()
        elif key == Qt.Key.Key_1 and self.actual_btn.isEnabled():
            self.canvas.actual_size()
        elif key == Qt.Key.Key_F:
            self.toggle_fullscreen()
        elif key == Qt.Key.Key_Escape and self.isFullScreen():
            self.showNormal()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event: QCloseEvent):
        self._generation += 1
        self._pool.clear()
        super().closeEvent(event)
