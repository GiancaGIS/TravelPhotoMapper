from __future__ import annotations

import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from threading import Event
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import QEvent, QEventLoop, QObject, QSettings, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QWidget
from PySide6.QtWebEngineCore import QWebEngineSettings, QWebEngineUrlRequestInterceptor
from PySide6.QtWebEngineWidgets import QWebEngineView

from travel_photo_mapper.i18n import set_language, tr
from travel_photo_mapper.models.photo import PhotoInfo
from travel_photo_mapper.services.cache_service import CacheService
from travel_photo_mapper.services.html_album_service import export_html_album
from travel_photo_mapper.services.saved_trip_service import SavedTripService
from travel_photo_mapper.ui.album_export_dialog import AlbumExportDialog
from travel_photo_mapper.ui.main_window import MainWindow
from travel_photo_mapper.ui.journey_views import EditPhoto
from travel_photo_mapper.ui.photo_viewer import PhotoCanvas
from travel_photo_mapper.ui.trip_cards import cover_path
from tests.test_tracks import GPX
from travel_photo_mapper.ui.saved_trips_dialog import SavedTripsDialog


APP = QApplication.instance() or QApplication(["TravelPhotoMapper-tests"])


def wait_for(predicate, timeout=8):
    deadline = time.monotonic() + timeout
    while not predicate() and time.monotonic() < deadline:
        loop = QEventLoop()
        QTimer.singleShot(10, loop.quit)
        loop.exec()
    if not predicate():
        raise AssertionError("Timed out waiting for Qt")


class DummyMap(QWidget):
    photo_selected = Signal(int)

    def set_photos(self, *_args):
        pass

    def fit_all_photos(self):
        pass

    def set_route_visible(self, _visible):
        pass

    def focus_photo(self, _index):
        pass


class TripAlbumUiTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.folder = self.root / "photos"
        self.folder.mkdir()
        self.service = SavedTripService(self.root / "data")
        self.settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.settings.setValue("language", "en")
        self.patches = [patch("travel_photo_mapper.ui.main_window.MapWidget", DummyMap),
                        patch("travel_photo_mapper.ui.main_window.SavedTripService", return_value=self.service),
                        patch("travel_photo_mapper.ui.main_window.QSettings", return_value=self.settings),
                        patch("travel_photo_mapper.ui.main_window.QMessageBox.critical")]
        for item in self.patches:
            item.start()
        self.windows = []
        self.photos = []
        for index in range(3):
            path = self.folder / f"shot-{index}.jpg"
            Image.new("RGB", (80, 60), "teal").save(path)
            self.photos.append(PhotoInfo(path, path.name,
                                        datetime(2026, 8, 24, 10) + timedelta(minutes=20 * index),
                                        latitude=41.9, longitude=12.5))

    def tearDown(self):
        for window in self.windows:
            if window._album_thread:
                window._album_worker.request_cancel()
                wait_for(lambda: window._album_thread is None)
            if window._thread:
                wait_for(lambda: window._thread is None)
            window.close()
        APP.processEvents()
        for item in reversed(self.patches):
            item.stop()
        self.temporary.cleanup()
        set_language("it")

    def window(self, photos=None):
        window = MainWindow()
        self.windows.append(window)
        window._current_folder = self.folder
        window.on_scan_finished(self.photos if photos is None else photos, 0, 3)
        return window

    def test_album_is_an_offline_html_reader_with_shared_selection(self):
        self.photos[0].filename = "<b>vacation</b>.jpg"
        self.photos[2].taken_at += timedelta(days=1)
        w = self.window()
        w.cover = w.edits.keys[2]
        w._startup_update_scheduled = True
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        w.show()
        w.switch_view("album")
        view = w.album_view
        self.assertTrue(view.isVisible())
        self.assertFalse(w.splitter.isVisible())
        self.assertIsNone(w._album_thread)

        def js(code):
            out = []
            view.page().runJavaScript(code, 0, out.append)
            wait_for(lambda: bool(out))
            return out[0]

        wait_for(lambda: js("document.querySelectorAll('.card img').length === 3"))
        self.assertEqual(view.bridge.data["cover"], 2)
        wait_for(lambda: js("document.querySelector('#cover').naturalWidth > 0 && !document.querySelector('#cover').hidden"))
        self.assertEqual(js("document.querySelector('#jump').options.length"), 3)
        self.assertIn("August", js("document.querySelector('h2').textContent"))
        self.assertEqual(js("document.querySelectorAll('h2').length"), 2)
        self.assertEqual(js("document.querySelector('.caption span').textContent"), self.photos[0].filename)
        self.assertFalse(js("!!document.querySelector('.caption b')"))
        self.assertTrue(js("document.querySelector('.pic img').src.startsWith('data:image/jpeg')"))
        self.assertNotIn(str(self.folder), js("document.body.innerText"))
        js("document.querySelector('.card').click()")
        js("document.querySelector('#next').click()")
        wait_for(lambda: w.current_index() == 1)
        wait_for(lambda: js("document.querySelector('#frame img')?.naturalWidth > 0"))
        self.assertEqual(js("document.querySelector('#position').textContent"), "2 / 3")
        w.theme.setCurrentIndex(w.theme.findData("dark"))
        wait_for(lambda: js("document.documentElement.classList.contains('dark')"))
        js("document.querySelector('#close').click()")
        w.search_edit.setText("shot-1")
        wait_for(lambda: js("document.querySelectorAll('.card').length === 1"))
        self.assertEqual(js("document.querySelector('.caption span').textContent"), "shot-1.jpg")
        self.assertEqual(view.bridge.data["cover"], 0)
        self.assertTrue(js("document.querySelector('#jump').hidden"))
        w.search_edit.setText("unavailable")
        wait_for(lambda: js("document.querySelectorAll('.card').length === 0"))
        self.assertIn(tr("v2.none"), js("document.body.innerText"))
        w.reset_search()
        w.switch_view("map")
        self.assertIsNone(w.album_view)

    def test_album_scrolling_keeps_geometry_and_reuses_recent_images(self):
        w = self.window(self.photos * 120)
        w._startup_update_scheduled = True
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        w.resize(1140, 740)
        w.show()
        w.switch_view("album")
        view = w.album_view

        def js(code):
            result = []
            view.page().runJavaScript(code, 0, result.append)
            wait_for(lambda: bool(result))
            return result[0]

        wait_for(lambda: js("document.querySelector('.pic img')?.naturalWidth > 0"))
        js("""
            window.firstImage = document.querySelector('.pic img');
            window.visibleReady = () => {
                const shown = Array.from(document.querySelectorAll('.pic')).filter(el => {
                    const box = el.getBoundingClientRect();
                    return box.top < innerHeight && box.bottom > 0;
                });
                return shown.length > 0 && shown.every(el =>
                    el.firstChild?.naturalWidth && el.firstChild.alt === el.nextSibling.firstChild.textContent);
            };
        """)
        wait_for(lambda: js("visibleReady()"))
        height = js("document.documentElement.scrollHeight")
        js("scrollTo(0, 1700)")
        wait_for(lambda: js("!firstImage.isConnected && visibleReady()"))
        self.assertEqual(js("document.documentElement.scrollHeight"), height)
        js("scrollTo(0, 0)")
        wait_for(lambda: js("visibleReady()"))
        self.assertTrue(js("document.querySelector('.pic img') === firstImage"))
        w.resize(1350, 740)
        wait_for(lambda: js("innerWidth > 1200 && visibleReady()"))
        height = js("document.documentElement.scrollHeight")
        js("scrollTo(0, document.documentElement.scrollHeight)")
        wait_for(lambda: js("document.querySelector('.card:last-child .pic img') && visibleReady()"))
        self.assertEqual(js("document.documentElement.scrollHeight"), height)
        self.assertLess(js("document.querySelectorAll('.pic img').length"), 80)
        js("document.querySelector('.card:last-child').click()")
        wait_for(lambda: js("document.querySelector('#frame img')?.naturalWidth > 0"))
        self.assertIn(js("getComputedStyle(document.documentElement).overflowY"), ("clip", "hidden"))
        js("document.querySelector('#close').click()")
        self.assertTrue(js("Math.abs(scrollY + innerHeight - document.documentElement.scrollHeight) < 2"))
        w.switch_view("map")

    def test_album_skips_thumbnails_and_stale_frames_during_navigation(self):
        for i, photo in enumerate(self.photos):
            Image.new("RGB", (1600 + 100*i, 960), "teal").save(photo.path)
        w = self.window()
        w._startup_update_scheduled = True
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        w.show()
        w.switch_view("album")
        page = w.album_view.page()

        def js(code):
            result = []
            page.runJavaScript(code, 0, result.append)
            wait_for(lambda: bool(result))
            return result[0]

        wait_for(lambda: js("document.querySelectorAll('.card img').length === 3"))
        js("""
            window.widths = [];
            new MutationObserver(() => {
                const img = document.querySelector('#frame img');
                if (img) widths.push(img.naturalWidth);
            }).observe(document.querySelector('#frame'), {childList:true});
            document.querySelector('.card').click();
            document.querySelector('#next').click();
            document.querySelector('#next').click();
        """)
        wait_for(lambda: js("document.querySelector('#frame img')?.naturalWidth === 1800"))
        wait_for(lambda: js("decoded.size === 3"))
        js("document.querySelector('#prev').click()")
        self.assertEqual(js("document.querySelector('#frame img').naturalWidth"), 1700)
        self.assertTrue(js("widths.every(width => width >= 1600)"))
        self.assertEqual(w.current_index(), 1)
        with patch("travel_photo_mapper.ui.main_window.PhotoViewer.show") as show:
            js("document.querySelector('#original').click()")
            wait_for(lambda: show.called)
            viewer = w._photo_viewer
            wait_for(lambda: viewer.actual_btn.isEnabled())
            self.assertEqual(viewer.canvas._source.width(), 1700)
            QTest.keyClick(viewer.canvas, Qt.Key.Key_Right)
            self.assertEqual(viewer.position, 2)
            viewer.close()
        w.switch_view("map")

    def test_home_never_shows_a_standalone_window(self):
        shown = []

        class WindowObserver(QObject):
            def eventFilter(self, obj, event):
                if event.type() == QEvent.Type.Show and isinstance(obj, QWidget) and obj.isWindow():
                    shown.append(obj.metaObject().className())
                return False

        w = self.window()
        w._startup_update_scheduled = True
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        w.show()
        observer = WindowObserver()
        APP.installEventFilter(observer)
        try:
            w.navigation["home"].click()
            APP.processEvents()
            self.assertTrue(w.home.search.isHidden())
            self.service.save("Roma", self.folder, {})
            for view in ("map", "stats", "home"):
                w.navigation[view].click()
                w.navigation["home"].click()
                APP.processEvents()
                self.assertTrue(w.home.search.isVisible())
                self.assertIs(w.home.search.window(), w)
        finally:
            APP.removeEventFilter(observer)
        self.assertEqual(shown, [])

    def test_saved_trip_cards_search_and_cover_fallback(self):
        rome = self.service.save("Roma", self.folder, {"cover": "../unsafe.jpg", "selected_path": "shot-1.jpg"})
        self.service.save("Milano", self.folder, {})
        self.assertEqual(cover_path(rome), self.photos[1].path)
        w = self.window()
        w.switch_view("home")
        home = w.home
        home.search.setText("ROMA")
        self.assertEqual([card.trip.name for card in home.cards], ["Roma"])
        wait_for(lambda: not home.cards[0].cover.isNull())
        opened = []
        home.requested.disconnect()
        home.requested.connect(opened.append)
        home.cards[0].click()
        self.assertEqual(opened, [rome])
        home.search.setText("xyz")
        self.assertFalse(home.cards)
        dialog = SavedTripsDialog(self.service)
        dialog.search.setText("Roma")
        self.assertEqual(dialog._current(), rome)
        dialog.search.setText("xyz")
        self.assertFalse(dialog.open_button.isEnabled())
        self.assertIsNone(dialog._current())
        dialog.close()

    def test_viewer_native_pixel_size_and_fit(self):
        canvas = PhotoCanvas()
        canvas.resize(540, 360)
        canvas.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        canvas.show()
        pixmap = QPixmap(2200, 1200)
        pixmap.fill(Qt.GlobalColor.white)
        canvas.set_pixmap(pixmap)
        wait_for(lambda: not canvas._refine.isActive())
        self.assertAlmostEqual(canvas._item.pixmap().width(),
                               canvas.viewport().width() * canvas.devicePixelRatioF(), delta=1)
        canvas.actual_size()
        self.assertAlmostEqual(canvas.transform().m11() * canvas.devicePixelRatioF(), 1.0)
        self.assertEqual(canvas._item.pixmap().width(), 2200)
        canvas.zoom_by(1.25)
        self.assertAlmostEqual(canvas.transform().m11() * canvas.devicePixelRatioF(), 1.25)
        canvas.close()

    def test_detail_preview_tracks_display_density(self):
        w = self.window()
        w.preview.resize(310, 200)
        w._preview_source = QPixmap(1600, 800)
        w._preview_source.fill(Qt.GlobalColor.white)
        with patch.object(w.preview, "devicePixelRatioF", return_value=2.0):
            APP.sendEvent(w.preview, QEvent(QEvent.Type.DevicePixelRatioChange))
        pixmap = w.preview.pixmap()
        self.assertEqual(pixmap.devicePixelRatioF(), 2.0)
        self.assertEqual(pixmap.width(), w.preview.contentsRect().width() * 2)
        self.assertEqual(pixmap.height() * 2, pixmap.width())

    def test_map_card_opens_only_a_visible_photo(self):
        w = self.window()
        w.switch_view("map")
        with patch.object(w, "open_photo_viewer") as open_view:
            w._open_map_original(1)
            open_view.assert_called_once()
            self.assertEqual(w.current_index(), 1)
            w.search_edit.setText("shot-0")
            wait_for(lambda: w.visible_indices == [0])
            w._open_map_original(1)
            open_view.assert_called_once()

    def test_fast_selection_only_latest_preview_can_replace_current_image(self):
        w = self.window()
        w.switch_view("map")
        with patch.object(w._preview_pool, "start") as start:
            w.select_original_index(1)
            previous = w._preview_generation
            w.select_original_index(2)
            start.assert_not_called()
            wait_for(lambda: start.called)
            self.assertEqual(start.call_count, 1)
            self.assertEqual(start.call_args.args[0].path, self.photos[2].path)
            current = QImage(44, 30, QImage.Format.Format_RGB32)
            stale = QImage(90, 60, QImage.Format.Format_RGB32)
            w._preview_ready(w._preview_generation, 2, current)
            w._preview_ready(previous, 1, stale)
            self.assertEqual(w._preview_source.width(), 44)

    def test_visible_cells_take_priority_and_old_images_are_released(self):
        w = self.window(self.photos * 120)
        w._startup_update_scheduled = True
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        w.show()
        w.switch_view("map")
        wait_for(lambda: not w.photo_list.item(0).icon().isNull())
        self.assertLess(len(w._queued), 120)
        w.photo_list.scrollToBottom()
        wait_for(lambda: not w.photo_list.item(359).icon().isNull())
        self.assertTrue(w.photo_list.item(0).icon().isNull())
        self.assertLessEqual(len(w._running_thumbs), 3)
        w.search_edit.setText("shot-1")
        w.apply_filter()
        wait_for(lambda: len(w._running_thumbs) == 0 and bool(w._queued))
        self.assertTrue(w._queued.issubset(w.visible_indices))

    def test_dark_playback_icons_use_visible_foreground(self):
        w = self.window()
        w.theme.setCurrentIndex(w.theme.findData("dark"))
        for button in (w.play_btn, w.next_btn, w.prev_btn, w.viewer_btn):
            image = button.icon().pixmap(32, 32).toImage()
            self.assertTrue(any(
                image.pixelColor(x, y).alpha() > 150 and image.pixelColor(x, y).lightness() > 200
                for y in range(image.height()) for x in range(image.width())
            ))

    def test_views_share_favorites_filters_and_original_selection(self):
        window = self.window()
        window.select_original_index(1)
        window.star.click()
        window.cover_btn.click()
        window.favorite_filter.click()
        self.assertNotIn("photos", window.navigation)
        for key in ("album", "stats", "map"):
            window.navigation[key].click()
            self.assertEqual(window.view, key)
            self.assertEqual(window.visible_indices, [1])
            self.assertEqual(window.current_index(), 1)
            self.assertEqual(window._photos_for_export(), [self.photos[1]])
        window.switch_view("home")
        trip, = self.service.list_trips()
        self.assertEqual(trip.state["cover"], "shot-1.jpg")
        self.assertTrue(trip.state["edits"]["shot-1.jpg"]["favorite"])
        window.switch_view("map")
        window.star.click()
        self.assertEqual(window.visible_indices, [])
        self.assertFalse(window.star.isEnabled())
        window.reset_btn.click()
        self.assertEqual(len(window.visible_indices), 3)

    def test_tags_notes_and_manual_position_survive_reordering_without_touching_files(self):
        window = self.window()
        photo = self.photos[0]
        before = photo.path.read_bytes()
        def accept(dialog):
            dialog.tags.setText("Lago, blu, Lago")
            dialog.note.setText("Al tramonto")
            return QDialog.DialogCode.Accepted
        with patch.object(EditPhoto, "exec", accept):
            window.pick_btn.setChecked(True)
            window.position_clicked(0, -4.25)
        self.assertEqual(window.edits.get(0)["tags"], ["Lago", "blu"])
        self.assertEqual(window.photos[0].latitude, 0)
        self.assertEqual(window.photos[0].longitude, -4.25)
        self.assertEqual(photo.latitude, 41.9)
        self.assertEqual(photo.path.read_bytes(), before)
        second = MainWindow()
        self.windows.append(second)
        second._current_folder = self.folder
        second._pending_trip, = self.service.list_trips()
        second.on_scan_finished(self.photos[::-1], 3, 0)
        for query in ("LAGO", "tramonto"):
            second.search_edit.setText(query)
            second.apply_filter()
            self.assertEqual(second.visible_indices, [2])
            self.assertEqual(second._photos_for_export()[0].latitude, 0)
        with patch.object(EditPhoto, "exec", lambda d: d.mode.setCurrentIndex(0) or QDialog.DialogCode.Accepted):
            second.edit_photo()
        self.assertEqual(second.photos[2].latitude, 41.9)

    def test_gpx_match_requires_confirmation_and_track_survives_source_removal(self):
        path = self.root / "sample.gpx"
        path.write_text(GPX)
        photo = self.photos[1]
        photo.latitude = photo.longitude = None
        photo.taken_at = datetime(2026, 4, 4, 10, 1)
        photo.taken_at_source = "exif"
        window = self.window()
        window.load_track(path)
        self.assertFalse(window.route_check.isChecked())
        with patch("travel_photo_mapper.ui.journey_actions.QInputDialog.getInt", return_value=(120, True)), \
             patch.object(QMessageBox, "question", side_effect=[QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes]):
            window.match_track()
            self.assertFalse(window.photos[1].has_gps)
            window.match_track()
            self.assertAlmostEqual(window.photos[1].latitude, 45.01)
        path.unlink()
        second = MainWindow()
        self.windows.append(second)
        second._current_folder = self.folder
        second._pending_trip, = self.service.list_trips()
        second.on_scan_finished(self.photos, 3, 0)
        self.assertEqual(second.track.name, "sample.gpx")
        second.remove_track()
        self.assertIsNone(second.track)
        self.assertAlmostEqual(second.photos[1].latitude, 45.01)

    def test_legacy_trip_without_edits_loads_and_preserves_filters(self):
        window = MainWindow()
        self.windows.append(window)
        self.assertEqual(window.view, "home")
        window._current_folder = self.folder
        window._pending_trip = self.service.save(
            "Old", self.folder, {"search": "shot-2", "heatmap": True, "route": False}
        )
        window.on_scan_finished(self.photos, 3, 0)
        self.assertEqual(window.visible_indices, [2])
        self.assertFalse(window.route_check.isChecked())
        self.assertNotIn("heatmap", window._trip_state())
        self.assertEqual(window.edits.entries, {})
        window.theme.setCurrentIndex(window.theme.findData("dark"))
        self.assertEqual(self.settings.value("theme"), "dark")
        window.language_combo.setCurrentIndex(window.language_combo.findData("it"))
        self.assertEqual(window.navigation["stats"].text(), "Statistiche")

    def test_timeline_tab_toggles_map_space_and_pauses_without_resetting(self):
        window = self.window()
        window._startup_update_scheduled = True
        window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        window.show()
        APP.processEvents()
        tab = window.timeline_toggle
        self.assertTrue(tab.isVisible())
        self.assertFalse(window.timeline_panel.isVisible())
        self.assertEqual(tab.accessibleName(), tr("timeline.expand"))
        height = window.splitter.height()
        tab.click()
        APP.processEvents()
        self.assertTrue(window.timeline.isVisible())
        self.assertLess(window.splitter.height(), height)
        self.assertEqual(tab.accessibleName(), tr("timeline.collapse"))
        window.select_original_index(1)
        window.timeline_zoom_in_btn.click()
        zoom = window.timeline.session_view()
        window.play_btn.click()
        self.assertTrue(window.play_timer.isActive())
        tab.click()
        APP.processEvents()
        self.assertFalse(window.play_timer.isActive())
        self.assertEqual(window.splitter.height(), height)
        self.assertFalse(window.timeline.isVisible())
        window.switch_view("stats")
        self.assertFalse(tab.isVisible())
        window.switch_view("map")
        self.assertFalse(window.timeline_panel.isVisible())
        tab.click()
        self.assertTrue(window.timeline.isVisible())
        self.assertEqual(window.timeline.session_view(), zoom)
        self.assertEqual(window.current_index(), 1)

    def test_saved_session_restores_filters_selection_timeline_and_playback(self):
        first = self.window()
        first.search_edit.setText("shot")
        first.day_filter.setCurrentIndex(1)
        first.stage_filter.setCurrentIndex(1)
        first.gps_filter.setCurrentIndex(first.gps_filter.findData(True))
        first.route_check.setChecked(False)
        first.play_speed.setCurrentIndex(first.play_speed.findData(500))
        first.apply_filter()
        first.select_original_index(1)
        first.timeline_toggle.click()
        first.timeline.zoom_in()
        state = first._trip_state()
        with patch("travel_photo_mapper.ui.main_window.QInputDialog.getText", return_value=("Summer in Rome", True)):
            first.save_trip_clicked()
        self.assertEqual(len(self.service.list_trips()), 1)
        trip = self.service.list_trips()[0]
        self.assertEqual(trip.state, state)

        second = MainWindow()
        self.windows.append(second)
        second._current_folder = self.folder
        second._pending_trip = trip
        second.on_scan_finished(self.photos, 3, 0)
        self.assertEqual(second._trip_state(), state)
        self.assertFalse(second.timeline_toggle.isChecked())
        self.assertTrue(second.timeline_panel.isHidden())
        self.assertIn("Summer in Rome", second.windowTitle())
        second.search_edit.setText("shot-2")
        second.apply_filter()
        second.close()
        self.assertEqual(self.service.list_trips()[0].state["selected_path"], "shot-2.jpg")

    def test_session_selection_survives_reordering_and_removed_files(self):
        window = self.window()
        window.select_original_index(2)
        state = window._trip_state()
        reordered = self.window([self.photos[2], self.photos[0]])
        reordered._restore_trip_state(state)
        self.assertEqual(reordered.photo_list.currentRow(), 0)
        self.assertEqual(reordered._trip_state()["selected_path"], "shot-2.jpg")
        missing = self.window([self.photos[0]])
        missing._restore_trip_state(state)
        self.assertEqual(missing.photo_list.currentRow(), 0)

    def test_scan_worker_is_retained_until_cache_cleanup_finishes(self):
        window = self.window()
        other = self.root / "other"
        other.mkdir()
        release = Event()

        class SlowClosingCache(CacheService):
            def close(self):
                release.wait(timeout=8)
                super().close()

        with patch("travel_photo_mapper.services.photo_scanner.CacheService",
                   side_effect=lambda folder: SlowClosingCache(folder, self.root / "cache")):
            window.load_folder(other)
            try:
                wait_for(lambda: window.progress.isHidden() and not window.photos)
                self.assertIsNotNone(window._worker)
                self.assertTrue(window._thread.isRunning())
            finally:
                release.set()
            wait_for(lambda: window._thread is None)
            self.assertIsNone(window._worker)

    def test_switch_saved_trips_restores_one_filtered_map_without_focusing_saved_photo(self):
        window = self.window()
        other = self.root / "other"
        other.mkdir()
        for photo in self.photos:
            (other / photo.filename).write_bytes(photo.path.read_bytes())
        track = {"name": "route.gpx", "segments": [[[45, 9, None, None], [46, 10, None, None]]]}
        first = self.service.save("Mountains", self.folder, {
            "selected_path": "shot-2.jpg", "route": False, "track": track,
            "edits": {f"shot-{i}.jpg": {"gps": [45 + i / 10, 9]} for i in range(3)},
        })
        second = self.service.save("Coast", other, {
            "selected_path": "shot-2.jpg", "route": True, "favorites": True,
            "edits": {f"shot-{i}.jpg": {"gps": [41 + i / 10, 12], "favorite": i != 1}
                      for i in range(3)},
        })
        rendered = []

        def capture(photos, indices):
            if photos:
                rendered.append([(photos[i].filename, photos[i].longitude) for i in indices])

        with patch("travel_photo_mapper.services.photo_scanner.CacheService",
                   side_effect=lambda folder: CacheService(folder, self.root / "cache")), \
             patch.object(window.map_widget, "focus_photo") as focus, \
             patch.object(window.map_widget, "set_photos", side_effect=capture), \
             patch.object(window.map_widget, "set_route_visible") as route, \
             patch.object(window.map_widget, "set_track", create=True) as gpx:
            for trip in (first, second, first):
                rendered.clear()
                if trip is second:
                    window.switch_view("home")
                window.reopen(trip)
                wait_for(lambda: window._thread is None)
                self.assertEqual(window._active_trip.id, trip.id)
                self.assertEqual(window.photos[window.current_index()].filename, "shot-2.jpg")
                indices = (0, 2) if trip is second else (0, 1, 2)
                self.assertEqual(rendered, [[(f"shot-{i}.jpg", 12 if trip is second else 9)
                                             for i in indices]])
                route.assert_called_with(trip is second)
                gpx.assert_called_with([] if trip is second else [[[45, 9], [46, 10]]])
                focus.assert_not_called()
            window.photo_list.setCurrentRow(0)
            focus.assert_called_once_with(window.visible_indices[0])

    def test_fresh_folder_load_clears_search_and_saves_active_session(self):
        window = self.window()
        window.search_edit.setText("shot-1")
        window.apply_filter()
        window._active_trip = self.service.save("Rome", self.folder, {})
        window.timeline_toggle.click()
        other = self.root / "other"
        other.mkdir()
        with patch("travel_photo_mapper.services.photo_scanner.CacheService", side_effect=lambda folder: CacheService(folder, self.root / "cache")):
            window.load_folder(other)
            wait_for(lambda: window._thread is None)
        self.assertEqual(window.search_edit.text(), "")
        self.assertFalse(window.timeline_toggle.isChecked())
        self.assertEqual(window.photos, [])
        self.assertIsNone(window._active_trip)
        self.assertEqual(self.service.list_trips()[0].state["search"], "shot-1")

    def test_trip_dialog_rename_and_remove_do_not_touch_photos(self):
        trip = self.service.save("Old name", self.folder, {"search": "shot"})
        dialog = SavedTripsDialog(self.service)
        with patch("travel_photo_mapper.ui.saved_trips_dialog.QInputDialog.getText", return_value=("New name", True)):
            dialog._rename()
        self.assertEqual(self.service.list_trips()[0].id, trip.id)
        self.assertEqual(self.service.list_trips()[0].name, "New name")
        with patch("travel_photo_mapper.ui.saved_trips_dialog.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
            dialog._remove()
        self.assertEqual(self.service.list_trips(), [])
        self.assertEqual(len(list(self.folder.glob("*.jpg"))), 3)
        self.assertFalse(dialog.open_button.isEnabled())

    def test_album_export_uses_only_filtered_photos_without_requiring_gps(self):
        window = self.window()
        window.search_edit.setText("shot-1")
        window.apply_filter()
        dialog = AlbumExportDialog("My trip", 1, str(self.root))
        dialog.gps_check.setChecked(False)
        with patch("travel_photo_mapper.ui.main_window.AlbumExportDialog", return_value=dialog), \
             patch.object(dialog, "exec", return_value=QDialog.DialogCode.Accepted), \
             patch("travel_photo_mapper.ui.main_window.QMessageBox.question", return_value=QMessageBox.StandardButton.No):
            window.export_album_clicked()
            wait_for(lambda: window._album_thread is None)
        document = (self.root / "album-My-trip/index.html").read_text(encoding="utf-8")
        self.assertIn("shot-1.jpg", document)
        self.assertNotIn("shot-0.jpg", document)
        self.assertNotIn("shot-2.jpg", document)
        self.assertTrue(window.export_album_btn.isEnabled())
        self.assertIsNone(window._album_progress)

    def test_cancelled_and_failed_scan_do_not_overwrite_saved_trip(self):
        window = self.window()
        trip = self.service.save("Rome", self.folder, {"search": "before"})
        window._pending_trip = trip
        window.on_scan_cancelled()
        self.assertIsNone(window._pending_trip)
        window._pending_trip = trip
        window.on_scan_failed("Test failure")
        self.assertIsNone(window._pending_trip)
        self.assertEqual(self.service.list_trips()[0], trip)


class BlockNetwork(QWebEngineUrlRequestInterceptor):
    def __init__(self):
        super().__init__()
        self.blocked = []

    def interceptRequest(self, info):
        if info.requestUrl().scheme() in ("http", "https"):
            self.blocked.append(info.requestUrl().toString())
            info.block(True)


class AlbumRendererTests(unittest.TestCase):
    def test_offline_album_opens_images_navigates_and_handles_unavailable_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.jpg"
            Image.new("RGB", (100, 70), "gold").save(source)
            filename = '<script>alert("x")</script>.jpg'
            photos = [PhotoInfo(source, filename, latitude=41.9, longitude=12.5),
                      PhotoInfo(source, "second.jpg")]
            path = export_html_album(root / "album", "Rome <2026>", photos, language="en")
            view = QWebEngineView()
            view.resize(1200, 900)
            view.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
            # Model a standalone browser opening the exported folder, with all network traffic intercepted.
            view.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
            view.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
            view.show()
            blocker = BlockNetwork()
            view.page().profile().setUrlRequestInterceptor(blocker)

            def evaluate(script):
                result = []
                view.page().runJavaScript(script, 0, result.append)
                wait_for(lambda: bool(result))
                return result[0]

            try:
                loaded = []
                view.loadFinished.connect(loaded.append)
                view.load(QUrl.fromLocalFile(str(path)))
                wait_for(lambda: bool(loaded))
                self.assertTrue(loaded[0])
                self.assertEqual(evaluate("document.querySelector('h1').textContent"), "Rome <2026>")
                wait_for(lambda: evaluate("Array.from(document.querySelectorAll('.card img')).every(img => img.complete && img.naturalWidth > 0)"))
                self.assertEqual(blocker.blocked, [])
                view.resize(390, 900)
                wait_for(lambda: evaluate("window.innerWidth <= 390"))
                self.assertTrue(evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"))
                evaluate("document.querySelector('.card').click()")
                self.assertTrue(evaluate("document.getElementById('viewer').open"))
                self.assertIn(filename, evaluate("document.getElementById('viewer-caption').textContent"))
                evaluate("document.getElementById('next').click()")
                self.assertEqual(evaluate("document.getElementById('viewer-count').textContent"), "2 / 2")
                evaluate("document.getElementById('viewer').dispatchEvent(new KeyboardEvent('keydown', {key:'ArrowLeft'}))")
                self.assertEqual(evaluate("document.getElementById('viewer-count').textContent"), "1 / 2")
                evaluate("document.getElementById('close-viewer').click()")
                self.assertFalse(evaluate("document.getElementById('viewer').open"))
                evaluate("document.getElementById('load-map').click()")
                wait_for(lambda: bool(blocker.blocked))
                wait_for(lambda: evaluate("!document.getElementById('load-map').disabled"))
                self.assertIn("Map unavailable", evaluate("document.getElementById('map-status').textContent"))
                blocked_count = len(blocker.blocked)
                evaluate("document.getElementById('load-map').click()")
                wait_for(lambda: len(blocker.blocked) > blocked_count)
                wait_for(lambda: evaluate("!document.getElementById('load-map').disabled"))
                evaluate("document.querySelector('.card').click()")
                self.assertTrue(evaluate("document.getElementById('viewer').open"))
                self.assertFalse(any('tile.openstreetmap.org' in url for url in blocker.blocked))
            finally:
                view.page().profile().setUrlRequestInterceptor(None)
                view.close()
                view.deleteLater()
                APP.processEvents()
