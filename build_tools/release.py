"""Shared release checks and third-party notices for PyInstaller."""
from importlib.metadata import distribution
from pathlib import Path
import re
import shutil
import sys

UNUSED = re.compile(
    r"libx265|(?:lib)?Qt6(?:Charts|DataVisualization|Graphs|Quick3D|QuickTimeline|"
    r"VirtualKeyboard|WaylandCompositor|CanvasPainter|Lottie|NetworkAuth|HttpServer|"
    r"Grpc|Coap|Mqtt)|(?:^|/)qml/|virtualkeyboard", re.IGNORECASE,
)


def check_files(names):
    names = [str(n).replace("\\", "/") for n in names]
    forbidden = [n for n in names if UNUSED.search(n)]
    if forbidden:
        raise RuntimeError(f"Unexpected release components: {forbidden[:5]}")
    for required in ("THIRD_PARTY_NOTICES.md", "LGPL-3.0-only.txt", "GPL-3.0-only.txt",
                     "pillow_heif-LICENSE.txt", "Chromium.txt", "libheif-LICENSE.txt", "libde265-LICENSE.txt"):
        if not any(n.endswith("/notices/" + required) or n == "notices/" + required for n in names):
            raise RuntimeError(f"Missing release notice: {required}")
    for required in ("Qt6WebEngineCore", "heif", "de265"):
        pattern = rf"(?:^|/)(?:lib)?{required}\.(?:dll|so(?:\.\d+)*)$"
        if not any(re.search(pattern, n, re.I) for n in names):
            raise RuntimeError(f"Missing release component: {required}")


def notices(root):
    root = Path(root)
    dest = root / "notices"
    shutil.copytree(root / "build_tools/licenses", dest)
    for name in ("THIRD_PARTY_NOTICES.md", "LICENSE"):
        shutil.copyfile(root / name, dest / name)
    for source in (root / "decoder").glob("*-LICENSE.txt"):
        shutil.copyfile(source, dest / source.name)
    packages = ["pillow", "packaging", "setuptools", "pyinstaller", "pyinstaller-hooks-contrib",
                "keyring", "jaraco.classes", "jaraco.context", "jaraco.functools", "more-itertools"]
    if sys.platform == "win32":
        packages.append("pywin32-ctypes")
    elif sys.platform == "linux":
        packages.extend(("SecretStorage", "jeepney", "cryptography", "cffi", "pycparser"))
    if sys.version_info < (3, 12):
        packages.extend(("importlib-metadata", "zipp", "backports.tarfile", "lazy-importer"))
    for name in packages:
        dist = distribution(name)
        for file in dist.files:
            if ".dist-info/" in str(file) and file.name.upper().startswith(("LICENSE", "COPYING")):
                path = dest / name / Path(*file.parts)
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file.locate(), path)
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    if not python_license.is_file():
        python_license = Path(f"/usr/share/doc/python{sys.version_info.major}.{sys.version_info.minor}/copyright")
    if python_license.is_file():
        shutil.copyfile(python_license, dest / "Python.txt")
    return dest
