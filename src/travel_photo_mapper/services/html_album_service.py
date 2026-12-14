from __future__ import annotations

import html
import json
import math
import re
import tempfile
from pathlib import Path
from typing import Callable

from PIL import Image, ImageOps
from PySide6.QtCore import QObject, Signal, Slot
from pillow_heif import register_heif_opener

from travel_photo_mapper.album_layout import ALBUM_STYLE, album_sections
from travel_photo_mapper.i18n import TRANSLATIONS
from travel_photo_mapper.models.photo import PhotoInfo


register_heif_opener()


class AlbumCancelled(Exception):
    pass


def album_folder_name(title: str) -> str:
    # Avoid Windows reserved names and keep user input inside the chosen parent.
    name = re.sub(r"[^\w-]+", "-", title, flags=re.UNICODE).strip("-_")[:70]
    return f"album-{name or 'photos'}"


def available_album_folder(parent: Path, title: str) -> Path:
    base = parent / album_folder_name(title)
    candidate = base
    number = 2
    while candidate.exists():
        candidate = base.with_name(f"{base.name}-{number}")
        number += 1
    return candidate


def export_html_album(
    destination: Path,
    title: str,
    photos: list[PhotoInfo],
    language: str = "it",
    include_gps: bool = True,
    progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
    *, cover_row: int = 0,
) -> Path:
    """Publish a complete, relocatable album only after every image is ready."""
    if not photos:
        raise ValueError("No photos to export")
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError(str(destination))
    messages = TRANSLATIONS[language]
    escape = html.escape

    def check_cancelled():
        if cancelled and cancelled():
            raise AlbumCancelled()

    check_cancelled()
    # Staging on the same filesystem makes the final rename atomic.
    with tempfile.TemporaryDirectory(prefix=".travel-album-", dir=destination.parent) as temporary:
        stage = Path(temporary) / "album"
        (stage / "photos").mkdir(parents=True)
        (stage / "thumbnails").mkdir()
        entries = []
        cards = []
        for index, photo in enumerate(photos):
            check_cancelled()
            filename = f"{index + 1:05d}.jpg"
            try:
                with Image.open(photo.path) as original:
                    oriented = ImageOps.exif_transpose(original)
                    oriented.thumbnail((3840, 3840), Image.Resampling.LANCZOS)
                    rgba = oriented.convert("RGBA")
                    image = Image.new("RGB", rgba.size, "white")
                    image.paste(rgba, mask=rgba.getchannel("A"))
                    image.save(stage / "photos" / filename, quality=94, subsampling=0, optimize=True, exif=b"")
                    image.thumbnail((480, 360))
                    image.save(stage / "thumbnails" / filename, quality=83, optimize=True, exif=b"")
            except Exception as exc:
                raise OSError(f"{photo.filename}: {exc}") from exc
            date_text = photo.taken_at.strftime("%d/%m/%Y %H:%M") if photo.taken_at else messages["date.unknown"]
            if photo.taken_at and photo.taken_at_source == "file_mtime":
                date_text += f" · {messages['date.source.file_mtime']}"
            entry = {"src": f"photos/{filename}", "filename": photo.filename, "date": date_text}
            if (include_gps and photo.has_gps and math.isfinite(photo.latitude)
                    and math.isfinite(photo.longitude) and -90 <= photo.latitude <= 90
                    and -180 <= photo.longitude <= 180):
                entry["coordinates"] = [photo.latitude, photo.longitude]
            entries.append(entry)
            clock = photo.taken_at.strftime("%H:%M") if photo.taken_at else ""
            cards.append(
                f'<a class="card" id="photo-{index}" href="photos/{filename}" data-index="{index}" '
                f'title="{escape(photo.filename)} · {escape(date_text)}">'
                f'<div class="pic"><img src="thumbnails/{filename}" loading="lazy" '
                f'alt="{escape(photo.filename)}" width="480" height="360"></div>'
                f'<div class="caption"><span>{escape(photo.filename)}</span><time>{clock}</time></div></a>'
            )
            if progress:
                progress(index + 1, len(photos))
        check_cancelled()
        gps_count = sum("coordinates" in entry for entry in entries)
        sections, dates = album_sections(photos, language)
        options, groups = [], []
        for n, section in enumerate(sections, 1):
            end = sections[n]["start"] if n < len(sections) else len(cards)
            heading = escape(section["title"])
            options.append(f'<option value="day-{n}">{heading}</option>')
            groups.append(
                f'<div class="section-heading" id="day-{n}"><span class="number">{n:02}</span>'
                f'<h2>{heading}</h2><span class="quantity">{escape(section["count"])}</span></div>'
                '<div class="grid">' + "\n".join(cards[section["start"]:end]) + '</div>'
            )
        if not 0 <= cover_row < len(entries):
            cover_row = 0
        count_key = "count.photos.one" if len(photos) == 1 else "count.photos.other"
        count = messages[count_key].format(count=len(photos))
        tokens = {
            "LANG": language,
            "TITLE": escape(title),
            "DATES": escape(dates),
            "COUNT": escape(count),
            "COVER": entries[cover_row]["src"],
            "CARDS": "\n".join(groups),
            "OPTIONS": "".join(options),
            "JUMP_HIDDEN": " hidden" if len(options) < 2 else "",
            "DATA": json.dumps(entries, ensure_ascii=True, allow_nan=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"),
            "MAP_HIDDEN": "" if gps_count else " hidden",
        }
        for key in ("eyebrow", "jump", "gallery", "map", "load_map", "map_hint", "map_loading", "map_error", "previous", "next", "close", "footer"):
            tokens[key.upper()] = escape(messages[f"album.page.{key}"])
        tokens["ROUTE_WARNING"] = escape(messages["export.route_warning"])
        # One-pass replacement: titles and filenames may themselves contain token-like text.
        document = re.sub(r"@@([A-Z_]+)@@", lambda match: tokens[match[1]], ALBUM_HTML)
        (stage / "index.html").write_text(document, encoding="utf-8")
        check_cancelled()
        stage.rename(destination)
    return destination / "index.html"


class AlbumExportWorker(QObject):
    progress = Signal(int, int)
    finished = Signal(str)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, destination, title, photos, language, include_gps, cover_row=0):
        super().__init__()
        self.arguments = (destination, title, list(photos), language, include_gps)
        self.cover_row = cover_row
        self._cancel_requested = False

    def request_cancel(self):
        self._cancel_requested = True

    @Slot()
    def run(self):
        try:
            result = export_html_album(*self.arguments, cover_row=self.cover_row, progress=self.progress.emit,
                                       cancelled=lambda: self._cancel_requested)
            self.finished.emit(str(result))
        except AlbumCancelled:
            self.cancelled.emit()
        except Exception as exc:
            self.failed.emit(str(exc))


