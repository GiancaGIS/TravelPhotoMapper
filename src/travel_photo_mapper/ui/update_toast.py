from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel,
    QPushButton, QStyle, QToolButton, QVBoxLayout, QWidget,
)

from travel_photo_mapper.app_info import APP_VERSION
from travel_photo_mapper.i18n import tr
from travel_photo_mapper.services.update_service import UpdateResult


class DownloadIcon(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(44, 44)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#c8f3e7" if self.property("dark") else "#e1f6ef"))
        painter.drawRoundedRect(self.rect(), 14, 14)
        painter.setPen(QPen(QColor("#086961"), 2.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(22, 11, 22, 25)
        painter.drawLine(16, 20, 22, 26)
        painter.drawLine(28, 20, 22, 26)
        painter.drawLine(12, 27, 12, 31)
        painter.drawLine(12, 31, 32, 31)
        painter.drawLine(32, 31, 32, 27)
        painter.end()


class UpdateToast(QFrame):
    release_requested = Signal(str)
    DISPLAY_TIME_MS = 15_000

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("updateToast")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(30)
        shadow.setOffset(0, 5)
        shadow.setColor(QColor(5, 28, 34, 55))
        self.setGraphicsEffect(shadow)
        self._slide = QPropertyAnimation(self, b"pos", self)
        self._slide.setDuration(230)
        self._slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._result: UpdateResult | None = None
        self._dismiss_timer = QTimer(self)
        self._dismiss_timer.setSingleShot(True)
        self._dismiss_timer.timeout.connect(self._auto_dismiss)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 17, 12, 17)
        layout.setSpacing(13)
        self.icon = DownloadIcon()
        layout.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        content = QVBoxLayout()
        content.setSpacing(4)
        self.title_label = QLabel()
        self.title_label.setObjectName("toastTitle")
        self.message_label = QLabel()
        self.message_label.setObjectName("toastVersions")
        for label in (self.title_label, self.message_label):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            content.addWidget(label)
        content.addSpacing(6)
        self.open_button = QPushButton()
        self.open_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_button.clicked.connect(self._open_release)
        content.addWidget(self.open_button, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addLayout(content, 1)
        self.close_button = QToolButton()
        self.close_button.setText("×")
        self.close_button.setFixedSize(30, 30)
        self.close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_button.clicked.connect(self.dismiss)
        layout.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignTop)
        parent.installEventFilter(self)
        self.hide()

    def set_dark(self, dark):
        self.icon.setProperty("dark", dark)
        self.icon.update()
        surface, border, title, muted, hover = (
            ("#20343e", "#47636c", "#f7fbfc", "#c4d7de", "#354f5a") if dark else
            ("#ffffff", "#c9dcda", "#14383f", "#49626a", "#e7f2ef")
        )
        self.setStyleSheet(f"""
            QFrame#updateToast {{ background:{surface}; border:1px solid {border}; border-radius:17px; }}
            QLabel {{ background:transparent; color:{muted}; font-size:14px; }}
            QLabel#toastTitle {{ color:{title}; font-weight:700; font-size:17px; }}
            QToolButton {{ color:{muted}; background:transparent; font-size:21px; font-weight:400;
                           border:1px solid transparent; border-radius:10px; padding:0; min-height:0; }}
            QToolButton:hover {{ background:{hover}; color:{title}; }}
            QPushButton {{ color:#102f34; background:#ffcb40; border:1px solid transparent;
                           font-weight:600; padding:2px 14px; min-height:29px; border-radius:9px; }}
            QPushButton:hover {{ background:#ffda70; }}
            QPushButton:pressed {{ background:#edb422; }}
            QPushButton:focus, QToolButton:focus {{ border:2px solid #0a948c; }}
        """)
        if self.isVisible():
            self._position()

    def present(self, result: UpdateResult):
        self._result = result
        self.retranslate()
        self.show()
        self.raise_()
        if self.style().styleHint(QStyle.StyleHint.SH_Widget_Animate):
            self._slide.setStartValue(self.pos() + QPoint(0, 18))
            self._slide.setEndValue(self.pos())
            self._slide.start()
        self._dismiss_timer.start(self.DISPLAY_TIME_MS)

    def retranslate(self):
        self.title_label.setText(tr("updates.title"))
        self.close_button.setToolTip(tr("common.close"))
        self.close_button.setAccessibleName(tr("common.close"))
        self.open_button.setText(tr("updates.open_release"))
        if self._result is not None:
            self.message_label.setText(tr("updates.available", latest=self._result.tag, current=APP_VERSION))
            self._position()

    def dismiss(self):
        self._slide.stop()
        self._dismiss_timer.stop()
        self.hide()

    def _auto_dismiss(self):
        focus = QApplication.focusWidget()
        if self.underMouse() or (focus is not None and self.isAncestorOf(focus)):
            self._dismiss_timer.start(self.DISPLAY_TIME_MS)
        else:
            self.dismiss()

    def _open_release(self):
        if self._result is not None:
            self.release_requested.emit(self._result.release_url)
        self.dismiss()

    def _position(self):
        self._slide.stop()
        parent = self.parentWidget()
        margin = 22
        self.setFixedWidth(max(1, min(392, parent.width() - margin * 2)))
        self.adjustSize()
        self.move(max(0, parent.width() - self.width() - margin),
                  max(0, parent.height() - self.height() - margin))

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Resize and self.isVisible():
            self._position()
        return super().eventFilter(watched, event)
