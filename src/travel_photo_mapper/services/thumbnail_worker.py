from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Signal, Slot

from PySide6.QtGui import QImage

from travel_photo_mapper.services.thumbnail_service import ensure_thumbnail, thumbnail_data_uri


class ThumbnailWorkerSignals(QObject):
    finished = Signal(int, int, object)


class ThumbnailWorker(QRunnable):
    def __init__(self, generation: int, photo_index: int, path: Path,
                 size=(360, 240), *, data_uri=False):
        super().__init__()
        self.generation = generation
        self.photo_index = photo_index
        self.path = path
        self.size = size
        self.data_uri = data_uri
        self.signals = ThumbnailWorkerSignals()

    @Slot()
    def run(self):
        if self.data_uri:
            result = thumbnail_data_uri(self.path, self.size)
        else:
            cached = ensure_thumbnail(self.path, self.size)
            result = QImage(str(cached)) if cached else QImage()
        self.signals.finished.emit(self.generation, self.photo_index, result)
