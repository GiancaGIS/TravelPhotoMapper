from __future__ import annotations

import json

from PySide6.QtCore import QObject, QThreadPool, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtWebEngineWidgets import QWebEngineView

from travel_photo_mapper.app_info import APP_VERSION, GITHUB_REPOSITORY
from travel_photo_mapper.i18n import tr
from travel_photo_mapper.models.photo import PhotoInfo
from travel_photo_mapper.services.basemap_service import BasemapService
from travel_photo_mapper.services.thumbnail_worker import ThumbnailWorker
from travel_photo_mapper.ui.web_channel import attach_channel


HTML = r"""
<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" integrity="sha384-sHL9NAb7lN7rfvG5lfHpm643Xkcjzp4jFvuavGOndn6pjVqS6ny56CAt3nsEVT4H" crossorigin="anonymous">
<link rel="stylesheet" href="https://unpkg.com/leaflet.markercluster@1.5.3/dist/MarkerCluster.css" integrity="sha384-pmjIAcz2bAn0xukfxADbZIb3t8oRT9Sv0rvO+BR5Csr6Dhqq+nZs59P0pPKQJkEV" crossorigin="anonymous">
<link rel="stylesheet" href="https://unpkg.com/leaflet.markercluster@1.5.3/dist/MarkerCluster.Default.css" integrity="sha384-wgw+aLYNQ7dlhK47ZPK7FRACiq7ROZwgFNg0m04avm4CaXS+Z9Y7nMu8yNjBKYC+" crossorigin="anonymous">
<style>
html,body,#map { width:100%; height:100%; margin:0; background:#d6e2e1; }
.dark body, .dark #map { background:#21383f; }
.leaflet-bottom.leaflet-right { max-width:100%; }
.leaflet-control-attribution { white-space:normal; text-align:right; overflow-wrap:anywhere; }
#map .leaflet-control-attribution { background:#fffffff5; color:#303538; font:12px/1.35 Arial,sans-serif; }
.map-brand { font:500 14px/1.5 Arial,sans-serif; white-space:nowrap; margin-right:12px; }
.leaflet-container { font-family: Arial, sans-serif; }
.osm .leaflet-tile-pane { filter:saturate(.72) contrast(.94) brightness(1.04); }
.leaflet-control { border-radius:5px !important; box-shadow:0 1px 5px rgba(28,48,51,.2) !important; }
.photo-marker { width:18px; height:18px; border:3px solid #fff; background:#f0ad00; border-radius:50%; box-shadow:0 1px 5px rgba(0,0,0,.35); }
.photo-marker.selected { background:#ffc928; border-color:#134547; box-shadow:0 0 0 4px #ffffffcc,0 3px 10px #09242766; }
.photo-popup { --paper:#fff; --ink:#142e33; --muted:#4b6269; --accent:#106a64; }
.dark .photo-popup { --paper:#1b303a; --ink:#f4faf9; --muted:#c0d0d5; --accent:#88e6d5; }
.photo-popup .leaflet-popup-content-wrapper,.photo-popup .leaflet-popup-tip {
    background:var(--paper); color:var(--ink); box-shadow:0 5px 22px #102f3940;
}
.photo-popup .leaflet-popup-content-wrapper { padding:0; border-radius:17px; overflow:hidden; }
.photo-popup .leaflet-popup-content { width:min(340px,calc(100vw - 76px)) !important; margin:0; }
.photo-popup .leaflet-popup-close-button {
    top:11px !important; right:11px !important; border-radius:50%; background:#071d26db !important;
    color:white !important; font:21px/29px Arial,sans-serif !important; width:30px !important; height:30px !important;
}
.photo-card { display:block; width:100%; box-sizing:border-box; padding:6px; border:0;
    color:inherit; font:14px/1.35 "Segoe UI",sans-serif; background:none; text-align:left; cursor:pointer; }
.photo-card:focus-visible { outline:3px solid #ffc928; outline-offset:-4px; border-radius:17px; }
.photo-shot { position:relative; height:clamp(72px,42vh,220px); display:grid; place-items:center;
    border-radius:12px; overflow:hidden; background:#0e1b21; color:white; }
.popup-photo { position:absolute; inset:0; display:block; width:100%; height:100%; object-fit:contain; }
.photo-date { position:absolute; bottom:9px; left:10px; background:#0a1c24df;
    color:white; border-radius:7px; padding:4px 8px; font-size:12px; font-weight:600; }
.photo-info { display:grid; grid-template-columns:minmax(0,1fr) auto; gap:3px 10px;
    align-items:center; padding:9px 9px 6px; }
.photo-name,.photo-coords { overflow:hidden; white-space:nowrap; text-overflow:ellipsis; }
.photo-name { font-weight:650; }
.photo-coords { font-variant-numeric:tabular-nums; color:var(--muted); font-size:12px; }
.photo-open { grid-column:2; grid-row:1/3; display:grid; place-items:center; width:32px; height:32px;
    border-radius:50%; background:#ffc928; color:#12383c; font-size:20px; font-weight:bold; }
.photo-card:hover .photo-name { color:var(--accent); }
@media(max-height:290px){
    .photo-card { display:grid; grid-template-columns:37% minmax(0,1fr); align-items:center; }
    .photo-shot { height:clamp(58px,calc(100vh - 98px),132px); }
    .photo-open { display:none; }
    .photo-info { grid-template-columns:minmax(0,1fr); padding:5px 7px 2px; gap:1px 5px; }
    .photo-name { padding-right:25px; }
    .photo-date { display:none; }
    .photo-info::after { content:attr(data-date); font-size:11px; color:var(--muted); }
}
.marker-cluster-small, .marker-cluster-medium, .marker-cluster-large { background-color:rgba(240,173,0,.25); }
.marker-cluster-small div, .marker-cluster-medium div, .marker-cluster-large div { background-color:rgba(240,173,0,.9); color:#222; font-weight:700; }
</style>
</head>
<body>
<div id="map"></div>
<script>/* QT_WEB_CHANNEL */</script>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js" integrity="sha384-cxOPjt7s7Iz04uaHJceBmS+qpjv2JkIHNVcuOrM+YHwZOmJGBXI00mdUXEq65HTH" crossorigin="anonymous"></script>
<script src="https://unpkg.com/leaflet.markercluster@1.5.3/dist/leaflet.markercluster.js" integrity="sha384-eXVCORTRlv4FUUgS/xmOyr66XBVraen8ATNLMESp92FKXLAMiKkerixTiBvXriZr" crossorigin="anonymous"></script>
<script>
// A pending Leaflet zoom can otherwise commit the previous trip's bounds after a switch.
const map = L.map('map', {zoomAnimation:false, maxZoom:19}).setView([20, 0], 2);
let bridge = null;
let basemap = null;
let provider = 'osm';
let generation = 0;
let nextTile = 0;
let viewportTimer;
const pendingTiles = new Map();

// Non-animated Leaflet zooms normally discard every tile on viewprereset.
// Keep loaded levels so GridLayer can transform and prune them as replacements arrive.
function bufferedEvents() {
  const events = L.GridLayer.prototype.getEvents.call(this);
  delete events.viewprereset;
  return events;
}
const OsmTiles = L.TileLayer.extend({getEvents:bufferedEvents});
const ProviderTiles = L.GridLayer.extend({
  getEvents:bufferedEvents,
  createTile(coords, done) {
    const img = document.createElement('img');
    img.alt = '';
    const id = ++nextTile;
    img.requestId = id;
    pendingTiles.set(id, {img, done});
    bridge.requestTile(generation, id, coords.z + this.options.zoomOffset, coords.x, coords.y);
    return img;
  }
});

function receiveTile(version, id, uri) {
  const pending = pendingTiles.get(id);
  if (version !== generation || !pending) return;
  const {img, done} = pending;
  function finish(error) {
    if (pendingTiles.delete(id)) done(error, img);
  }
  img.onload = () => finish(null);
  img.onerror = () => finish(new Error('Tile unavailable'));
  if (uri) img.src = uri;
  else finish(new Error('No coverage'));
}

function displayCredits(brand, text) {
  const label = document.createElement('span');
  label.className = 'map-brand';
  label.textContent = brand;
  const data = document.createElement('span');
  data.textContent = text;
  map.attributionControl.setPrefix(label.outerHTML + data.outerHTML);
}

function requestCredits() {
  const b = map.getBounds();
  const world = b.getEast() - b.getWest() >= 360;
  bridge.viewport(generation, map.getZoom(), b.getNorth(), b.getSouth(),
    world ? 179.999999 : b.getNorthEast().wrap().lng,
    world ? -179.999999 : b.getSouthWest().wrap().lng);
}
map.on('moveend', () => {
  clearTimeout(viewportTimer);
  if (provider === 'google') viewportTimer = setTimeout(requestCredits, 180);
});

function addProviderTiles() {
  const large = provider !== 'google' && provider !== 'imagery';
  const version = generation;
  basemap = new ProviderTiles({
    tileSize:large ? 512 : 256, zoomOffset:large ? -1 : 0,
    minNativeZoom:large ? 1 : 0, maxZoom:19, updateWhenIdle:true
  });
  basemap.on('tileunload', ({tile}) => {
    if (pendingTiles.delete(tile.requestId)) bridge.cancelTile(version, tile.requestId);
  });
  basemap.addTo(map);
}

function setBasemap(version, name, credits) {
  clearTimeout(viewportTimer);
  if (basemap) basemap.remove();
  pendingTiles.clear();
  basemap = null;
  generation = version;
  provider = name;
  document.getElementById('map').classList.toggle('osm', provider === 'osm');
  map.attributionControl.setPrefix(false);
  if (name === 'osm') {
    basemap = new OsmTiles('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom:19, attribution:'&copy; OpenStreetMap contributors'
    }).addTo(map);
  } else if (name === 'google') {
    requestCredits();
  } else {
    displayCredits('Powered by Esri', credits);
    addProviderTiles();
  }
}

setBasemap(0, 'osm', '');
new QWebChannel(qt.webChannelTransport, function(channel) {
  bridge = channel.objects.bridge;
  bridge.tileReady.connect(receiveTile);
  bridge.creditsReady.connect((version, text) => {
    if (version !== generation || provider !== 'google') return;
    displayCredits('Google Maps', text);
    if (!basemap) addProviderTiles();
  });
  bridge.mapReady();
});
async function imageReady(index, data) {
  const marker = markerByIndex[index];
  if (!marker?.isPopupOpen()) return;
  const shot = marker.getPopup().getElement().querySelector('.photo-shot');
  const img = new Image();
  img.className = 'popup-photo';
  img.alt = marker.photo.filename;
  img.src = data;
  try {
    await img.decode();
    if (!shot.isConnected || !marker.isPopupOpen()) return;
    shot.querySelector('.popup-photo')?.remove();
    shot.prepend(img);
  } catch {
    shot.textContent = popupLabels.missing;
  }
}
let openPopup = null;
map.on('popupopen', event => { openPopup = event.popup; });
map.on('popupclose', () => { openPopup = null; });
map.on('resize', () => openPopup?.update());

const photoLayer = L.markerClusterGroup({
  animate:false,
  showCoverageOnHover:false,
  maxClusterRadius:46,
  zoomToBoundsOnClick:false,
  spiderfyOnMaxZoom:false
});
map.addLayer(photoLayer);
photoLayer.on('clusterclick', function(event) {
  if (event.originalEvent) L.DomEvent.stopPropagation(event.originalEvent);
  const cluster = event.layer;
  const bounds = cluster.getBounds();
  const diagonalMeters = bounds.getNorthEast().distanceTo(bounds.getSouthWest());
  const targetZoom = map.getBoundsZoom(bounds, false, L.point(70, 70));

  if (diagonalMeters < 10 || map.getZoom() >= map.getMaxZoom() || targetZoom <= map.getZoom()) {
    cluster.spiderfy();
  } else {
    cluster.zoomToBounds({padding:[50,50]});
  }
});
let trackLayer = null;
let trackPoints = [];
function setTrack(segments) {
  if (trackLayer) map.removeLayer(trackLayer);
  trackPoints = segments.flat();
  trackLayer = segments.length ? L.polyline(segments, {
    color:'#a43f98', weight:4, opacity:0.9, interactive:false
  }).addTo(map) : null;
  fitAllPhotos();
}
map.on('click', event => {
  if (bridge) bridge.positionClicked(event.latlng.lat, event.latlng.wrap().lng);
});
let routeLayer = null;
let markerByIndex = {};
let activeIndex = null;
let popupLabels = {};
let photoBounds = null;
let geolocatedPhotoCount = 0;
let navigationRevision = 0;

function markerIcon(selected=false) {
  return L.divIcon({
    className:'',
    html:'<div class="photo-marker' + (selected ? ' selected' : '') + '"></div>',
    iconSize:[24,24], iconAnchor:[12,12], popupAnchor:[0,-10]
  });
}

function clearPhotos() {
  map.stop();
  map.closePopup();
  photoLayer.clearLayers();
  markerByIndex = {};
  activeIndex = null;
  photoBounds = null;
  geolocatedPhotoCount = 0;
  if (routeLayer) { map.removeLayer(routeLayer); routeLayer = null; }
}

function popupCard(p) {
  const card = document.createElement('button');
  card.className = 'photo-card';
  card.title = popupLabels.open;
  card.setAttribute('aria-label', popupLabels.open + ' · ' + p.filename);
  card.onclick = () => bridge?.openOriginal(p.index);
  function add(parent, cls, text='') {
    const el = document.createElement('span');
    el.className = cls;
    el.textContent = text;
    parent.append(el);
    return el;
  }
  const shot = add(card,'photo-shot');
  if (p.datetime) add(shot,'photo-date',p.datetime);
  const info = add(card,'photo-info');
  info.dataset.date = p.datetime;
  add(info,'photo-name',p.filename);
  add(info,'photo-coords',p.lat.toFixed(6) + '°,  ' + p.lon.toFixed(6) + '°');
  add(info,'photo-open','↗');
  return card;
}

function setPhotos(items, labels) {
  navigationRevision += 1;
  clearPhotos();
  popupLabels = labels;
  const bounds = [];
  const route = [];

  items.forEach(p => {
    if (p.lat === null || p.lon === null) return;
    const marker = L.marker([p.lat, p.lon], {icon:markerIcon(false)});
    marker.photo = p;
    let card;
    marker.bindPopup(() => card ??= popupCard(p), {
      className:'photo-popup', maxWidth:340, autoPanPaddingTopLeft:L.point(48,10),
      autoPanPaddingBottomRight:L.point(8,28)
    });
    marker.on('click', function() {
      if (bridge) bridge.photoClicked(p.index);
    });
    marker.on('popupopen', function() {
      if (bridge) bridge.thumbnailData(p.index);
    });
    marker.on('popupclose', () => { card = null; });
    markerByIndex[p.index] = marker;
    bounds.push([p.lat,p.lon]);
    route.push([p.lat,p.lon]);
  });

  photoLayer.addLayers(Object.values(markerByIndex));
  if (route.length >= 2) {
    routeLayer = L.polyline(route, {color:'#0b8790',weight:3,opacity:.88}).addTo(map);
  }

  geolocatedPhotoCount = bounds.length;
  photoBounds = bounds.length ? L.latLngBounds(bounds) : null;
  fitAllPhotos();
}

function fitAllPhotos() {
  navigationRevision += 1;
  map.stop();
  map.invalidateSize({pan:false});
  if (trackPoints.length) {
    const bounds = L.latLngBounds(trackPoints);
    if (photoBounds) bounds.extend(photoBounds);
    map.fitBounds(bounds,{padding:[35,35],maxZoom:16,animate:false});
  } else if (photoBounds) {
    if (geolocatedPhotoCount === 1) map.setView(photoBounds.getCenter(),14,{animate:false});
    else map.fitBounds(photoBounds,{padding:[50,50],animate:false});
  }
}

function fitPhotoCoordinates(coordinates) {
  photoBounds = coordinates.length ? L.latLngBounds(coordinates) : null;
  geolocatedPhotoCount = coordinates.length;
  fitAllPhotos();
}

function mapShown() {
  const revision = navigationRevision;
  requestAnimationFrame(() => {
    if (navigationRevision === revision) fitAllPhotos();
    else map.invalidateSize({pan:false});
  });
}

function setRouteVisible(visible) {
  if (!routeLayer) return;
  if (visible) routeLayer.addTo(map);
  else if (map.hasLayer(routeLayer)) map.removeLayer(routeLayer);
}

function focusPhoto(index) {
  if (activeIndex !== null && markerByIndex[activeIndex]) {
    markerByIndex[activeIndex].setIcon(markerIcon(false));
  }

  activeIndex = index;
  const marker = markerByIndex[index];
  if (!marker) return;
  const requestRevision = ++navigationRevision;

  marker.setIcon(markerIcon(true));

  photoLayer.zoomToShowLayer(marker, function() {
    if (requestRevision !== navigationRevision || markerByIndex[index] !== marker) return;
    if (!marker.isPopupOpen()) {
      map.setView(marker.getLatLng(), Math.max(map.getZoom(),14), {animate:false});
      marker.openPopup();
    }
  });
}

</script>
</body>
</html>
"""


