"""Render the shared startup artwork at the display's native resolution."""
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QSplashScreen

from travel_photo_mapper.app_info import APP_AUTHOR, APP_NAME, APP_VERSION

WIDTH, HEIGHT = 620, 352


def artwork(svg_path: Path, scale: float) -> QImage:
    scene = QSvgRenderer(str(svg_path))
    if not scene.isValid():
        raise ValueError("Invalid splash SVG")
    canvas = QImage(round(WIDTH * scale), round(HEIGHT * scale), QImage.Format.Format_ARGB32_Premultiplied)
    canvas.fill(Qt.GlobalColor.transparent)
    canvas.setDevicePixelRatio(scale)
    with QPainter(canvas) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        scene.render(painter, QRectF(0, 0, WIDTH, HEIGHT))

        def label(text, size, weight, color, rect):
            font = QFont("Segoe UI")
            font.setPixelSize(size)
            font.setWeight(weight)
            painter.setFont(font)
            painter.setPen(QColor(color))
            fitted = QFontMetricsF(font).elidedText(text, Qt.TextElideMode.ElideRight, rect.width())
            painter.drawText(rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, fitted)

        label(APP_NAME, 30, QFont.Weight.Bold, "#0e383d", QRectF(101, 29, 490, 50))
        label(f"v{APP_VERSION}   ·   {APP_AUTHOR}", 14, QFont.Weight.DemiBold,
              "#c1dfd9", QRectF(32, 308, 480, 28))
    return canvas


def show_splash(app, svg_path):
    screen = app.primaryScreen()
    area = screen.availableGeometry()
    fit = min(1., .9 * area.width() / WIDTH, .9 * area.height() / HEIGHT)
    ratio = screen.devicePixelRatio()
    image = artwork(svg_path, ratio * fit)
    image.setDevicePixelRatio(ratio)
    splash = QSplashScreen(screen, QPixmap.fromImage(image))
    splash.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    splash.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    splash.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
    splash.show()
    splash.repaint()
    return splash
