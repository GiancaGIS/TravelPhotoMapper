"""Startup artwork and transition from the native or Qt splash."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication

from travel_photo_mapper import main
from travel_photo_mapper.ui import splash


class SplashTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_artwork_scales_and_preserves_rounded_corners(self):
        svg = Path(main.__file__).parent / "assets/splash.svg"
        for scale in (1, 1.25, 2, 2.25, 3):
            with self.subTest(scale=scale):
                image = splash.artwork(svg, scale)
                self.assertEqual(image.devicePixelRatio(), scale)
                self.assertEqual(image.width(), round(splash.WIDTH * scale))
                self.assertEqual(image.height(), round(splash.HEIGHT * scale))
                self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
                self.assertEqual(image.pixelColor(image.width() // 2, image.height() // 2).alpha(), 255)

    def run_startup(self, native=False, fail=False):
        events = []
        screen = Mock()
        screen.close.side_effect = lambda: events.append("close")
        module = Mock()
        module.MainWindow.return_value.show.side_effect = lambda: events.append("window")
        if fail:
            module.MainWindow.side_effect = RuntimeError("initialization failed")
        with patch.dict(sys.modules, {"travel_photo_mapper.ui.main_window": module}), \
                patch.object(main, "show_splash", return_value=screen) as show, \
                patch.object(main, "QApplication") as app:
            app.return_value.processEvents.side_effect = lambda: events.append("paint")
            app.return_value.exec.side_effect = lambda: events.append("exec")
            with self.assertRaises(RuntimeError if fail else SystemExit):
                main.main(boot_splash=screen if native else None)
            self.assertEqual(show.call_count, 0 if native else 1)
        return events

    def test_only_one_splash_until_window_is_shown(self):
        for native in (False, True):
            with self.subTest(native=native):
                self.assertEqual(self.run_startup(native), ["window", "paint", "close", "exec"])

    def test_close_on_startup_error(self):
        for native in (False, True):
            with self.subTest(native=native):
                self.assertEqual(self.run_startup(native, fail=True), ["close"])
