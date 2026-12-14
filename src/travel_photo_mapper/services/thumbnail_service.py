from __future__ import annotations

import base64
import hashlib
import threading
from pathlib import Path

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener
from PySide6.QtCore import QStandardPaths
from PySide6.QtGui import QPixmap

register_heif_opener()


def _cache_dir() -> Path:
    base = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
    path = base / "thumbnail_cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _cache_path(path: Path, max_size: tuple[int, int]) -> Path:
    stat = path.stat()
    raw = f"{path.resolve()}|{stat.st_size}|{stat.st_mtime_ns}|{max_size}".encode("utf-8")
    if max(max_size) >= 1280:
        raw += b"|hq94"
    key = hashlib.sha256(raw).hexdigest()
    return _cache_dir() / f"{key}.jpg"


def ensure_thumbnail(path: Path, max_size: tuple[int, int] = (1200, 800)) -> Path | None:
    temporary: Path | None = None
    try:
        cached = _cache_path(path, max_size)
        if cached.exists():
            return cached
        temporary = cached.with_name(f".{cached.name}.{threading.get_ident()}.tmp")
        with Image.open(path) as image:
            # JPEG draft decoding and downsampling must precede transpose/convert:
            # those operations would otherwise materialize a full camera frame.
            if image.format == "JPEG":
                image.draft("RGB", (max(max_size),) * 2)
            rotated = image.getexif().get(274) in (5, 6, 7, 8)
            image.thumbnail(max_size[::-1] if rotated else max_size)
            reduced = ImageOps.exif_transpose(image).convert("RGB")
            if max(max_size) >= 1280:
                reduced.save(temporary, format="JPEG", quality=94, subsampling=0, exif=b"")
            else:
                reduced.save(temporary, format="JPEG", quality=86, exif=b"")
        try:
            temporary.replace(cached)
        except PermissionError:
            # Another worker may already have published and opened this file.
            if not cached.exists():
                raise
        return cached
    except Exception:
        return None
    finally:
        if temporary and temporary.exists():
            try:
                temporary.unlink()
            except OSError:
                pass


def load_pixmap(path: Path, max_size: tuple[int, int] = (1200, 800), use_cache: bool = True) -> QPixmap:
    try:
        cached = _cache_path(path, max_size)
        if use_cache and cached.exists():
            pix = QPixmap(str(cached))
            if not pix.isNull():
                return pix
        cached = ensure_thumbnail(path, max_size)
        return QPixmap(str(cached)) if cached else QPixmap()
    except Exception:
        return QPixmap()


def thumbnail_data_uri(path: Path, max_size: tuple[int, int] = (420, 420)) -> str:
    cached = ensure_thumbnail(path, max_size)
    if not cached:
        return ""
    try:
        encoded = base64.b64encode(cached.read_bytes()).decode("ascii")
        return f"data:image/jpeg;base64,{encoded}"
    except Exception:
        return ""
