"""Asynchronous authenticated basemaps. Credentials never cross the web channel."""
from __future__ import annotations

import base64
import json
import math
import time
from urllib.parse import urlencode

from PySide6.QtCore import QLocale, QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from travel_photo_mapper.i18n import get_language

GOOGLE = "https://tile.googleapis.com"
STATIC = "https://static-map-tiles-api.arcgis.com/arcgis/rest/services/static-basemap-tiles-service/v1/arcgis"
IMAGERY = "https://ibasemaps-api.arcgis.com/arcgis/rest/services/World_Imagery/MapServer"
ESRI = {style: f"{STATIC}/{style}/static" for style in ("streets", "streets-night", "outdoor")}
ESRI["imagery"] = IMAGERY
STYLES = ("osm", "google", *ESRI)


class BasemapService(QObject):
    ready = Signal(int, str, str)
    credits = Signal(int, str)
    tile = Signal(int, int, str)
    failed = Signal(str)

    def __init__(self, parent=None, *, manager=None):
        super().__init__(parent)
        self.manager = manager if manager is not None else QNetworkAccessManager(self)
        self.generation = 0
        self.style = "osm"
        self._key = ""
        self._session = ""
        self._expiry = 0
        self._pending = {}

    def _cancel(self, tag):
        reply = self._pending.pop(tag, None)
        if reply is not None:
            reply.abort()

    def stop(self):
        self.generation += 1
        for tag in list(self._pending):
            self._cancel(tag)
        self.style = "osm"
        self._key = ""
        self._session = ""
        self._expiry = 0

    def select(self, style, key=""):
        if style not in STYLES or (style != "osm" and not key.strip()):
            raise ValueError("Invalid basemap or missing key")
        self.stop()
        self.style = style
        if style != "osm":
            self._key = key.strip()
        if style == "osm":
            self.ready.emit(self.generation, style, "")
        elif style == "google":
            region = QLocale.system().name().split("_")[-1].upper()
            body = {"mapType": "roadmap", "language": get_language(),
                    "region": region if len(region) == 2 else QLocale(get_language()).name()[-2:]}
            self._request("session", GOOGLE + "/v1/createSession", body=body)
        else:
            self._request("metadata", ESRI[style], {"f": "json"})

    def _fail(self, reason):
        self.select("osm")
        self.failed.emit(reason)

    def _request(self, tag, url, params=None, body=None):
        self._cancel(tag)
        params = dict(params or {})
        if self.style == "google":
            params["key"] = self._key
            if self._session:
                params["session"] = self._session
        else:
            params["token"] = self._key
        request = QNetworkRequest(QUrl(url + "?" + urlencode(params)))
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        request.setTransferTimeout(15000)
        if body is not None:
            request.setRawHeader(b"Content-Type", b"application/json")
            reply = self.manager.post(request, json.dumps(body).encode())
        else:
            reply = self.manager.get(request)
        self._pending[tag] = reply
        reply.finished.connect(lambda: self._finished(tag, reply))

    def _finished(self, tag, reply):
        reply.deleteLater()
        if self._pending.get(tag) is not reply:
            return
        del self._pending[tag]
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if status != 200 or reply.error() != QNetworkReply.NetworkError.NoError:
            if isinstance(tag, int) and status in (204, 404):
                self.tile.emit(self.generation, tag, "")
                return
            self._fail("key" if status in (400, 401, 403, 429, 498, 499) else "network")
            return
        data = bytes(reply.readAll())
        if isinstance(tag, int):
            headers = {bytes(k).lower(): bytes(v) for k, v in reply.rawHeaderPairs()}
            mime = headers.get(b"content-type", b"").split(b";")[0].strip().lower()
            if mime in (b"image/jpeg", b"image/png", b"image/webp") and data:
                uri = "data:" + mime.decode() + ";base64," + base64.b64encode(data).decode()
                self.tile.emit(self.generation, tag, uri)
                return
        try:
            result = json.loads(data)
            if not isinstance(result, dict):
                raise ValueError
            if "error" in result:
                self._fail("key")
                return
            if tag == "session":
                token = result["session"]
                self._expiry = int(result["expiry"])
                if not isinstance(token, str) or not token or self._expiry <= time.time():
                    raise ValueError
                self._session = token
                self.ready.emit(self.generation, self.style, "")
                return
            text = result["copyright" if tag == "viewport" else "copyrightText"]
            if not isinstance(text, str) or not text.strip():
                raise ValueError
            if tag == "viewport":
                self.credits.emit(self.generation, text)
            elif tag == "metadata":
                self.ready.emit(self.generation, self.style, text)
            else:
                raise ValueError
        except (ValueError, KeyError, TypeError, OverflowError):
            self._fail("network")

    def viewport(self, generation, zoom, north, south, east, west):
        if (generation != self.generation or self.style != "google" or not self._session
                or not 0 <= zoom <= 19 or not -90 < south < north < 90
                or not all(math.isfinite(v) and -180 <= v <= 180 for v in (west, east))):
            return
        if self._expiry <= time.time() + 30:
            self.select("google", self._key)
            return
        self._request("viewport", GOOGLE + "/tile/v1/viewport", {
            "zoom": zoom, "north": north, "south": south, "east": east, "west": west,
        })

    def request_tile(self, generation, tag, z, x, y):
        if (generation != self.generation or self.style == "osm" or not 0 <= z <= 19
                or not 0 <= x < 2**z or not 0 <= y < 2**z):
            return
        if self.style == "google":
            if not self._session:
                return
            if self._expiry <= time.time() + 30:
                self.select("google", self._key)
                return
            url = f"{GOOGLE}/v1/2dtiles/{z}/{x}/{y}"
        else:
            url = f"{ESRI[self.style]}/tile/{z}/{y}/{x}"
        self._request(tag, url)

    def cancel_tile(self, generation, tag):
        if generation == self.generation:
            self._cancel(tag)
