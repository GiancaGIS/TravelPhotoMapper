from __future__ import annotations

from bisect import bisect_left
from datetime import date
from pathlib import Path

from PySide6.QtCore import QEvent, QSettings, Qt, QThread, QThreadPool, QSize, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QCloseEvent, QDesktopServices, QIcon, QKeyEvent, QPixmap, QShortcut, QKeySequence
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QFileDialog, QHBoxLayout, QVBoxLayout, QPushButton,
    QLabel, QListWidget, QListWidgetItem, QSplitter, QLineEdit, QFrame,
    QProgressBar, QMessageBox, QScrollArea, QGridLayout, QComboBox, QCheckBox,
    QListView, QAbstractItemView, QStyle, QInputDialog, QMenu, QToolButton,
    QDialog, QProgressDialog, QSizePolicy, QButtonGroup, QApplication,
)

from travel_photo_mapper.app_info import APP_AUTHOR, APP_NAME, APP_VERSION
from travel_photo_mapper.i18n import LANGUAGES, detect_system_language, get_language, set_language, tr, trn
from travel_photo_mapper.models.photo import PhotoInfo
from travel_photo_mapper.services.photo_scanner import PhotoScannerWorker
from travel_photo_mapper.services.thumbnail_worker import ThumbnailWorker
from travel_photo_mapper.services.trip_service import build_stages, TripStage
from travel_photo_mapper.services.export_service import export_geojson, export_gpx
from travel_photo_mapper.services.saved_trip_service import SavedTrip, SavedTripService
from travel_photo_mapper.services.html_album_service import AlbumExportWorker, available_album_folder
from travel_photo_mapper.services.update_service import UpdateChecker, UpdateResult
from travel_photo_mapper.ui.saved_trips_dialog import SavedTripsDialog
from travel_photo_mapper.ui.album_export_dialog import AlbumExportDialog
from travel_photo_mapper.ui.map_widget import MapWidget
from travel_photo_mapper.ui.basemap_button import BasemapButton
from travel_photo_mapper.ui.photo_viewer import PhotoViewer
from travel_photo_mapper.ui.timeline_widget import TimelineWidget
from travel_photo_mapper.ui.update_toast import UpdateToast
from travel_photo_mapper.services.track_service import Track
from travel_photo_mapper.ui.journey_views import Home, Statistics, PhotoDelegate
from travel_photo_mapper.ui.journey_actions import JourneyActions
from travel_photo_mapper.ui.theme import control_icon
from travel_photo_mapper.services.photo_edits import PhotoEdits


class ClickableLabel(QLabel):
    double_clicked = Signal()
    resized = Signal()

    def event(self, event):
        handled = super().event(event)
        if event.type() == QEvent.Type.DevicePixelRatioChange:
            self.resized.emit()
        return handled

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.resized.emit()

    def mouseDoubleClickEvent(self, event):
        self.double_clicked.emit()
        event.accept()


