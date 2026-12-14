from pathlib import Path
from xml.etree.ElementTree import ParseError

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QInputDialog, QMessageBox, QStyle,
)

from travel_photo_mapper.i18n import tr
from travel_photo_mapper.services.track_service import Track
from travel_photo_mapper.services.trip_service import build_stages
from travel_photo_mapper.ui.journey_views import EditPhoto
from travel_photo_mapper.ui.album_view import AlbumView
from travel_photo_mapper.ui.theme import stylesheet, control_icon


class JourneyActions:
    """Navigation, geotagging and persistent trip edits for the desktop window."""

    def _theme_changed(self, *_):
        theme = self.theme.currentData()
        self.settings.setValue("theme", theme)
        dark = theme == "dark" or (theme == "auto" and
                                  QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark)
        self.timeline.setProperty("dark", dark)
        self.timeline.update()
        self.photo_list.setProperty("dark", dark)
        self.setStyleSheet(stylesheet(dark))
        self.update_toast.set_dark(dark)
        if hasattr(self.map_widget, "set_dark"):
            self.map_widget.set_dark(dark)
        for button, standard in (
            (self.prev_btn, QStyle.StandardPixmap.SP_MediaSkipBackward),
            (self.next_btn, QStyle.StandardPixmap.SP_MediaSkipForward),
            (self.viewer_btn, QStyle.StandardPixmap.SP_TitleBarMaxButton),
            (self.cancel_btn, QStyle.StandardPixmap.SP_DialogCancelButton),
        ):
            button.setIcon(control_icon(self, standard, dark))
        self._set_playback_icon(self.play_timer.isActive())
        if self.album_view:
            self.album_view.set_dark(dark)

    def _translate_views(self):
        for key, btn in self.navigation.items():
            btn.setText(tr("v2."+key))
        for i in range(self.theme.count()):
            self.theme.setItemText(i, tr("v2."+self.theme.itemData(i)))
        self.theme.setToolTip(tr("v2.theme"))
        self.export_menu.setText(tr("album.export") + " ▾")
        self.trips_btn.setText(tr("trips.menu") + " ▾")
        self.favorite_filter.setText("★  " + tr("v2.favorites"))
        self.reset_btn.setToolTip(tr("v2.reset"))
        self.detail_toggle.setText(tr("v2.details"))
        self.track_btn.setText(tr("v2.track") + " ▾")
        self.import_action.setText(tr("v2.import"))
        self.match_action.setText(tr("v2.match"))
        self.remove_action.setText(tr("v2.remove"))
        self.search_edit.setPlaceholderText(tr("v2.search"))
        self.edit_btn.setText(tr("v2.edit"))
        self.pick_btn.setText(tr("v2.pick"))
        self.cover_btn.setToolTip(tr("v2.cover"))
        self.cover_btn.setAccessibleName(tr("v2.cover"))
        self.no_results.setText(tr("v2.none"))
        self._refresh_edit_buttons()
        self._refresh_track()

    def switch_view(self, view):
        if view == "home" and self.view != "home" and not self._save_active_trip():
            self.navigation[self.view].setChecked(True)
            return
        previous = self.view
        if previous == "map" and view != "map" and self.detail_toggle.isChecked():
            self._map_layout = self.splitter.saveState()
        self.view = view
        self.navigation[view].setChecked(True)
        self.pick_btn.setChecked(False)
        home = view == "home"
        if view != "map":
            self.play_timer.stop()
            self._set_playback_icon(False)
        self.home.setVisible(home)
        self.context.setVisible(not home)
        self.filters.setVisible(not home)
        self.stats.setVisible(view == "stats")
        self.splitter.setVisible(view == "map")
        self.splitter.widget(2).setVisible(self.detail_toggle.isChecked())
        self.detail_toggle.setVisible(view == "map")
        self.timeline_toggle.setVisible(view == "map")
        self.timeline_panel.setVisible(view == "map" and self.timeline_toggle.isChecked())
        self.gallery_title.setText(tr("gallery.title"))
        if view == "album":
            self.refresh_album()
        elif self.album_view and previous == "album":
            self.album_view.bridge.reset()
            self.album_view.hide()
            self.album_view.deleteLater()
            self.album_view = None
        if home:
            try:
                self.home.refresh(self.trip_service.list_trips(), bool(self.photos))
            except Exception as exc:
                self.home.refresh([], bool(self.photos))
                self.statusBar().showMessage(str(exc))
        if view == "stats":
            self.refresh_stats()
        if view == "map":
            self.sync_map()
            self.queue_thumbnails()
        if view == "map" and previous != "map":
            if self._map_layout:
                self.splitter.restoreState(self._map_layout)
            else:
                self.splitter.setSizes([315, max(300, self.width()-680), 335])
            self.splitter.widget(2).setVisible(self.detail_toggle.isChecked())
        if self.photo_list.currentItem():
            self.photo_list.scrollToItem(self.photo_list.currentItem())
        self._start_preview()

    def _album_cover_row(self):
        if self.cover:
            for row, index in enumerate(self.visible_indices):
                if self.edits.keys[index] == self.cover:
                    return row
        return 0

    def refresh_album(self):
        if self.album_view is None:
            self.album_view = AlbumView(self.centralWidget())
            self.content_layout.addWidget(self.album_view, 1)
            self.album_view.bridge.selected.connect(self.select_original_index)
            self.album_view.bridge.original.connect(self.open_photo_viewer)
        self.album_view.display(self.trip_name.text(), self.photos, self.visible_indices,
                                self.photo_list.property("dark"), self._album_cover_row())
        self.album_view.show()
        if self.update_toast.isVisible():
            self.update_toast.raise_()

    def reset_search(self):
        self.search_edit.clear()
        self.filter_timer.stop()
        self.favorite_filter.setChecked(False)
        for combo in (self.day_filter, self.stage_filter, self.gps_filter):
            combo.blockSignals(True)
            combo.setCurrentIndex(0)
            combo.blockSignals(False)
        self.apply_filter()

    def refresh_stats(self):
        photos = self._photos_for_export()
        count = sum(bool(self.edits.get(i).get("favorite")) for i in self.visible_indices)
        self.stats.refresh(photos, self.track, count,
                           self._format_size(sum(p.file_size or 0 for p in photos)))

    def current_index(self):
        item = self.photo_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _refresh_edit_buttons(self):
        i = self.current_index()
        for btn in (self.star, self.edit_btn, self.cover_btn, self.pick_btn):
            btn.setEnabled(i is not None)
        entry = self.edits.get(i) if i is not None else {}
        self.star.setText(("★ " if entry.get("favorite") else "☆ ") + tr("v2.favorite"))
        tags = ", ".join(entry.get("tags", []))
        note = entry.get("note", "")
        self.tag_label.setText("   ·   ".join(filter(None, (tags, note))))
        self.tag_label.setToolTip(self.tag_label.text())
        self.tag_label.setVisible(bool(self.tag_label.text()))

    def _commit_edits(self, gps=False, *, refresh=True):
        if gps:
            self.stages = build_stages(self.photos)
            self._populate_stage_filter()
            self._set_trip_summary(len({p.taken_at.date() for p in self.photos if p.taken_at}),
                                   len(self.stages))
            if self._counter_state[0] == "summary":
                self._counter_state[1]["gps_count"] = sum(p.has_gps for p in self.photos)
                self._refresh_counter()
        if refresh:
            timeline = self.timeline.session_view()
            self.apply_filter()
            self.timeline.restore_session_view(timeline)
        if self._active_trip is None:
            try:
                self._active_trip = self.trip_service.save(
                    self._current_folder.name or str(self._current_folder), self._current_folder,
                    self._trip_state())
                self._update_trip_title()
                self.statusBar().showMessage(tr("trips.saved"), 7000)
            except Exception as exc:
                QMessageBox.critical(self, tr("dialog.error"), str(exc))
        else:
            self._save_active_trip()

    def toggle_favorite(self):
        i = self.current_index()
        if i is not None:
            favorite = not self.edits.get(i).get("favorite")
            self.edits.update(i, favorite=favorite)
            # Unfiltered starring only affects this cell, not the map or timeline.
            if not self.favorite_filter.isChecked():
                item = self._items_by_index[i]
                item.setText("★ " + item.text() if favorite else item.text().removeprefix("★ "))
                self._refresh_edit_buttons()
            self._commit_edits(refresh=self.favorite_filter.isChecked())

    def set_cover(self):
        i = self.current_index()
        if i is not None:
            self.cover = self.edits.keys[i]
            self._commit_edits(refresh=False)
            self.statusBar().showMessage(tr("v2.cover") + " · " + self.photos[i].filename, 4000)

    def toggle_pick(self, checked):
        self.statusBar().showMessage(tr("v2.click") if checked else "")

    def position_clicked(self, lat, lon):
        if self.pick_btn.isChecked():
            self.pick_btn.setChecked(False)
            self.edit_photo((lat, lon))

    def edit_photo(self, position=None):
        i = self.current_index()
        if i is None:
            return
        self.play_timer.stop()
        self._set_playback_icon(False)
        dialog = EditPhoto(self.photos[i], self.edits.get(i), self, position)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            old = self.edits.get(i).get("gps")
            self.edits.update(i, **dialog.changes())
            self.photos[i] = self.edits.photo(i)
            self._commit_edits(old != self.edits.get(i).get("gps"))

    def _refresh_track(self):
        self.track_label.setVisible(bool(self.track))
        self.match_action.setEnabled(bool(self.track))
        self.remove_action.setEnabled(bool(self.track))
        if self.track:
            self.track_label.setText(f"●  {self.track.name}    ·    {self.track.metrics()[0]:.2f} km")
        if hasattr(self.map_widget, "set_track"):
            self.map_widget.set_track(self.track.coordinates() if self.track else [])
        self.map_home_btn.setEnabled(bool(self.track) or any(self.photos[i].has_gps for i in self.visible_indices))

    def import_track(self):
        name, _ = QFileDialog.getOpenFileName(self, tr("v2.import"), "", "GPX (*.gpx *.GPX)")
        if not name:
            return
        self.load_track(Path(name))

    def load_track(self, path):
        try:
            self.track = Track.read(path)
        except (ValueError, TypeError, ParseError, OSError, OverflowError, LookupError):
            QMessageBox.warning(self, tr("v2.track"), tr("v2.invalid"))
            return
        self.route_check.setChecked(False)
        self._refresh_track()
        self._commit_edits()
        self.switch_view("map")
        self.map_widget.fit_all_photos()

    def remove_track(self):
        self.track = None
        self.route_check.setChecked(True)
        self._refresh_track()
        self._commit_edits()

    def match_track(self):
        offset, ok = QInputDialog.getInt(self, tr("v2.track"), tr("v2.offset"),
                                         self.settings.value("utc_offset", 0, type=int), -1440, 1440)
        if not ok:
            return
        self.settings.setValue("utc_offset", offset)
        matches = self.track.matches(self.photos, offset)
        if not matches:
            QMessageBox.information(self, tr("v2.track"), tr("v2.nomatch"))
            return
        if QMessageBox.question(self, tr("v2.track"), tr("v2.confirm", count=len(matches))) != QMessageBox.StandardButton.Yes:
            return
        for i, coords in matches.items():
            self.edits.update(i, gps=list(coords), source="GPX")
            self.photos[i] = self.edits.photo(i)
        self._commit_edits(gps=True)

    def dragEnterEvent(self, event):
        urls = event.mimeData().urls()
        if len(urls) == 1 and urls[0].isLocalFile() and self._thread is None:
            path = Path(urls[0].toLocalFile())
            if path.is_dir() or (self.photos and path.suffix.lower() == ".gpx"):
                event.acceptProposedAction()

    def dropEvent(self, event):
        path = Path(event.mimeData().urls()[0].toLocalFile())
        if path.is_dir():
            self.load_folder(path)
        elif self.photos and path.suffix.lower() == ".gpx":
            self.load_track(path)
        event.acceptProposedAction()