class MapBridge(QObject):
    tileReady = Signal(int, int, str)
    creditsReady = Signal(int, str)
    photo_selected = Signal(int)

    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.request = 0

    @Slot()
    def mapReady(self):
        self.owner.channel_ready = True
        self.owner.show_basemap()

    @Slot(int, int, int, int, int)
    def requestTile(self, generation, tag, z, x, y):
        self.owner.basemaps.request_tile(generation, tag, z, x, y)

    @Slot(int, int)
    def cancelTile(self, generation, tag):
        self.owner.basemaps.cancel_tile(generation, tag)

    @Slot(int, int, float, float, float, float)
    def viewport(self, generation, zoom, north, south, east, west):
        self.owner.basemaps.viewport(generation, zoom, north, south, east, west)

    @Slot(float, float)
    def positionClicked(self, lat, lon):
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            self.owner.position_clicked.emit(lat, lon)

    @Slot(int)
    def photoClicked(self, index: int):
        self.photo_selected.emit(index)

    @Slot(int)
    def openOriginal(self, index):
        if 0 <= index < len(self.owner.photos):
            self.owner.original_requested.emit(index)

    @Slot(int)
    def thumbnailData(self, index):
        if 0 <= index < len(self.owner.photos):
            self.request += 1
            self.pool.clear()
            worker = ThumbnailWorker(self.request, index, self.owner.photos[index].path,
                                     (1280, 1280), data_uri=True)
            worker.signals.finished.connect(self._ready)
            self.pool.start(worker)

    @Slot(int, int, object)
    def _ready(self, request, index, data):
        if request == self.request:
            self.owner._run_javascript(f"imageReady({index}, {json.dumps(data)});")