class MainWindow(JourneyActions, QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        self.resize(1580, 940)
        self.settings = QSettings()
        saved_language = self.settings.value("language", "", type=str)
        set_language(saved_language if saved_language in LANGUAGES else detect_system_language())

        self.photos: list[PhotoInfo] = []
        self.visible_indices: list[int] = []
        self.stages: list[TripStage] = []
        self._thread: QThread | None = None
        self._worker: PhotoScannerWorker | None = None
        self._play_pos = 0
        self._thumbnail_generation = 0
        self._items_by_index: dict[int, QListWidgetItem] = {}
        self._thumbnail_pool = QThreadPool(self)
        self._thumbnail_pool.setMaxThreadCount(3)
        self._preview_pool = QThreadPool(self)
        self._preview_pool.setMaxThreadCount(1)
        self._preview_generation = 0
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.timeout.connect(self._load_preview)
        self._gallery_window = set()
        self._photo_viewer: PhotoViewer | None = None
        self._preview_source = QPixmap()
        self._suppress_map_focus = False
        self._map_dirty = False
        self._counter_state: tuple[str, dict] = ("status", {"key": "counter.empty"})
        self.trip_service = SavedTripService()
        self._current_folder: Path | None = None
        self._active_trip: SavedTrip | None = None
        self._pending_trip: SavedTrip | None = None
        self._album_thread: QThread | None = None
        self._album_worker: AlbumExportWorker | None = None
        self._album_progress: QProgressDialog | None = None
        self._close_after_export = False
        self.update_checker = UpdateChecker(self)
        self.update_checker.finished.connect(self._on_update_result)
        self._startup_update_scheduled = False
        self._startup_update_timer = QTimer(self)
        self._startup_update_timer.setSingleShot(True)
        self._startup_update_timer.timeout.connect(self.check_for_updates)

        self.play_timer = QTimer(self)
        self.play_timer.setInterval(2000)
        self.play_timer.timeout.connect(self._play_next)

        self.filter_timer = QTimer(self)
        self.filter_timer.setSingleShot(True)
        self.filter_timer.setInterval(250)
        self.filter_timer.timeout.connect(self.apply_filter)

        self.edits = PhotoEdits([], None)
        self.track = None
        self.cover = None
        self.view = "home"
        self._map_layout = None
        self._build_ui()
        self.update_toast = UpdateToast(self.centralWidget())
        self.update_toast.release_requested.connect(lambda url: QDesktopServices.openUrl(QUrl(url)))
        self.setAcceptDrops(True)
        self._cancel_pick = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self._cancel_pick.setEnabled(False)
        self.pick_btn.toggled.connect(self._cancel_pick.setEnabled)
        self._cancel_pick.activated.connect(lambda: self.pick_btn.setChecked(False))
        self._theme_changed()
        QApplication.styleHints().colorSchemeChanged.connect(self._theme_changed)
        self._translate_views()
        self.switch_view("home")
        self._restore_settings()

    def _build_ui(self):
        root = QWidget()
        root.setObjectName("appRoot")
        outer = QVBoxLayout(root)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(8)

        toolbar = QFrame(); toolbar.setObjectName("topBar")
        tb = QHBoxLayout(toolbar); tb.setContentsMargins(10, 8, 10, 8); tb.setSpacing(7)
        brand_icon = QLabel(); brand_icon.setFixedSize(30, 30)
        brand_icon.setPixmap(self.windowIcon().pixmap(28, 28)); brand_icon.setScaledContents(True)
        self.brand_title = QLabel(APP_NAME); self.brand_title.setObjectName("brandTitle")
        self.brand_title.setToolTip(f"{APP_NAME} {APP_VERSION}\n{APP_AUTHOR}")
        self.open_btn = QPushButton(tr("toolbar.open_folder")); self.open_btn.setObjectName("openButton")
        self.open_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DirOpenIcon))
        self.open_btn.clicked.connect(self.choose_folder)
        self.trips_btn = QToolButton()
        self.trips_btn.setText(tr("trips.menu"))
        self.trips_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        trips_menu = QMenu(self.trips_btn)
        self.save_trip_action = trips_menu.addAction(tr("trips.save"), self.save_trip_clicked)
        self.saved_trips_action = trips_menu.addAction(tr("trips.title"), self.open_saved_trips)
        self.trips_btn.setMenu(trips_menu)
        self.cancel_btn = QPushButton(tr("toolbar.cancel"))
        self.cancel_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DialogCancelButton))
        self.cancel_btn.setVisible(False)
        self.cancel_btn.clicked.connect(self.cancel_scan)
        self.search_edit = QLineEdit(); self.search_edit.setPlaceholderText(tr("toolbar.search_placeholder"))
        self.search_edit.textChanged.connect(lambda _text: self.filter_timer.start())
        self.counter = QLabel(tr("counter.empty")); self.counter.setObjectName("subtle")
        self.language_combo = QComboBox()
        self._compact_combo(self.language_combo, 8)
        self.language_combo.setToolTip(tr("toolbar.language"))
        for code, name in LANGUAGES.items():
            self.language_combo.addItem(name, code)
        self.language_combo.setCurrentIndex(self.language_combo.findData(get_language()))
        self.language_combo.currentIndexChanged.connect(self._change_language)

        self.export_menu = QToolButton()
        self.export_menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.export_menu)
        self.export_album_btn = menu.addAction(tr("album.button"), self.export_album_clicked)
        self.export_geojson_btn = menu.addAction("GeoJSON", self.export_geojson_clicked)
        self.export_gpx_btn = menu.addAction("GPX", self.export_gpx_clicked)
        self.export_menu.setMenu(menu)
        self.theme = QComboBox()
        for mode in ("auto", "light", "dark"):
            self.theme.addItem(tr("v2."+mode), mode)
        self.theme.setCurrentIndex(max(0, self.theme.findData(self.settings.value("theme", "auto"))))
        self.theme.currentIndexChanged.connect(self._theme_changed)
        tb.addWidget(brand_icon)
        tb.addWidget(self.brand_title)
        tb.addStretch()
        self.navigation = {}
        self.nav_group = QButtonGroup(self)
        for key in ("home", "map", "album", "stats"):
            btn = QPushButton()
            btn.setObjectName("nav")
            btn.setCheckable(True)
            btn.clicked.connect(lambda _, k=key: self.switch_view(k))
            self.nav_group.addButton(btn)
            self.navigation[key] = btn
            tb.addWidget(btn)
        tb.addStretch()
        tb.addWidget(self.theme)
        tb.addWidget(self.language_combo)
        outer.addWidget(toolbar)
        self.context = QWidget()
        actions = QHBoxLayout(self.context)
        actions.setContentsMargins(2, 0, 2, 0)
        self.trip_name = QLabel()
        self.trip_name.setObjectName("pageTitle")
        self.trip_name.setTextFormat(Qt.TextFormat.PlainText)
        self.trip_name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.counter.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        actions.addWidget(self.trip_name, 2)
        actions.addWidget(self.counter, 3)
        actions.addWidget(self.open_btn)
        actions.addWidget(self.cancel_btn)
        actions.addWidget(self.trips_btn)
        self.track_btn = QToolButton()
        self.track_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        track_menu = QMenu(self.track_btn)
        self.import_action = track_menu.addAction("", self.import_track)
        self.match_action = track_menu.addAction("", self.match_track)
        self.remove_action = track_menu.addAction("", self.remove_track)
        self.track_btn.setMenu(track_menu)
        actions.addWidget(self.track_btn)
        actions.addWidget(self.export_menu)
        outer.addWidget(self.context)
        self.home = Home()
        self.home.browse.connect(self.choose_folder)
        self.home.manage.connect(self.open_saved_trips)
        self.home.requested.connect(self.reopen)
        self.home.resume.connect(lambda: self.switch_view("map"))
        outer.addWidget(self.home, 1)
        self.filters = QWidget()
        self.filter_row = QHBoxLayout(self.filters)
        self.filter_row.setContentsMargins(2, 0, 2, 0)
        outer.addWidget(self.filters)
        self.album_view = None
        self.content_layout = outer
        self.stats = Statistics()
        outer.addWidget(self.stats, 1)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setHandleWidth(4)
        self.splitter.setChildrenCollapsible(False)
        splitter = self.splitter

        left = QFrame(); left.setObjectName("panel"); left.setMinimumWidth(288)
        left_l = QVBoxLayout(left); left_l.setContentsMargins(10, 10, 10, 10); left_l.setSpacing(7)
        self.gallery_title = QLabel(tr("gallery.title")); self.gallery_title.setObjectName("sectionTitle")
        left_l.addWidget(self.gallery_title)



        self.day_filter = QComboBox(); self.day_filter.addItem(tr("filters.all_days"), None)
        self._compact_combo(self.day_filter, 12)
        self.day_filter.currentIndexChanged.connect(self.apply_filter)
        self.stage_filter = QComboBox(); self.stage_filter.addItem(tr("filters.all_stages"), None)
        self._compact_combo(self.stage_filter, 18)
        self.stage_filter.currentIndexChanged.connect(self.apply_filter)
        self.gps_filter = QComboBox()
        self._compact_combo(self.gps_filter, 12)
        self.gps_filter.addItem(tr("filters.all_photos"), None)
        self.gps_filter.addItem(tr("filters.with_gps"), True)
        self.gps_filter.addItem(tr("filters.without_gps"), False)
        self.gps_filter.currentIndexChanged.connect(self.apply_filter)
        self.route_check = QCheckBox(tr("filters.route")); self.route_check.setChecked(True)
        self.route_check.toggled.connect(self._toggle_route)
        self.trip_summary = QLabel(tr("trip.none")); self.trip_summary.setObjectName("subtle")
        self.favorite_filter = QPushButton()
        self.favorite_filter.setCheckable(True)
        self.favorite_filter.clicked.connect(self.apply_filter)
        self.reset_btn = QPushButton("×")
        self.reset_btn.clicked.connect(self.reset_search)
        self.search_edit.setClearButtonEnabled(True)
        self.filter_row.addWidget(self.search_edit, 2)
        for control in (self.day_filter, self.stage_filter, self.gps_filter, self.favorite_filter, self.reset_btn):
            self.filter_row.addWidget(control)
        self.detail_toggle = QPushButton()
        self.detail_toggle.setCheckable(True)
        self.detail_toggle.setChecked(True)
        self.detail_toggle.clicked.connect(lambda: self.switch_view(self.view))
        self.filter_row.addWidget(self.detail_toggle)
        left_l.addWidget(self.trip_summary)
        self.no_results = QLabel()
        self.no_results.setWordWrap(True)
        left_l.addWidget(self.no_results)

        self.photo_list = QListWidget(); self.photo_list.setObjectName("photoGallery")
        self.photo_list.setAcceptDrops(False)
        self.photo_list.setItemDelegate(PhotoDelegate(self.photo_list))
        self.photo_list.setViewMode(QListView.ViewMode.ListMode)
        self.photo_list.setResizeMode(QListView.ResizeMode.Adjust)
        self.photo_list.setMovement(QListView.Movement.Static)
        self.photo_list.setFlow(QListView.Flow.TopToBottom)
        self.photo_list.setWrapping(False)
        self.photo_list.setWordWrap(True)
        self.photo_list.setUniformItemSizes(True)
        self.photo_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.photo_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.photo_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.photo_list.setSpacing(3)
        self.photo_list.setIconSize(QSize(120, 72))
        self.photo_list.currentRowChanged.connect(self.on_photo_selected)
        self.photo_list.itemDoubleClicked.connect(lambda _item: self.open_photo_viewer())
        self.photo_list.verticalScrollBar().valueChanged.connect(self.queue_thumbnails)
        self.photo_list.verticalScrollBar().rangeChanged.connect(self.queue_thumbnails)
        self.thumbnail_timer = QTimer(self)
        self.thumbnail_timer.setSingleShot(True)
        self.thumbnail_timer.timeout.connect(self._visible_thumbnails)
        self._queued = set()
        self._running_thumbs = set()
        left_l.addWidget(self.photo_list, 1)
        splitter.addWidget(left)

        center = QFrame(); center.setObjectName("panel")
        center_l = QVBoxLayout(center); center_l.setContentsMargins(8, 8, 8, 8); center_l.setSpacing(7)
        map_header = QHBoxLayout()
        self.map_title = QLabel(tr("v2.map")); self.map_title.setObjectName("sectionTitle")
        self.map_home_btn = QPushButton("🏠"); self.map_home_btn.setProperty("compact", True)
        self.map_home_btn.setObjectName("mapHome")
        self.map_home_btn.setToolTip(tr("map.full_extent"))
        map_header.addWidget(self.map_title)
        map_header.addStretch(1)
        map_header.addWidget(self.route_check)
        map_header.addWidget(self.map_home_btn)
        center_l.addLayout(map_header)
        self.map_widget = MapWidget(); self.map_widget.photo_selected.connect(self.select_original_index)
        self.basemap_button = BasemapButton(getattr(self.map_widget, "basemaps", None), self)
        map_header.insertWidget(2, self.basemap_button)
        self.map_widget.setAcceptDrops(False)
        if hasattr(self.map_widget, "original_requested"):
            self.map_widget.original_requested.connect(self._open_map_original)
        self.map_home_btn.clicked.connect(self.map_widget.fit_all_photos)
        if hasattr(self.map_widget, "position_clicked"):
            self.map_widget.position_clicked.connect(self.position_clicked)
        self.pick_btn = QPushButton()
        self.pick_btn.setCheckable(True)
        self.pick_btn.toggled.connect(self.toggle_pick)
        center_l.addWidget(self.map_widget, 1)
        self.track_label = QLabel()
        self.track_label.setTextFormat(Qt.TextFormat.PlainText)
        self.track_label.setWordWrap(True)
        self.track_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        center_l.addWidget(self.track_label)
        center_l.addWidget(self.pick_btn)
        self.progress = QProgressBar(); self.progress.setVisible(False)
        center_l.addWidget(self.progress)
        splitter.addWidget(center)

        right = QFrame(); right.setObjectName("panel"); right.setMinimumWidth(310)
        right_l = QVBoxLayout(right); right_l.setContentsMargins(10, 10, 10, 10); right_l.setSpacing(8)
        details_header = QHBoxLayout()
        self.details_title = QLabel(tr("details.title")); self.details_title.setObjectName("sectionTitle")
        self.viewer_btn = QPushButton(); self.viewer_btn.setProperty("compact", True)
        self.viewer_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_TitleBarMaxButton))
        self.viewer_btn.setToolTip(tr("details.open_viewer"))
        self.viewer_btn.clicked.connect(self.open_photo_viewer)
        details_header.addWidget(self.details_title)
        details_header.addStretch(1)
        details_header.addWidget(self.viewer_btn)
        right_l.addLayout(details_header)
        self.preview = ClickableLabel(tr("details.preview_empty")); self.preview.setObjectName("photoPreview")
        self.preview.resized.connect(self._update_preview)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter); self.preview.setMinimumHeight(125); self.preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.preview.setToolTip(tr("details.preview_tooltip"))
        self.preview.double_clicked.connect(self.open_photo_viewer)
        right_l.addWidget(self.preview, 3)
        edit_row = QHBoxLayout()
        self.star = QPushButton()
        self.star.clicked.connect(self.toggle_favorite)
        self.edit_btn = QPushButton()
        self.edit_btn.clicked.connect(lambda: self.edit_photo())
        self.cover_btn = QPushButton("▣")
        self.cover_btn.setObjectName("coverAction")
        self.cover_btn.setFixedWidth(38)
        self.cover_btn.clicked.connect(self.set_cover)
        for control in (self.star, self.edit_btn, self.cover_btn):
            edit_row.addWidget(control)
        right_l.addLayout(edit_row)
        self.tag_label = QLabel()
        self.tag_label.setTextFormat(Qt.TextFormat.PlainText)
        self.tag_label.setMaximumHeight(40)
        self.tag_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        right_l.addWidget(self.tag_label)

        details_scroll = QScrollArea(); details_scroll.setWidgetResizable(True)
        details_scroll.setFrameShape(QFrame.Shape.NoFrame)
        details_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        details_holder = QWidget(); grid = QGridLayout(details_holder); grid.setColumnStretch(1, 1)
        grid.setContentsMargins(0, 3, 0, 0); grid.setHorizontalSpacing(12); grid.setVerticalSpacing(8)
        labels = [
            ("details.filename", "filename"), ("details.datetime", "datetime"), ("details.gps", "gps"),
            ("details.latitude", "lat"), ("details.longitude", "lon"), ("details.altitude", "alt"),
            ("details.camera", "camera"), ("details.lens", "lens"), ("details.resolution", "resolution"),
            ("details.filesize", "filesize"), ("details.date_source", "date_source"),
            ("details.metadata_status", "metadata_status"), ("details.stage", "stage"),
        ]
        self.detail_values = {}
        self.detail_captions = {}
        for row, (caption_key, key) in enumerate(labels):
            k = QLabel(tr(caption_key)); k.setObjectName("metadataLabel"); k.setWordWrap(True)
            v = QLabel("—"); v.setObjectName("metadataValue"); v.setWordWrap(True)
            grid.addWidget(k, row, 0, alignment=Qt.AlignmentFlag.AlignTop)
            grid.addWidget(v, row, 1, alignment=Qt.AlignmentFlag.AlignTop)
            self.detail_values[key] = v
            self.detail_captions[key] = (k, caption_key)
        grid.setRowStretch(len(labels), 1)
        details_scroll.setWidget(details_holder)
        right_l.addWidget(details_scroll, 3)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 0); splitter.setStretchFactor(1, 1); splitter.setStretchFactor(2, 0)
        splitter.setSizes([330, 890, 350])
        outer.addWidget(splitter, 1)

        self.timeline_toggle = QPushButton()
        self.timeline_toggle.setObjectName("timelineTab")
        self.timeline_toggle.setCheckable(True)
        self.timeline_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.timeline_toggle.toggled.connect(self._set_timeline_expanded)
        outer.addWidget(self.timeline_toggle, 0, Qt.AlignmentFlag.AlignHCenter)

        timeline_panel = QFrame(); timeline_panel.setObjectName("panel")
        tl = QVBoxLayout(timeline_panel); tl.setContentsMargins(10, 7, 10, 7); tl.setSpacing(3)
        top = QHBoxLayout()
        self.timeline_zoom_out_btn = QPushButton("−"); self.timeline_zoom_out_btn.setProperty("compact", True)
        self.timeline_zoom_out_btn.setToolTip(tr("timeline.zoom_out"))
        self.timeline_reset_btn = QPushButton("Fit")
        self.timeline_reset_btn.setToolTip(tr("timeline.fit"))
        self.timeline_zoom_in_btn = QPushButton("+"); self.timeline_zoom_in_btn.setProperty("compact", True)
        self.timeline_zoom_in_btn.setToolTip(tr("timeline.zoom_in"))
        self.prev_btn = QPushButton(); self.prev_btn.setProperty("compact", True)
        self.prev_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaSkipBackward))
        self.prev_btn.clicked.connect(self._select_previous)
        self.play_btn = QPushButton(); self.play_btn.setProperty("compact", True)
        self.play_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
        self.play_btn.clicked.connect(self._toggle_playback)
        self.next_btn = QPushButton(); self.next_btn.setProperty("compact", True)
        self.next_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaSkipForward))
        self.next_btn.clicked.connect(self._select_next)
        self.play_speed = QComboBox()
        self._compact_combo(self.play_speed, 4)
        self._populate_play_speeds()
        self.play_speed.currentIndexChanged.connect(self._update_playback_speed)
        self.timeline_label = QLabel(tr("timeline.select_folder")); self.timeline_label.setObjectName("subtle")
        top.addWidget(self.timeline_label)
        top.addStretch(1)
        top.addWidget(self.timeline_zoom_out_btn); top.addWidget(self.timeline_reset_btn); top.addWidget(self.timeline_zoom_in_btn)
        top.addWidget(self.prev_btn); top.addWidget(self.play_btn); top.addWidget(self.next_btn); top.addWidget(self.play_speed)
        tl.addLayout(top)
        self.timeline = TimelineWidget(); self.timeline.photo_selected.connect(self.select_original_index)
        self.timeline_zoom_out_btn.clicked.connect(self.timeline.zoom_out)
        self.timeline_reset_btn.clicked.connect(self.timeline.reset_view)
        self.timeline_zoom_in_btn.clicked.connect(self.timeline.zoom_in)
        tl.addWidget(self.timeline)
        self.timeline_panel = timeline_panel
        self.timeline_panel.hide()
        self._translate_timeline_toggle()
        outer.addWidget(timeline_panel)

        self.setCentralWidget(root)
        self._set_photo_controls_enabled(False)
        self.splitter.splitterMoved.connect(self.queue_thumbnails)

    @staticmethod
    def _compact_combo(combo: QComboBox, minimum_characters: int):
        combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        combo.setMinimumContentsLength(minimum_characters)

    def choose_folder(self):
        initial = self.settings.value("last_folder", "", type=str)
        folder = QFileDialog.getExistingDirectory(self, tr("dialog.select_folder"), initial)
        if folder:
            self.load_folder(Path(folder))

    def load_folder(self, folder: Path, trip: SavedTrip | None = None):
        if self._thread is not None:
            return
        if not self._save_active_trip():
            return
        self._active_trip = None
        self.edits = PhotoEdits([], None)
        self.cover = self.track = None
        self.favorite_filter.setChecked(False)
        self.timeline_toggle.setChecked(False)
        self._pending_trip = trip
        self._current_folder = folder.resolve()
        if self._photo_viewer is not None:
            self._photo_viewer.close()
        self.play_timer.stop(); self._set_playback_icon(False)
        self.settings.setValue("last_folder", str(folder))
        self.photos = []
        self.visible_indices = []
        self.stages = []
        self.photo_list.clear()
        self._refresh_track()
        self._gallery_window.clear()
        self._queued.clear()
        self._thumbnail_generation += 1
        self._items_by_index.clear()
        self.no_results.hide()
        self._reset_filters()
        self.search_edit.clear()
        self.filter_timer.stop()
        self._map_dirty = False
        self.map_widget.set_photos([], [])
        self.route_check.setChecked(True)
        self.switch_view("map")
        self._update_trip_title()
        self.timeline.set_photos([], [])
        self._clear_details()
        self.trip_summary.setText(tr("trip.none"))
        self._set_counter_status("counter.scanning")
        self.progress.setVisible(True); self.progress.setRange(0, 0)
        self.navigation["home"].setEnabled(False)
        self.open_btn.setEnabled(False)
        self.trips_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True); self.cancel_btn.setVisible(True)
        self._set_photo_controls_enabled(False)

        thread = QThread(self)
        worker = PhotoScannerWorker(self._current_folder)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self.on_scan_progress)
        worker.finished.connect(self.on_scan_finished)
        worker.failed.connect(self.on_scan_failed)
        worker.cancelled.connect(self.on_scan_cancelled)
        worker.finished.connect(thread.quit, Qt.ConnectionType.DirectConnection)
        worker.failed.connect(thread.quit, Qt.ConnectionType.DirectConnection)
        worker.cancelled.connect(thread.quit, Qt.ConnectionType.DirectConnection)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(self._on_thread_finished)
        thread.finished.connect(thread.deleteLater)
        self._thread = thread; self._worker = worker
        thread.start()

    def _reset_filters(self):
        for combo, text in ((self.day_filter, tr("filters.all_days")), (self.stage_filter, tr("filters.all_stages"))):
            combo.blockSignals(True); combo.clear(); combo.addItem(text, None); combo.blockSignals(False)
        self.gps_filter.blockSignals(True)
        self.gps_filter.setCurrentIndex(0)
        self.gps_filter.blockSignals(False)

    def cancel_scan(self):
        if self._worker is not None:
            self.cancel_btn.setEnabled(False)
            self._set_counter_status("counter.cancelling")
            self._worker.request_cancel()

    @Slot(int, int, object, bool)
    def on_scan_progress(self, current: int, total: int, _photo: PhotoInfo, from_cache: bool):
        if self.progress.maximum() != total:
            self.progress.setRange(0, max(total, 1))
        self.progress.setValue(current)
        self._set_counter_status(
            "counter.progress",
            current=current,
            total=total,
            source_key="counter.cache" if from_cache else "counter.exif",
        )

    @Slot(list, int, int)
    def on_scan_finished(self, photos: list[PhotoInfo], cached_count: int, analyzed_count: int):
        state = self._pending_trip.state if self._pending_trip else {}
        self.cover = state.get("cover")
        self.track = Track.restore(state["track"]) if state.get("track") else None
        self.edits = PhotoEdits(photos, self._current_folder, state.get("edits"))
        self.photos = photos = [self.edits.photo(i) for i in range(len(photos))]
        self.stages = build_stages(photos)
        self._refresh_track()
        self._update_trip_title()
        self._finish_scan_ui()
        self._set_photo_controls_enabled(bool(photos))
        self.no_results.setVisible(not photos)
        self._populate_day_filter()
        self._populate_stage_filter()
        gps_count = sum(p.has_gps for p in photos)
        warning_count = sum(p.metadata_error is not None for p in photos)
        days = len({p.taken_at.date() for p in photos if p.taken_at})
        self._set_counter_summary(
            len(photos), gps_count, cached_count, analyzed_count, warning_count
        )
        self._set_trip_summary(days, len(self.stages))
        if self._pending_trip is not None:
            self._active_trip = self._pending_trip
            self._pending_trip = None
            self._restore_trip_state(self._active_trip.state)
            self._update_trip_title()
        else:
            self.apply_filter()
        self.switch_view("map")

    @Slot(str)
    def on_scan_failed(self, message: str):
        self._pending_trip = None
        self._finish_scan_ui()
        self._set_photo_controls_enabled(False)
        self._set_counter_status("counter.error")
        QMessageBox.critical(self, tr("dialog.error"), message)

    @Slot()
    def on_scan_cancelled(self):
        self._pending_trip = None
        self._finish_scan_ui()
        self._set_photo_controls_enabled(False)
        self._set_counter_status("counter.cancelled")
        self.trip_summary.setText(tr("trip.none"))

    def _finish_scan_ui(self):
        self.cancel_btn.setVisible(False)
        self.cancel_btn.setEnabled(True)
        self.progress.setVisible(False)

    @Slot()
    def _on_thread_finished(self):
        # The result can arrive while run() is still cleaning up on the worker thread.
        self._thread.wait()
        self._worker = None
        self._thread = None
        self.navigation["home"].setEnabled(True)
        self.open_btn.setEnabled(True)
        self.trips_btn.setEnabled(True)

    def _set_photo_controls_enabled(self, enabled: bool):
        self.navigation["map"].setEnabled(enabled or self._current_folder is not None)
        self.track_btn.setEnabled(enabled)
        self.favorite_filter.setEnabled(enabled)
        self.reset_btn.setEnabled(enabled)
        self.export_menu.setEnabled(enabled)
        for key in ("album", "stats"):
            self.navigation[key].setEnabled(enabled)
        controls = (
            self.search_edit, self.day_filter, self.stage_filter, self.gps_filter,
            self.route_check, self.export_geojson_btn,
            self.export_gpx_btn, self.viewer_btn, self.map_home_btn,
            self.timeline_toggle, self.timeline_zoom_out_btn,
            self.timeline_reset_btn, self.timeline_zoom_in_btn, self.prev_btn,
            self.play_btn, self.next_btn, self.play_speed,
        )
        for control in controls:
            control.setEnabled(enabled)
        self.save_trip_action.setEnabled(enabled)
        self.export_album_btn.setEnabled(enabled and self._album_thread is None)

    def _set_counter_status(self, key: str, **values):
        self._counter_state = ("status", {"key": key, **values})
        self._refresh_counter()

    def _set_counter_summary(
        self,
        photo_count: int,
        gps_count: int,
        cached_count: int,
        analyzed_count: int,
        warning_count: int,
    ):
        self._counter_state = (
            "summary",
            {
                "photo_count": photo_count,
                "gps_count": gps_count,
                "cached_count": cached_count,
                "analyzed_count": analyzed_count,
                "warning_count": warning_count,
            },
        )
        self._refresh_counter()

    def _refresh_counter(self):
        mode, values = self._counter_state
        if mode == "status":
            rendered_values = dict(values)
            key = rendered_values.pop("key")
            source_key = rendered_values.pop("source_key", None)
            if source_key:
                rendered_values["source"] = tr(source_key)
            self.counter.setText(tr(key, **rendered_values))
            return

        parts = [
            trn("count.photos", values["photo_count"]),
            trn("count.gps", values["gps_count"]),
            tr(
                "counter.analyzed",
                cached=values["cached_count"],
                analyzed=values["analyzed_count"],
            ),
        ]
        if values["warning_count"]:
            parts.append(trn("count.warnings", values["warning_count"]))
        self.counter.setText(" · ".join(parts))

    def _set_trip_summary(self, day_count: int, stage_count: int):
        self.trip_summary.setText(
            f"{trn('count.days', day_count)} · {trn('count.stages', stage_count)}"
        )

    def _populate_play_speeds(self):
        current_interval = self.play_speed.currentData() if self.play_speed.count() else 2000
        decimal = "," if get_language() == "it" else "."
        self.play_speed.blockSignals(True)
        self.play_speed.clear()
        for label, interval in (
            (f"0{decimal}5×", 4000), ("1×", 2000), ("2×", 1000), ("4×", 500)
        ):
            self.play_speed.addItem(label, interval)
        index = self.play_speed.findData(current_interval)
        self.play_speed.setCurrentIndex(index if index >= 0 else 1)
        self.play_speed.blockSignals(False)

    def _populate_gps_filter(self, selected=None):
        self.gps_filter.blockSignals(True)
        self.gps_filter.clear()
        self.gps_filter.addItem(tr("filters.all_photos"), None)
        self.gps_filter.addItem(tr("filters.with_gps"), True)
        self.gps_filter.addItem(tr("filters.without_gps"), False)
        index = self.gps_filter.findData(selected)
        self.gps_filter.setCurrentIndex(max(0, index))
        self.gps_filter.blockSignals(False)

    def _change_language(self, _index: int):
        language = self.language_combo.currentData()
        if language not in LANGUAGES or language == get_language():
            return
        set_language(language)
        self.settings.setValue("language", language)
        if self._photo_viewer is not None:
            self._photo_viewer.close()
        self._retranslate_ui()

    def _retranslate_ui(self):
        selected_day = self.day_filter.currentData()
        selected_stage = self.stage_filter.currentData()
        selected_gps = self.gps_filter.currentData()

        self.update_toast.retranslate()
        self.basemap_button.retranslate()

        self.open_btn.setText(tr("toolbar.open_folder"))
        self.trips_btn.setText(tr("trips.menu"))
        self.save_trip_action.setText(tr("trips.save"))
        self.saved_trips_action.setText(tr("trips.title"))
        self.export_album_btn.setText(tr("album.button"))
        self.cancel_btn.setText(tr("toolbar.cancel"))
        self.search_edit.setPlaceholderText(tr("toolbar.search_placeholder"))
        self.language_combo.setToolTip(tr("toolbar.language"))
        self.route_check.setText(tr("filters.route"))
        self.gallery_title.setText(tr("gallery.title"))
        self.map_title.setText(tr("v2.map"))
        self.map_home_btn.setToolTip(tr("map.full_extent"))
        self.details_title.setText(tr("details.title"))
        self.viewer_btn.setToolTip(tr("details.open_viewer"))
        self.preview.setToolTip(tr("details.preview_tooltip"))
        self._translate_timeline_toggle()
        self.timeline_zoom_out_btn.setToolTip(tr("timeline.zoom_out"))
        self.timeline_reset_btn.setToolTip(tr("timeline.fit"))
        self.timeline_zoom_in_btn.setToolTip(tr("timeline.zoom_in"))
        for label, caption_key in self.detail_captions.values():
            label.setText(tr(caption_key))

        self._populate_day_filter()
        self._populate_stage_filter()
        self._populate_gps_filter(selected_gps)
        for combo, value in (
            (self.day_filter, selected_day),
            (self.stage_filter, selected_stage),
        ):
            index = combo.findData(value)
            combo.setCurrentIndex(max(0, index))
        self._populate_play_speeds()
        self._refresh_counter()
        self._translate_views()
        self.switch_view(self.view)

        if self.photos:
            days = len({p.taken_at.date() for p in self.photos if p.taken_at})
            self._set_trip_summary(days, len(self.stages))
            self.apply_filter()
        else:
            self.trip_summary.setText(tr("trip.none"))
            self.timeline_label.setText(tr("timeline.select_folder"))
            self._clear_details()

    def _populate_day_filter(self):
        days = sorted({p.taken_at.date() for p in self.photos if p.taken_at})
        self.day_filter.blockSignals(True)
        self.day_filter.clear(); self.day_filter.addItem(tr("filters.all_days"), None)
        for day in days:
            self.day_filter.addItem(day.strftime("%d/%m/%Y"), day.isoformat())
        self.day_filter.blockSignals(False)

    def _populate_stage_filter(self):
        self.stage_filter.blockSignals(True)
        self.stage_filter.clear(); self.stage_filter.addItem(tr("filters.all_stages"), None)
        for stage in self.stages:
            self.stage_filter.addItem(stage.label, stage.number)
        self.stage_filter.blockSignals(False)

    def apply_filter(self, *, preferred_index=None):
        if not self.photos:
            self.visible_indices = []
            self.photo_list.clear()
            self._items_by_index.clear()
            self._gallery_window.clear()
            self._thumbnail_generation += 1
            self.map_widget.set_photos([], [])
            self.timeline.set_photos([], [])
            self._clear_details()
            return

        selected_index = self.current_index() if preferred_index is None else preferred_index

        query = self.search_edit.text().strip().casefold()
        day_raw = self.day_filter.currentData()
        selected_day = date.fromisoformat(day_raw) if day_raw else None
        stage_number = self.stage_filter.currentData()
        gps_required = self.gps_filter.currentData()
        stage_indices = None
        if stage_number is not None:
            stage = next((s for s in self.stages if s.number == stage_number), None)
            stage_indices = set(stage.indices) if stage else set()

        self.visible_indices = []
        for i, photo in enumerate(self.photos):
            if not self.edits.search(i, query, self.favorite_filter.isChecked()):
                continue
            if selected_day and (not photo.taken_at or photo.taken_at.date() != selected_day):
                continue
            if stage_indices is not None and i not in stage_indices:
                continue
            if gps_required is not None and photo.has_gps != gps_required:
                continue
            self.visible_indices.append(i)

        self.populate_list()
        self.no_results.setVisible(not self.visible_indices)
        if self.view == "stats":
            self.refresh_stats()
        elif self.view == "album":
            self.refresh_album()
        self._map_dirty = True
        if self.view == "map":
            self.sync_map()
        self.map_home_btn.setEnabled(
            bool(self.track) or any(self.photos[index].has_gps for index in self.visible_indices)
        )
        self.timeline.set_photos(self.photos, self.visible_indices)
        self.timeline_label.setText(
            trn("timeline.filtered_count", len(self.visible_indices))
        )
        if self.visible_indices:
            target = selected_index if selected_index in self.visible_indices else self.visible_indices[0]
            self._suppress_map_focus = True
            try:
                self.photo_list.setCurrentRow(self.visible_indices.index(target))
            finally:
                self._suppress_map_focus = False
        else:
            self._clear_details()

    def sync_map(self):
        if self._map_dirty:
            self.map_widget.set_photos(self.photos, self.visible_indices)
            self._toggle_route(self.route_check.isChecked())
            self._map_dirty = False

    def populate_list(self):
        self._gallery_window.clear()
        self._queued.clear()
        self._thumbnail_generation += 1
        self.photo_list.clear()
        self._items_by_index.clear()
        for original_index in self.visible_indices:
            photo = self.photos[original_index]
            date_text = photo.taken_at.strftime("%d/%m/%Y") if photo.taken_at else tr("date.unknown")
            time_text = photo.taken_at.strftime("%H:%M") if photo.taken_at else ""
            full_date_text = photo.taken_at.strftime("%d/%m/%Y  %H:%M") if photo.taken_at else tr("date.unknown")
            gps_text = "  📍" if photo.has_gps else ""
            item_text = f"{photo.filename}{gps_text}\n{date_text}"
            if time_text:
                item_text += f"\n{time_text}"
            if self.edits.keys and self.edits.get(original_index).get("favorite"):
                item_text = "★ " + item_text
            item = QListWidgetItem(item_text)
            item.setData(Qt.ItemDataRole.UserRole, original_index)
            item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            item.setToolTip(f"{photo.filename}\n{full_date_text}")
            self.photo_list.addItem(item)
            self._items_by_index[original_index] = item
        self.queue_thumbnails()

    def queue_thumbnails(self, *_):
        if hasattr(self, "thumbnail_timer") and not self.thumbnail_timer.isActive():
            self.thumbnail_timer.start(12)

    def _visible_thumbnails(self):
        view = self.photo_list
        if not view.isVisible() or not view.count():
            return
        # Determine visible rows from actual cell geometry, including partially
        # visible cells and Qt's platform-specific spacing at any DPI.
        rows = range(view.count())
        height = view.viewport().height()
        first = bisect_left(rows, -height, key=lambda r: view.visualItemRect(view.item(r)).bottom())
        last = bisect_left(rows, 2 * height, key=lambda r: view.visualItemRect(view.item(r)).top())
        top = bisect_left(rows, 0, key=lambda r: view.visualItemRect(view.item(r)).bottom())
        bottom = bisect_left(rows, height, key=lambda r: view.visualItemRect(view.item(r)).top())
        indices = self.visible_indices
        wanted = set(indices[first:last])
        for index in self._gallery_window - wanted:
            self._items_by_index[index].setIcon(QIcon())
            self._queued.discard(index)
        self._gallery_window = wanted
        # Queue at most one job per thread, starting with the visible cells.
        for i in indices[top:bottom] + indices[bottom:last] + indices[first:top]:
            if i in self._queued or (self._thumbnail_generation, i) in self._running_thumbs:
                continue
            if len(self._running_thumbs) >= self._thumbnail_pool.maxThreadCount():
                break
            self._running_thumbs.add((self._thumbnail_generation, i))
            worker = ThumbnailWorker(self._thumbnail_generation, i, self.photos[i].path)
            worker.signals.finished.connect(self._thumbnail_ready)
            self._thumbnail_pool.start(worker)

    @Slot(int, int, object)
    def _thumbnail_ready(self, generation, index, image):
        self._running_thumbs.discard((generation, index))
        if generation == self._thumbnail_generation and index in self._gallery_window:
            self._queued.add(index)
            if not image.isNull():
                pixmap = QPixmap.fromImage(image)
                self._items_by_index[index].setIcon(QIcon(pixmap))
                if self.current_index() == index and self._preview_source.isNull():
                    self._preview_source = pixmap
                    self._update_preview()
        if not self.thumbnail_timer.isActive():
            self.thumbnail_timer.start(0)

    def on_photo_selected(self, row: int):
        if row < 0:
            return
        item = self.photo_list.item(row)
        if item is None:
            return
        index = item.data(Qt.ItemDataRole.UserRole)
        if index is None or index >= len(self.photos):
            return
        self._show_index(index)

    def select_original_index(self, original_index: int):
        item = self._items_by_index.get(original_index)
        if item is not None:
            self.photo_list.setCurrentItem(item)
            self.photo_list.scrollToItem(item)

    def _show_index(self, index: int):
        photo = self.photos[index]
        self.show_photo(photo, index)
        self.timeline.set_selected(index)
        if photo.has_gps and not self._suppress_map_focus and self.view == "map":
            self.map_widget.focus_photo(index)
        try:
            self._play_pos = self.visible_indices.index(index)
        except ValueError:
            pass

    def _stage_for_index(self, index: int) -> TripStage | None:
        return next((s for s in self.stages if index in s.indices), None)

    def _start_preview(self):
        self._preview_generation += 1
        self._preview_pool.clear()
        self._preview_timer.stop()
        item = self.photo_list.currentItem()
        self._preview_source = item.icon().pixmap(360, 240) if item else QPixmap()
        self.preview.clear()
        self._update_preview()
        if item and self.detail_toggle.isChecked() and self.view == "map":
            self._preview_timer.start(55)

    def _load_preview(self):
        index = self.current_index()
        if index is None:
            return
        worker = ThumbnailWorker(self._preview_generation, index, self.photos[index].path, (1600, 1600))
        worker.signals.finished.connect(self._preview_ready)
        self._preview_pool.start(worker)

    @Slot(int, int, object)
    def _preview_ready(self, generation, index, image):
        if generation != self._preview_generation or self.current_index() != index:
            return
        if image.isNull():
            if self._preview_source.isNull():
                self.preview.setText(tr("details.preview_unavailable"))
            return
        self._preview_source = QPixmap.fromImage(image)
        self._update_preview()

    def show_photo(self, photo: PhotoInfo, index: int):
        self._start_preview()

        dt = photo.taken_at.strftime("%d/%m/%Y %H:%M:%S") if photo.taken_at else "—"
        self.detail_values["filename"].setText(photo.filename)
        self.detail_values["datetime"].setText(dt)
        self._refresh_edit_buttons()
        source = self.edits.get(index).get("source")
        gps = tr("v2.manual") if source == "manual" else source
        self.detail_values["gps"].setText(gps or (tr("details.yes") if photo.has_gps else tr("details.no")))
        self.detail_values["lat"].setText(f"{photo.latitude:.6f}" if photo.latitude is not None else "—")
        self.detail_values["lon"].setText(f"{photo.longitude:.6f}" if photo.longitude is not None else "—")
        self.detail_values["alt"].setText(f"{photo.altitude:.1f} m" if photo.altitude is not None else "—")
        self.detail_values["camera"].setText(photo.camera_model or "—")
        self.detail_values["lens"].setText(photo.lens_model or "—")
        self.detail_values["resolution"].setText(f"{photo.width} × {photo.height}" if photo.width and photo.height else "—")
        self.detail_values["filesize"].setText(self._format_size(photo.file_size) if photo.file_size else "—")
        source_labels = {
            "exif": tr("date.source.exif"),
            "file_mtime": tr("date.source.file_mtime"),
            "unknown": tr("date.source.unknown"),
        }
        self.detail_values["date_source"].setText(
            source_labels.get(photo.taken_at_source, photo.taken_at_source)
        )
        self.detail_values["metadata_status"].setText(photo.metadata_error or tr("details.ok"))
        stage = self._stage_for_index(index)
        self.detail_values["stage"].setText(stage.label if stage else "—")

    def _clear_details(self):
        self._preview_generation += 1
        self._preview_timer.stop()
        self._preview_pool.clear()
        self._refresh_edit_buttons()
        self.pick_btn.setChecked(False)
        self._preview_source = QPixmap()
        self.preview.setPixmap(QPixmap())
        self.preview.setText(tr("details.preview_empty"))
        if hasattr(self, "detail_values"):
            for value in self.detail_values.values():
                value.setText("—")

    def _update_preview(self):
        if self._preview_source.isNull():
            return
        ratio = self.preview.devicePixelRatioF()
        target = self.preview.contentsRect().size() * ratio
        if target.isEmpty():
            return
        scaled = self._preview_source.scaled(
            target.boundedTo(self._preview_source.size()),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        scaled.setDevicePixelRatio(ratio)
        self.preview.setText("")
        self.preview.setPixmap(scaled)

    @Slot(int)
    def _open_map_original(self, index):
        if self.view == "map" and index in self._items_by_index:
            self.select_original_index(index)
            self.open_photo_viewer()

    def open_photo_viewer(self, fullscreen: bool = False):
        item = self.photo_list.currentItem()
        if item is None or not self.visible_indices:
            return
        index = item.data(Qt.ItemDataRole.UserRole)
        if index not in self.visible_indices:
            return
        if self._photo_viewer is not None:
            self._photo_viewer.close()
        self._preview_timer.stop()
        viewer = PhotoViewer(self.photos, self.visible_indices, index, self)
        viewer.photo_changed.connect(self.select_original_index)
        if self.album_view:
            viewer.photo_changed.connect(self.album_view.follow_viewer)
        viewer.destroyed.connect(
            lambda _object=None, instance=viewer: self._photo_viewer_destroyed(instance)
        )
        self._photo_viewer = viewer
        if fullscreen:
            viewer.showFullScreen()
        else:
            viewer.show()

    def _photo_viewer_destroyed(self, viewer: PhotoViewer):
        if self._photo_viewer is viewer:
            self._photo_viewer = None

    def _toggle_route(self, checked: bool):
        self.map_widget.set_route_visible(checked)

    def _select_previous(self):
        if not self.visible_indices:
            return
        self._play_pos = max(0, self._play_pos - 1)
        self.select_original_index(self.visible_indices[self._play_pos])

    def _select_next(self):
        if not self.visible_indices:
            return
        self._play_pos = min(len(self.visible_indices) - 1, self._play_pos + 1)
        self.select_original_index(self.visible_indices[self._play_pos])

    def _translate_timeline_toggle(self):
        expanded = self.timeline_toggle.isChecked()
        action = tr("timeline.collapse" if expanded else "timeline.expand")
        self.timeline_toggle.setText(tr("timeline.title") + ("   ▾" if expanded else "   ▴"))
        self.timeline_toggle.setToolTip(action)
        self.timeline_toggle.setAccessibleName(action)

    def _set_timeline_expanded(self, expanded: bool):
        self._translate_timeline_toggle()
        self.timeline_panel.setVisible(self.view == "map" and expanded)
        if not expanded and self.play_timer.isActive():
            self.play_timer.stop()
            self._set_playback_icon(False)

    def _toggle_playback(self):
        if self.play_timer.isActive():
            self.play_timer.stop(); self._set_playback_icon(False)
        else:
            if not self.visible_indices:
                return
            self.play_timer.start(); self._set_playback_icon(True)

    def _set_playback_icon(self, playing: bool):
        standard_icon = (
            QStyle.StandardPixmap.SP_MediaPause
            if playing
            else QStyle.StandardPixmap.SP_MediaPlay
        )
        self.play_btn.setText("")
        self.play_btn.setIcon(control_icon(self, standard_icon, self.photo_list.property("dark")))

    def _update_playback_speed(self):
        interval = self.play_speed.currentData()
        if interval:
            self.play_timer.setInterval(interval)

    def _play_next(self):
        if not self.visible_indices:
            self.play_timer.stop(); self._set_playback_icon(False); return
        if self._play_pos >= len(self.visible_indices) - 1:
            self.play_timer.stop(); self._set_playback_icon(False); return
        self._play_pos += 1
        self.select_original_index(self.visible_indices[self._play_pos])

    def _restore_settings(self):
        geometry = self.settings.value("window_geometry")
        if geometry is not None:
            self.restoreGeometry(geometry)
        self._map_layout = self.settings.value("main_splitter_v2")


    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.queue_thumbnails()
        self._update_preview()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._startup_update_scheduled:
            self._startup_update_scheduled = True
            self._startup_update_timer.start(0)

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key.Key_Escape and self.pick_btn.isChecked():
            self.pick_btn.setChecked(False)
            return
        if self.view in ("home", "stats", "album") or isinstance(self.focusWidget(), QLineEdit):
            super().keyPressEvent(event)
            return
        if event.key() == Qt.Key.Key_Left:
            self._select_previous()
        elif event.key() == Qt.Key.Key_Right:
            self._select_next()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.open_photo_viewer()
        elif event.key() == Qt.Key.Key_F:
            self.open_photo_viewer(fullscreen=True)
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event: QCloseEvent):
        if self._album_thread is not None:
            if self._album_worker is not None:
                self._album_worker.request_cancel()
            self._close_after_export = True
            event.ignore()
            return
        if not self._save_active_trip():
            event.ignore()
            return
        self.settings.setValue("window_geometry", self.saveGeometry())
        if self.view == "map" and self.detail_toggle.isChecked():
            self._map_layout = self.splitter.saveState()
        if self._map_layout:
            self.settings.setValue("main_splitter_v2", self._map_layout)
        if self._worker is not None:
            self._worker.request_cancel()
        if self._thread is not None and self._thread.isRunning():
            self._thread.quit()
            if not self._thread.wait(3000):
                event.ignore()
                return
        self._preview_generation += 1
        self._thumbnail_generation += 1
        self._preview_timer.stop()
        self.thumbnail_timer.stop()
        if self.album_view:
            self.album_view.bridge.reset()
        self._startup_update_timer.stop()
        self.update_checker.cancel()
        self.basemap_button.reset()
        self.update_toast.dismiss()
        super().closeEvent(event)

    def check_for_updates(self):
        if self.update_checker.busy:
            return
        self.update_checker.check()

    def _on_update_result(self, result: UpdateResult):
        if result.status == "available":
            self.update_toast.present(result)

    def _update_trip_title(self):
        name = f" · {self._active_trip.name}" if self._active_trip else ""
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}{name}")
        self.trip_name.setText(self._active_trip.name if self._active_trip else
                               self._current_folder.name if self._current_folder else "")
        self.trip_name.setToolTip(str(self._current_folder or ""))
        if self.view == "album":
            self.refresh_album()

    def _trip_state(self) -> dict:
        item = self.photo_list.currentItem()
        selected = None
        if item is not None and self._current_folder is not None:
            path = self.photos[item.data(Qt.ItemDataRole.UserRole)].path.absolute()
            selected = str(path.relative_to(self._current_folder))
        dates = [p.taken_at.date() for p in self.photos if p.taken_at]
        return {
            "count": len(self.photos),
            "dates": f"{min(dates):%d/%m/%Y} – {max(dates):%d/%m/%Y}" if dates else "",
            "edits": dict(self.edits.entries),
            "cover": self.cover,
            "fallback_cover": self.edits.keys[0] if self.edits.keys else None,
            "track": self.track.state() if self.track else None,
            "favorites": self.favorite_filter.isChecked(),
            "search": self.search_edit.text(),
            "day": self.day_filter.currentData(),
            "stage": self.stage_filter.currentData(),
            "gps": self.gps_filter.currentData(),
            "route": self.route_check.isChecked(),
            "selected_path": selected,
            "timeline_view": self.timeline.session_view(),
            "play_interval": self.play_speed.currentData(),
        }

    def _restore_trip_state(self, state: dict):
        self.filter_timer.stop()
        self.search_edit.blockSignals(True)
        self.search_edit.setText(state.get("search", ""))
        self.search_edit.blockSignals(False)
        for combo, key in ((self.day_filter, "day"), (self.stage_filter, "stage"),
                           (self.gps_filter, "gps"), (self.play_speed, "play_interval")):
            combo.blockSignals(True)
            combo.setCurrentIndex(max(0, combo.findData(state.get(key, 2000 if key == "play_interval" else None))))
            combo.blockSignals(False)
        self._update_playback_speed()
        self.favorite_filter.setChecked(state.get("favorites", False))
        self.route_check.setChecked(state.get("route", True))
        # Restore the selection as part of filtering, without a second map update
        # or the close-up zoom reserved for an explicit photo click.
        relative_path = state.get("selected_path")
        preferred_index = None
        if relative_path and self._current_folder:
            selected = self._current_folder / relative_path
            preferred_index = next((i for i, photo in enumerate(self.photos) if photo.path == selected), None)
        self.apply_filter(preferred_index=preferred_index)
        self.timeline.restore_session_view(state.get("timeline_view"))

    def _save_active_trip(self) -> bool:
        if self._active_trip is None or self._worker is not None or not self.photos:
            return True
        try:
            self._active_trip = self.trip_service.save(
                self._active_trip.name, self._active_trip.folder,
                self._trip_state(), self._active_trip.id,
            )
            return True
        except Exception as exc:
            QMessageBox.critical(self, tr("dialog.error"), str(exc))
            return False

    def save_trip_clicked(self):
        if self._current_folder is None or not self.photos:
            return
        default_name = self._active_trip.name if self._active_trip else self._current_folder.name
        name, accepted = QInputDialog.getText(self, tr("trips.save"), tr("trips.name"), text=default_name)
        if not accepted or not name.strip():
            return
        try:
            self._active_trip = self.trip_service.save(
                name, self._current_folder, self._trip_state(),
                self._active_trip.id if self._active_trip else None,
            )
            self._update_trip_title()
            self.statusBar().showMessage(tr("trips.saved"), 7000)
        except Exception as exc:
            QMessageBox.critical(self, tr("dialog.error"), str(exc))

    def open_saved_trips(self):
        if not self._save_active_trip():
            return
        try:
            dialog = SavedTripsDialog(self.trip_service, self)
            accepted = dialog.exec() == QDialog.DialogCode.Accepted
            # A renamed or removed active trip must not be recreated on autosave.
            if self._active_trip:
                self._active_trip = next((trip for trip in self.trip_service.list_trips()
                                          if trip.id == self._active_trip.id), None)
                self._update_trip_title()
            if self.view == "home":
                self.switch_view("home")
            if accepted and dialog.selected_trip:
                self.reopen(dialog.selected_trip)
        except Exception as exc:
            QMessageBox.critical(self, tr("dialog.error"), str(exc))

    def reopen(self, trip):
        try:
            if not trip.folder.is_dir():
                QMessageBox.information(self, tr("trips.title"), tr("trips.missing_folder", folder=trip.folder))
                folder = QFileDialog.getExistingDirectory(self, tr("dialog.select_folder"))
                if not folder:
                    return
                trip = self.trip_service.save(trip.name, Path(folder), trip.state, trip.id)
                if self._active_trip and self._active_trip.id == trip.id:
                    self._active_trip = trip
            self.load_folder(trip.folder, trip)
        except Exception as exc:
            QMessageBox.critical(self, tr("dialog.error"), str(exc))

    def export_album_clicked(self):
        photos = self._photos_for_export()
        if not photos:
            QMessageBox.information(self, tr("dialog.export"), tr("export.no_filtered_photos"))
            return
        if self._album_thread is not None:
            return
        title = self._active_trip.name if self._active_trip else self._current_folder.name if self._current_folder else "Album"
        dialog = AlbumExportDialog(title, len(photos), self.settings.value("album_folder", str(Path.home()), type=str), self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        parent = Path(dialog.folder_edit.text())
        self.settings.setValue("album_folder", str(parent))
        destination = available_album_folder(parent, dialog.title_edit.text())
        progress = QProgressDialog("", tr("toolbar.cancel"), 0, len(photos), self)
        progress.setWindowTitle(tr("album.export_title"))
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setAutoClose(False)
        progress.setAutoReset(False)
        progress.setMinimumDuration(0)
        self._album_progress = progress
        thread = QThread(self)
        worker = AlbumExportWorker(destination, dialog.title_edit.text().strip(), photos, get_language(),
                                   dialog.gps_check.isChecked(), self._album_cover_row())
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        progress.canceled.connect(self._cancel_album_export)
        worker.progress.connect(self._on_album_progress)
        worker.finished.connect(self._on_album_finished)
        worker.failed.connect(self._on_album_failed)
        worker.cancelled.connect(self._on_album_cancelled)
        for signal in (worker.finished, worker.failed, worker.cancelled):
            signal.connect(thread.quit, Qt.ConnectionType.DirectConnection)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(self._on_album_thread_finished)
        thread.finished.connect(thread.deleteLater)
        self._album_thread = thread
        self._album_worker = worker
        self.export_album_btn.setEnabled(False)
        self._on_album_progress(0, len(photos))
        thread.start()
        progress.show()

    def _cancel_album_export(self):
        if self._album_worker:
            self._album_worker.request_cancel()
        if self._album_progress:
            self._album_progress.setLabelText(tr("album.cancelling"))

    @Slot(int, int)
    def _on_album_progress(self, current: int, total: int):
        if self._album_progress:
            self._album_progress.setLabelText(tr("album.progress", current=current, total=total))
            self._album_progress.setValue(current)

    def _finish_album_ui(self):
        if self._album_progress:
            self._album_progress.reset()
            self._album_progress.deleteLater()
            self._album_progress = None

    @Slot(str)
    def _on_album_finished(self, path: str):
        self._finish_album_ui()
        if not self._close_after_export and QMessageBox.question(
            self, tr("dialog.export"), tr("album.success", path=path)
        ) == QMessageBox.StandardButton.Yes:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    @Slot(str)
    def _on_album_failed(self, message: str):
        self._finish_album_ui()
        if not self._close_after_export:
            QMessageBox.critical(self, tr("dialog.error"), message)

    @Slot()
    def _on_album_cancelled(self):
        self._finish_album_ui()

    @Slot()
    def _on_album_thread_finished(self):
        self._album_thread.wait()
        self._album_worker = None
        self._album_thread = None
        self.export_album_btn.setEnabled(bool(self.photos) and self._worker is None)
        if self._close_after_export:
            QTimer.singleShot(0, self.close)

    def _photos_for_export(self) -> list[PhotoInfo]:
        return [self.photos[i] for i in self.visible_indices]

    def _validate_export_selection(self) -> list[PhotoInfo] | None:
        photos = self._photos_for_export()
        if not photos:
            QMessageBox.information(
                self, tr("dialog.export"), tr("export.no_filtered_photos")
            )
            return None
        if not any(photo.has_gps for photo in photos):
            QMessageBox.information(self, tr("dialog.export"), tr("export.no_gps"))
            return None
        return photos

    def export_geojson_clicked(self):
        if not self.photos:
            QMessageBox.information(self, tr("dialog.export"), tr("export.load_first"))
            return
        photos = self._validate_export_selection()
        if photos is None:
            return
        filename, _ = QFileDialog.getSaveFileName(
            self, tr("export.geojson_title"), "travel_photos.geojson", "GeoJSON (*.geojson)"
        )
        if filename:
            export_geojson(Path(filename), photos)
            QMessageBox.information(
                self, tr("dialog.export"), tr("export.geojson_success")
            )

    def export_gpx_clicked(self):
        if not self.photos:
            QMessageBox.information(self, tr("dialog.export"), tr("export.load_first"))
            return
        photos = self._validate_export_selection()
        if photos is None:
            return
        filename, _ = QFileDialog.getSaveFileName(
            self, tr("export.gpx_title"), "travel_photos.gpx", "GPX (*.gpx)"
        )
        if filename:
            export_gpx(Path(filename), photos)
            QMessageBox.information(
                self, tr("dialog.export"), tr("export.gpx_success")
            )

    @staticmethod
    def _format_size(size: int) -> str:
        value = float(size)
        for unit in ("B", "KB", "MB", "GB"):
            if value < 1024 or unit == "GB":
                return f"{value:.1f} {unit}"
            value /= 1024
        return f"{value:.1f} GB"
