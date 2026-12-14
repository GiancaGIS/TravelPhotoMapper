# -*- mode: python ; coding: utf-8 -*-

import json
import re
import sys
from pathlib import Path

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
)

project_root = Path(SPECPATH).parents[1]
sys.path.insert(0, str(project_root / "build_tools"))
from release import notices
from windows.vector_splash import VectorSplash, dpi_manifest
notice_dir = notices(project_root)
decoder = project_root / "decoder"
source_root = project_root / "src"
package_root = source_root / "travel_photo_mapper"
sys.path.insert(0, str(source_root))
from travel_photo_mapper.app_info import APP_AUTHOR, APP_NAME, APP_VERSION

# Preserve the full version in Explorer and pad the numeric Windows fields.
match = re.fullmatch(r"([0-9]+)\.([0-9]+)\.([0-9]+)(?:[-+].+)?", APP_VERSION)
if not match or any(int(part) > 65535 for part in match.groups()):
    raise ValueError(f"Invalid Windows version in pyproject.toml: {APP_VERSION}")
numeric_version = (*map(int, match.groups()), 0)
file_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=numeric_version, prodvers=numeric_version),
    kids=[
        StringFileInfo([StringTable("040904B0", [
            StringStruct("CompanyName", APP_AUTHOR),
            StringStruct("FileDescription", APP_NAME),
            StringStruct("FileVersion", APP_VERSION),
            StringStruct("InternalName", "TravelPhotoMapper"),
            StringStruct("OriginalFilename", "TravelPhotoMapper.exe"),
            StringStruct("ProductName", APP_NAME),
            StringStruct("ProductVersion", APP_VERSION),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
    ],
)

# Include only the public fields read by the frozen application.
release_toml = Path(workpath) / "pyproject.toml"
release_toml.write_text(
    f'[project]\nversion = {json.dumps(APP_VERSION)}\n'
    f'authors = [{{ name = {json.dumps(APP_AUTHOR, ensure_ascii=False)} }}]\n',
    encoding="utf-8",
)

a = Analysis(
    [str(project_root / "build_tools/launcher.py")],
    pathex=[str(source_root), str(decoder)],
    binaries=[(str(dll), ".") for dll in decoder.glob("*.dll")],
    datas=[
        (str(notice_dir), "notices"),
        (str(package_root / "assets" / "travel_photo_mapper.png"), "assets"),
        (str(package_root / "assets" / "splash.svg"), "assets"),
        (str(release_toml), "."),
    ],
    hiddenimports=[],
    hookspath=[str(project_root / "build_tools/hooks")],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["PyQt6", "PyQt5", "PySide2"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

splash = VectorSplash(package_root / "assets/splash.svg", a.binaries, a.datas,
                      APP_NAME, f"v{APP_VERSION}   ·   {APP_AUTHOR}")

exe = EXE(
    pyz,
    a.scripts,
    splash,
    splash.binaries,
    a.binaries,
    a.datas,
    [],
    name="TravelPhotoMapper",
    icon=str(package_root / "assets" / "travel_photo_mapper.ico"),
    version=file_info,
    manifest=dpi_manifest(),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