class MapWidget(QWebEngineView):
    position_clicked = Signal(float, float)
    original_requested = Signal(int)

    def _basemap_ready(self, generation, style, text):
        self._basemap = (generation, style, text)
        self.show_basemap()

    def show_basemap(self):
        if self.channel_ready and self._basemap:
            self._run_javascript(f"setBasemap(...{json.dumps(self._basemap)});")

    def set_dark(self, dark):
        self.page().setBackgroundColor(QColor("#21383f" if dark else "#d6e2e1"))
        self._run_javascript(f"document.documentElement.classList.toggle('dark', {json.dumps(dark)})")

    def set_track(self, segments):
        self._run_javascript(f"setTrack({json.dumps(segments, allow_nan=False)});")

    def showEvent(self, event):
        super().showEvent(event)
        self._run_javascript("if (window.L) mapShown();")

    photo_selected = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        profile = self.page().profile()
        agent = profile.httpUserAgent()
        if "TravelPhotoMapper/" not in agent:
            profile.setHttpUserAgent(f"{agent} TravelPhotoMapper/{APP_VERSION} (+https://github.com/{GITHUB_REPOSITORY})")
        self.photos: list[PhotoInfo] = []
        self._fit_coordinates: list[list[float]] = []
        self._page_ready = False
        self._pending_scripts: list[str] = []
        self.channel_ready = False
        self._basemap = None
        self.bridge = MapBridge(self)
        self.basemaps = BasemapService(self)
        self.basemaps.ready.connect(self._basemap_ready)
        self.basemaps.tile.connect(self.bridge.tileReady)
        self.basemaps.credits.connect(self.bridge.creditsReady)
        self.bridge.photo_selected.connect(self.photo_selected)
        self.loadFinished.connect(self._on_load_finished)
        self.channel = attach_channel(self.page(), self.bridge, "bridge", HTML)

    def _on_load_finished(self, loaded: bool):
        if not loaded:
            return
        self._page_ready = True
        scripts, self._pending_scripts = self._pending_scripts, []
        for script in scripts:
            self.page().runJavaScript(script)

    def _run_javascript(self, script: str):
        if self._page_ready:
            self.page().runJavaScript(script)
        else:
            self._pending_scripts.append(script)

    def set_photos(self, photos: list[PhotoInfo], visible_indices: list[int] | None = None):
        if hasattr(self, "bridge"):
            self.bridge.request += 1
        self.photos = photos
        if visible_indices is None:
            visible_indices = list(range(len(photos)))
        payload = []
        fit_coordinates = []
        for i in visible_indices:
            p = photos[i]
            payload.append({
                "index": i,
                "filename": p.filename,
                "datetime": p.taken_at.strftime("%d/%m/%Y %H:%M:%S") if p.taken_at else "",
                "lat": p.latitude,
                "lon": p.longitude,
            })
            if p.latitude is not None and p.longitude is not None:
                fit_coordinates.append([p.latitude, p.longitude])
        self._fit_coordinates = fit_coordinates
        labels = {"open": tr("viewer.original"), "missing": tr("details.preview_unavailable")}
        self._run_javascript(f"setPhotos({json.dumps(payload)}, {json.dumps(labels)});")

    def focus_photo(self, index: int):
        self._run_javascript(f"focusPhoto({int(index)});")

    def set_route_visible(self, visible: bool):
        self._run_javascript(f"setRouteVisible({str(bool(visible)).lower()});")

    def fit_all_photos(self):
        self._run_javascript(
            f"fitPhotoCoordinates({json.dumps(self._fit_coordinates)});"
        )