ALBUM_HTML = r'''<!doctype html>
<html lang="@@LANG@@">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="strict-origin-when-cross-origin">
<title>@@TITLE@@ · Travel Photo Mapper</title>
<style>''' + ALBUM_STYLE + r'''
#map-section{margin-top:42px}
#map{min-height:220px;background:var(--panel);border:1px solid var(--line);border-radius:16px;overflow:hidden}
#map.leaflet-container{height:clamp(320px,60vh,570px)}
.map-placeholder{min-height:220px;display:grid;place-content:center;justify-items:center;
  text-align:center;padding:26px;gap:14px;background:radial-gradient(#15595224 1px,transparent 1px) 0 0/14px 14px}
.primary{background:#0d625c;color:white;border:0;border-radius:26px;padding:12px 23px;font-weight:600}
.primary:hover{background:#154947}
.primary:disabled{opacity:.65}
.map-placeholder p{max-width:460px;color:var(--ink);font-size:14px;margin:0}
.map-note,footer{font-size:13px;color:var(--muted)}
footer{margin-top:44px;border-top:1px solid var(--line);padding-top:20px;text-align:center}
</style>
</head>
<body>
<main>
<header class="journal">
  <img src="@@COVER@@" alt="">
  <div class="intro"><div class="kicker">@@EYEBROW@@</div><h1>@@TITLE@@</h1>
    <div class="meta"><span>@@COUNT@@</span><span class="period">@@DATES@@</span></div>
  </div>
  <nav><select id="jump" aria-label="@@JUMP@@"@@JUMP_HIDDEN@@><option value="">@@JUMP@@</option>@@OPTIONS@@</select>
    <a href="#map-section"@@MAP_HIDDEN@@>@@MAP@@ ↓</a></nav>
</header>
<section id="gallery" aria-label="@@GALLERY@@">@@CARDS@@</section>
<section id="map-section"@@MAP_HIDDEN@@><div class="section-heading"><h2>@@MAP@@</h2></div>
<div id="map"><div class="map-placeholder"><button class="primary" id="load-map">@@LOAD_MAP@@</button><p id="map-status" role="status" data-loading="@@MAP_LOADING@@" data-error="@@MAP_ERROR@@">@@MAP_HINT@@</p></div></div>
<p class="map-note">@@ROUTE_WARNING@@</p></section>
<footer>@@FOOTER@@ · Travel Photo Mapper</footer>
</main>
<dialog id="viewer" aria-label="@@GALLERY@@">
  <div class="bar"><span class="filename" id="viewer-caption"></span><button id="close-viewer">@@CLOSE@@ ×</button></div>
  <div id="frame"><img id="viewer-image" alt=""></div>
  <div class="bar"><button id="previous">← @@PREVIOUS@@</button><span class="position" id="viewer-count"></span><button id="next">@@NEXT@@ →</button></div>
</dialog>
<script id="album-data" type="application/json">@@DATA@@</script>
<script>
'use strict';
const photos = JSON.parse(document.getElementById('album-data').textContent);
const viewer = document.getElementById('viewer');
const markers = new Map();
const jump = document.getElementById('jump');
jump.onchange = () => {
  document.getElementById(jump.value)?.scrollIntoView();
  jump.selectedIndex = 0;
};
let selected = 0, map, sequence = 0;
const preload = new Map();
function fullImage(index) {
  const photo = photos[index];
  if (!preload.has(index)) {
    const image = new Image();
    image.alt = photo.filename;
    image.src = photo.src;
    preload.set(index, image);
  }
  return preload.get(index);
}
function selectPhoto(index) {
  selected = (index + photos.length) % photos.length;
  const photo = photos[selected];
  const current = ++sequence;
  const image = fullImage(selected);
  const nearby = [selected, (selected + 1) % photos.length, (selected + photos.length - 1) % photos.length];
  for (const key of preload.keys()) if (!nearby.includes(key)) preload.delete(key);
  image.decode().then(() => {
    if (current !== sequence || !viewer.open) return;
    image.id = 'viewer-image';
    document.getElementById('viewer-image').replaceWith(image);
    nearby.forEach(fullImage);
  }).catch(() => {
    if (current === sequence) {
      image.id = 'viewer-image';
      document.getElementById('viewer-image').replaceWith(image);
    }
  });
  document.getElementById('viewer-caption').textContent = photo.filename + ' · ' + photo.date;
  document.getElementById('viewer-count').textContent = (selected + 1) + ' / ' + photos.length;
  document.querySelector('.card.selected')?.classList.remove('selected');
  document.getElementById('photo-' + selected).classList.add('selected');
  if (map && photo.coordinates) map.panTo(photo.coordinates);
  if (!viewer.open) viewer.showModal();
}
document.querySelectorAll('.card').forEach(card => card.addEventListener('click', event => {
  if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  event.preventDefault(); selectPhoto(Number(card.dataset.index));
}));
viewer.onclose = () => { if (!viewer.open) { sequence++; preload.clear(); } };
document.getElementById('close-viewer').onclick = () => viewer.close();
document.getElementById('previous').onclick = () => selectPhoto(selected - 1);
document.getElementById('next').onclick = () => selectPhoto(selected + 1);
viewer.addEventListener('keydown', event => {
  if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
    event.preventDefault(); selectPhoto(selected + (event.key === 'ArrowLeft' ? -1 : 1));
  }
});
const loadMap = document.getElementById('load-map');
let mapContainer = document.getElementById('map');
const mapPlaceholder = mapContainer.firstElementChild;
const mapStatus = document.getElementById('map-status');
const mapResources = new Map();
function loadMapResource(url, integrity, stylesheet = false) {
  if (mapResources.has(url)) return mapResources.get(url);
  const promise = new Promise((resolve, reject) => {
    const element = document.createElement(stylesheet ? 'link' : 'script');
    const fail = () => {
      clearTimeout(timeout); element.remove(); mapResources.delete(url);
      reject(new Error('Map resource unavailable'));
    };
    const timeout = setTimeout(fail, 15000);
    element.onload = () => { clearTimeout(timeout); resolve(); };
    element.onerror = fail;
    element.crossOrigin = 'anonymous';
    element.integrity = integrity;
    if (stylesheet) { element.rel = 'stylesheet'; element.href = url; }
    else element.src = url;
    document.head.appendChild(element);
  });
  mapResources.set(url, promise);
  return promise;
}
loadMap.onclick = async () => {
  loadMap.disabled = true;
  mapStatus.textContent = mapStatus.dataset.loading;
  let failed = false;
  const showError = () => {
    if (failed) return;
    failed = true;
    if (map) {
      const previousMap = map; map = null;
      // A WebGL startup failure may leave a partially initialized layer.
      try { previousMap.remove(); } catch (_error) { /* Restore the retry UI. */ }
    }
    markers.clear();
    const replacement = document.createElement('div');
    replacement.id = 'map';
    mapContainer.replaceWith(replacement);
    mapContainer = replacement;
    mapContainer.replaceChildren(mapPlaceholder);
    mapStatus.textContent = mapStatus.dataset.error;
    loadMap.disabled = false;
  };
  try {
    await Promise.all([
      loadMapResource('https://unpkg.com/leaflet@1.9.4/dist/leaflet.css', 'sha384-sHL9NAb7lN7rfvG5lfHpm643Xkcjzp4jFvuavGOndn6pjVqS6ny56CAt3nsEVT4H', true),
      loadMapResource('https://unpkg.com/maplibre-gl@5.24.1/dist/maplibre-gl.css', 'sha384-uTttxo/aOKbdE5RlD/SPzSDoDmNvGlUYPjONi2MN/b7c9HPSvW07OIuyP7uL6jxK', true),
      loadMapResource('https://unpkg.com/leaflet@1.9.4/dist/leaflet.js', 'sha384-cxOPjt7s7Iz04uaHJceBmS+qpjv2JkIHNVcuOrM+YHwZOmJGBXI00mdUXEq65HTH'),
      loadMapResource('https://unpkg.com/maplibre-gl@5.24.1/dist/maplibre-gl.js', 'sha384-nXMl9YiLoSG5KBPTFgvxVuIqQQcqIvo0bFrvoEaGJC6r7IibIzF1S36Zbf/sKBtL')
    ]);
    await loadMapResource('https://unpkg.com/@maplibre/maplibre-gl-leaflet@0.1.4/leaflet-maplibre-gl.js', 'sha384-tXYNKOHx4T02jMP7YYCtBxPIv1B5gaA5mcVPBzqMp6d7VzWzxJgI2aWF/nJLrQdS');
    mapContainer.replaceChildren();
    const coordinates = photos.filter(photo => photo.coordinates).map(photo => photo.coordinates);
    map = L.map('map', {scrollWheelZoom:false, maxZoom:19});
    map.fitBounds(L.latLngBounds(coordinates), {padding:[28,28],maxZoom:14});
    // OSM's standard tile service requires a web Referer, which file:// albums cannot send.
    // OpenFreeMap provides a separate public vector service for maps in websites and apps.
    const basemap = L.maplibreGL({
      style:'https://tiles.openfreemap.org/styles/liberty',
      attributionControl:{customAttribution:
        '<a href="https://openfreemap.org/">OpenFreeMap</a> · &copy; <a href="https://openmaptiles.org/">OpenMapTiles</a> · &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'}
    }).addTo(map);
    basemap.getMaplibreMap().on('error', showError);
    photos.forEach((photo, index) => {
      if (!photo.coordinates) return;
      const marker = L.circleMarker(photo.coordinates, {radius:7,color:'#fff',weight:2,fillColor:'#21695f',fillOpacity:1});
      marker.addTo(map);
      const label = document.createElement('span'); label.textContent = photo.filename;
      marker.bindTooltip(label); marker.on('click', () => selectPhoto(index)); markers.set(index, marker);
    });
    if (coordinates.length > 1) L.polyline(coordinates, {color:'#b48b32',weight:3,opacity:.8}).addTo(map);
  } catch (_error) { showError(); }
};
</script>
</body></html>'''
