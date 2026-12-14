"""GPX tracks are independent segments. Camera times are local wall times."""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import isfinite
from pathlib import Path
from xml.etree import ElementTree as ET

from travel_photo_mapper.services.trip_service import haversine_km


@dataclass(frozen=True)
class Point:
    lat: float
    lon: float
    elevation: float | None
    time: datetime | None


def _time(value: str | None) -> datetime | None:
    if not value:
        return None
    stamp = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if stamp.tzinfo:
        stamp = stamp.astimezone(timezone.utc).replace(tzinfo=None)
    return stamp


def point(lat, lon, elevation, stamp) -> Point:
    lat, lon = float(lat), float(lon)
    elevation = float(elevation) if elevation is not None else None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("GPS")
    if elevation is not None and not isfinite(elevation):
        raise ValueError("GPX")
    return Point(lat, lon, elevation, _time(stamp))


@dataclass
class Track:
    name: str
    segments: list[list[Point]]

    @classmethod
    def read(cls, path: Path) -> Track:
        if path.stat().st_size > 32 * 1024 * 1024:
            raise ValueError("32 MB")
        raw = path.read_bytes()
        if b'<!DOCTYPE' in raw.replace(b'\x00', b''):
            raise ValueError("DTD")
        root = ET.fromstring(raw)
        if root.tag.split("}")[-1] != "gpx":
            raise ValueError("GPX")
        segments = []
        for seg in root.findall("{*}trk/{*}trkseg"):
            points = [point(p.get("lat"), p.get("lon"), p.findtext("{*}ele"),
                            p.findtext("{*}time")) for p in seg.findall("{*}trkpt")]
            if points:
                segments.append(points)
        if not segments:
            raise ValueError("trkseg")
        return cls(path.name, segments)

    def state(self) -> dict:
        return {"name": self.name, "segments": [
            [[p.lat, p.lon, p.elevation, p.time.isoformat() if p.time else None]
             for p in segment] for segment in self.segments
        ]}

    @classmethod
    def restore(cls, state: dict) -> Track:
        return cls(state["name"], [[point(*row) for row in seg] for seg in state["segments"]])

    def coordinates(self):
        return [[[p.lat, p.lon] for p in seg] for seg in self.segments]

    def metrics(self):
        distance = seconds = ascent = descent = 0.0
        timed = elevated = False
        for segment in self.segments:
            for a, b in zip(segment, segment[1:]):
                distance += haversine_km(a.lat, a.lon, b.lat, b.lon)
                if a.time and b.time and b.time >= a.time:
                    seconds += (b.time - a.time).total_seconds()
                    timed = True
                if a.elevation is not None and b.elevation is not None:
                    delta = b.elevation - a.elevation
                    ascent += max(delta, 0)
                    descent += max(-delta, 0)
                    elevated = True
        return (distance, seconds if timed else None, ascent if elevated else None,
                descent if elevated else None)

    def matches(self, photos, offset_minutes: int) -> dict[int, tuple[float, float]]:
        """Only interpolate between adjacent fixes up to five minutes apart."""
        pending = sorted((p.taken_at - timedelta(minutes=offset_minutes), i)
                         for i, p in enumerate(photos)
                         if not p.has_gps and p.taken_at and p.taken_at_source == "exif")
        found = {}
        if not pending:
            return found
        for segment in self.segments:
            previous = None
            for b in segment:
                a, previous = previous, b
                if not b.time:
                    continue
                start = b.time
                if a and a.time and timedelta(0) < b.time - a.time <= timedelta(minutes=5):
                    start = a.time
                j = bisect_left(pending, (start, -1))
                while j < len(pending) and pending[j][0] <= b.time:
                    stamp, i = pending[j]
                    if stamp == b.time:
                        found.setdefault(i, (b.lat, b.lon))
                    else:
                        t = (stamp - start) / (b.time - start)
                        delta = (b.lon - a.lon + 180) % 360 - 180
                        found.setdefault(i, (a.lat + (b.lat - a.lat) * t,
                                             (a.lon + delta * t + 180) % 360 - 180))
                    j += 1
        return found
